#!/usr/bin/env python3
"""TriSauvegardes — comparer.py : compare les inventaires de deux disques.

Utilisation :
    python comparer.py                                  # assistant pas à pas
    python comparer.py INVENTAIRE_A INVENTAIRE_B [--sortie DOSSIER] [--seuil-absent 5]

Les inventaires sont les fichiers fichiers_*.csv.gz écrits par scan.py (2.3 ou plus récent).
Ce script ne touche à AUCUN disque : il ne lit que ces deux fichiers, sur le PC, et écrit son
rapport dans le dossier de sortie.

« Présent » veut dire : même nom (casse et accents composés ignorés) et même taille quelque part
sur l'autre disque. Le contenu n'est jamais lu : ce sont des estimations.

Bibliothèque standard uniquement, Python 3.10 ou plus récent.
"""
from __future__ import annotations

import argparse
import csv
import datetime as _dt
import glob
import gzip
import hashlib
import io
import json
import os
import sys
import time
import zlib
from array import array
from bisect import bisect_left
from dataclasses import dataclass, field

import journal_cmd
import scan
from scan import SUR, A_CONFIRMER, R_JEUX, nombre, sur, taille_lisible

VERSION = "1.1"

SEUIL_ABSENT_DEFAUT = 5.0          # % : en dessous, une unité « n'existe que » d'un côté
SEUIL_UNITE = scan.SEUIL_UNITE     # 1 Go : unités plus petites non listées dans le rapport
UNITES_MAX = 150                   # lignes par tableau d'unités dans le rapport (tout est dans le CSV)
HORS_UNITE = "(hors unité)"
NATURE_JEUX = "Jeux installés (à confirmer, inventaire scan.py 2.3)"
NATURE_A_CONFIRMER = "Autre « à confirmer »"
INTERVALLE = 2.0


class Refus(Exception):
    """Inventaire inutilisable : la comparaison n'est pas faite."""


# --------------------------------------------------------------------------------------
# Lecture des inventaires
# --------------------------------------------------------------------------------------


@dataclass
class Inventaire:
    chemin: str
    sha256: str = ""
    info: dict = field(default_factory=dict)
    statut: str = ""
    nb: int = 0
    volume: int = 0

    @property
    def partiel(self) -> bool:
        return self.statut.startswith(scan.PREFIXE_AVEC_ERREURS)

    @property
    def racine(self) -> str:
        return str(self.info.get("racine", "?"))

    def libelle(self) -> str:
        return f"{self.racine} (scan du {self.info.get('debut', '?')})"


def _ouvrir(chemin: str):
    return gzip.open(chemin, "rt", encoding="utf-8", newline="")


def lire_controle(chemin: str) -> Inventaire:
    """Lit tout l'inventaire une fois : en-tête, largeur des lignes, ligne de contrôle (dernière),
    totaux recomptés, format et statut. Lève Refus au moindre défaut."""
    inv = Inventaire(chemin=os.path.abspath(chemin))
    if not os.path.isfile(chemin):
        raise Refus(f"Inventaire introuvable : {sur(chemin)}")
    try:
        h = hashlib.sha256()
        with open(chemin, "rb") as f:
            for bloc in iter(lambda: f.read(1 << 20), b""):
                h.update(bloc)
        inv.sha256 = h.hexdigest()
        fin = None
        nb = vol = 0
        with _ouvrir(chemin) as f:
            lecteur = csv.reader(f, delimiter=";")
            try:
                entete = next(lecteur)
            except StopIteration:
                raise Refus(f"Inventaire vide : {sur(chemin)}") from None
            if entete != scan.ENTETE_INVENTAIRE:
                raise Refus(f"Ce n'est pas un inventaire de scan.py 2.3 ou plus récent (en-tête "
                            f"inattendu) : {sur(chemin)}")
            for row in lecteur:
                if fin is not None:
                    raise Refus(f"Inventaire : ligne {lecteur.line_num} après la ligne de contrôle : "
                                f"{sur(chemin)}")
                if len(row) != len(scan.ENTETE_INVENTAIRE):
                    raise Refus(f"Inventaire : ligne {lecteur.line_num}, {len(row)} champs au lieu de "
                                f"{len(scan.ENTETE_INVENTAIRE)} : {sur(chemin)}")
                if row[0] == scan.LIGNE_FIN_INVENTAIRE and row[1] == "FIN":
                    fin = row
                    continue
                try:
                    taille = int(row[2])
                except ValueError:
                    raise Refus(f"Inventaire : ligne {lecteur.line_num}, taille illisible : "
                                f"{sur(chemin)}") from None
                if taille < 0:
                    raise Refus(f"Inventaire : ligne {lecteur.line_num}, taille négative : {sur(chemin)}")
                nb += 1
                vol += taille
    except (OSError, EOFError, zlib.error, UnicodeDecodeError, csv.Error) as exc:
        raise Refus(f"Inventaire illisible ({type(exc).__name__}: {sur(str(exc))}) : {sur(chemin)}") from None
    if fin is None:
        raise Refus(f"Inventaire sans ligne de contrôle (tronqué ?) : {sur(chemin)}")
    try:
        inv.nb, inv.volume = int(fin[2]), int(fin[3])
        inv.info = json.loads(fin[4])
    except ValueError:
        raise Refus(f"Inventaire : ligne de contrôle illisible : {sur(chemin)}") from None
    if not isinstance(inv.info, dict) or inv.info.get("format") != scan.FORMAT_INVENTAIRE:
        raise Refus(f"Inventaire d'un format inconnu ({inv.info.get('format') if isinstance(inv.info, dict) else '?'}) : "
                    f"{sur(chemin)}")
    if (inv.nb, inv.volume) != (nb, vol):
        raise Refus(f"Inventaire : les totaux de la ligne de contrôle ne correspondent pas aux lignes : "
                    f"{sur(chemin)}")
    inv.statut = fin[5]
    if inv.statut == scan.STATUT_INTERROMPU:
        raise Refus(f"Inventaire d'un scan INTERROMPU (partiel) : il ferait croire à des absents. "
                    f"Relancer le scan jusqu'au bout : {sur(chemin)}")
    if inv.statut != scan.STATUT_COMPLET and not inv.partiel:
        raise Refus(f"Inventaire de statut inconnu ({sur(inv.statut)}) : {sur(chemin)}")
    return inv


def lignes(inv: Inventaire):
    """(dossier, nom, taille, régénérable, catégorie, unité) de chaque fichier d'un inventaire validé."""
    with _ouvrir(inv.chemin) as f:
        lecteur = csv.reader(f, delimiter=";")
        next(lecteur)
        for row in lecteur:
            if row[0] == scan.LIGNE_FIN_INVENTAIRE and row[1] == "FIN":
                return
            yield row[0], row[1], int(row[2]), row[5], row[4], row[6]


def dans_la_base(taille: int, regen: str) -> bool:
    """Base de comparaison : fichiers non vides, hors régénérable « sûr »."""
    return taille > 0 and not regen.startswith(SUR + " :")


def est_utile(taille: int, regen: str) -> bool:
    """Utile : non vide et sans étiquette (ni « sûr », ni « à confirmer », jeux compris)."""
    return taille > 0 and not regen


def nature(regen: str, categorie: str) -> str:
    if regen == f"{A_CONFIRMER} : {R_JEUX}":
        return NATURE_JEUX
    if regen.startswith(A_CONFIRMER + " :"):
        return NATURE_A_CONFIRMER
    return categorie or scan.AUTRES


# --------------------------------------------------------------------------------------
# Clés triées : ≈ 8 octets par fichier
# --------------------------------------------------------------------------------------


class Cles:
    """Ensemble trié de clés 64 bits ; `marques` sert à compter chaque clé une seule fois."""

    def __init__(self, valeurs: array):
        self.v = array("Q", sorted(valeurs))
        self.marques = bytearray(len(self.v))

    def indice(self, k: int) -> int:
        i = bisect_left(self.v, k)
        return i if i < len(self.v) and self.v[i] == k else -1

    def contient(self, k: int) -> bool:
        return self.indice(k) >= 0

    def premiere_fois(self, k: int) -> bool:
        """Vrai la première fois qu'on la demande pour une clé présente ; faux ensuite."""
        i = self.indice(k)
        if i < 0 or self.marques[i]:
            return False
        self.marques[i] = 1
        return True

    def remettre(self) -> None:
        self.marques = bytearray(len(self.v))


def _cles(inv: Inventaire, filtre, afficher=None, etiquette="") -> array:
    a = array("Q")
    prochain = time.monotonic() + INTERVALLE
    for n, (_, nom, taille, regen, _cat, _u) in enumerate(lignes(inv), 1):
        if filtre(taille, regen):
            a.append(scan.cle_fichier(nom, taille))
        if afficher and n % 50000 == 0 and time.monotonic() >= prochain:
            prochain = time.monotonic() + INTERVALLE
            journal_cmd.progression(afficher, f"  {etiquette} : {nombre(n)} fichiers lus")
    return a


# --------------------------------------------------------------------------------------
# Comparaison
# --------------------------------------------------------------------------------------


@dataclass
class Sens:
    """Ce qu'on sait de A quand on le compare à B."""
    base_nb: int = 0
    base_vol: int = 0
    present_nb: int = 0
    present_vol: int = 0
    present_distinct: int = 0
    absent_par_nature: dict = field(default_factory=dict)    # nature -> [nb, vol]
    present_par_nature: dict = field(default_factory=dict)
    unites: dict = field(default_factory=dict)               # unité -> [base, présent]
    utile_vol: int = 0

    @property
    def absent_nb(self) -> int:
        return self.base_nb - self.present_nb

    @property
    def absent_vol(self) -> int:
        return self.base_vol - self.present_vol


@dataclass
class Comparaison:
    a: Inventaire
    b: Inventaire
    ab: Sens
    ba: Sens
    final_tout: int = 0
    final_distinct: int = 0
    meme_disque: bool = False
    seuil_absent: float = SEUIL_ABSENT_DEFAUT


def _sens(inv: Inventaire, propres: Cles, autres: Cles, afficher=None, etiquette="") -> Sens:
    s = Sens()
    propres.remettre()
    prochain = time.monotonic() + INTERVALLE
    for n, (_, nom, taille, regen, cat, unite) in enumerate(lignes(inv), 1):
        if afficher and n % 50000 == 0 and time.monotonic() >= prochain:
            prochain = time.monotonic() + INTERVALLE
            journal_cmd.progression(afficher, f"  {etiquette} : {nombre(n)} fichiers comparés")
        if not dans_la_base(taille, regen):
            continue
        if est_utile(taille, regen):
            s.utile_vol += taille
        k = scan.cle_fichier(nom, taille)
        s.base_nb += 1
        s.base_vol += taille
        u = s.unites.setdefault(unite or HORS_UNITE, [0, 0])
        u[0] += taille
        nat = nature(regen, cat)
        if autres.contient(k):
            s.present_nb += 1
            s.present_vol += taille
            u[1] += taille
            p = s.present_par_nature.setdefault(nat, [0, 0])
            p[0] += 1
            p[1] += taille
            if propres.premiere_fois(k):
                s.present_distinct += taille
        else:
            p = s.absent_par_nature.setdefault(nat, [0, 0])
            p[0] += 1
            p[1] += taille
    return s


def _final_distinct(a: Inventaire, b: Inventaire, afficher=None) -> tuple[int, int]:
    """(utile A + utile B, volume des clés distinctes de l'utile A ∪ B)."""
    tous = Cles(_cles(a, est_utile, afficher, "A, utile") + _cles(b, est_utile, afficher, "B, utile"))
    total = distinct = 0
    for inv in (a, b):
        for _, nom, taille, regen, _cat, _u in lignes(inv):
            if est_utile(taille, regen):
                total += taille
                if tous.premiere_fois(scan.cle_fichier(nom, taille)):
                    distinct += taille
    return total, distinct


def comparer(chemin_a: str, chemin_b: str, afficher=None,
             seuil_absent: float = SEUIL_ABSENT_DEFAUT) -> Comparaison:
    a = lire_controle(chemin_a)
    b = lire_controle(chemin_b)
    if a.sha256 == b.sha256:
        raise Refus("Les deux inventaires sont le même fichier (même contenu) : rien à comparer.")
    ia, ib = a.info.get("identite") or {}, b.info.get("identite") or {}
    meme = bool(ia.get("serie")) and ia.get("serie") == ib.get("serie") and a.racine == b.racine
    if afficher:
        afficher("Lecture des clés…")
    cles_a = Cles(_cles(a, dans_la_base, afficher, "A"))
    cles_b = Cles(_cles(b, dans_la_base, afficher, "B"))
    if afficher:
        afficher("Comparaison…")
    ab = _sens(a, cles_a, cles_b, afficher, "A vers B")
    ba = _sens(b, cles_b, cles_a, afficher, "B vers A")
    del cles_a, cles_b
    tout, distinct = _final_distinct(a, b, afficher)
    return Comparaison(a, b, ab, ba, tout, distinct, meme, seuil_absent)


# --------------------------------------------------------------------------------------
# Rapport
# --------------------------------------------------------------------------------------


def _pct(x: int, total: int) -> str:
    return f"{round(100 * x / total)} %" if total else "—"


def _md(texte: str) -> str:
    return scan._md(texte)


def _ecrire_inventaire(w, nom: str, inv: Inventaire, s: Sens) -> None:
    ident = inv.info.get("identite") or {}
    serie = ident.get("serie") or "inconnu"
    w(f"| {nom} | {_md(inv.racine)} | {_md(str(inv.info.get('debut', '?')))} | série {_md(serie)}, "
      f"{_md(ident.get('fs') or '?')} | {_md(inv.statut)} | {nombre(inv.nb)} | {taille_lisible(inv.volume)} | "
      f"{taille_lisible(s.base_vol)} | {taille_lisible(s.utile_vol)} |\n")


def _section_sens(w, titre: str, s: Sens, autre: str) -> None:
    w(f"## {titre}\n\n")
    w(f"- Base : {nombre(s.base_nb)} fichiers, **{taille_lisible(s.base_vol)}**\n")
    w(f"- Présent sur {autre} : {nombre(s.present_nb)} fichiers, **{taille_lisible(s.present_vol)}** "
      f"({_pct(s.present_vol, s.base_vol)}), dont {taille_lisible(s.present_distinct)} distincts\n")
    w(f"- **Absent de {autre}** : {nombre(s.absent_nb)} fichiers, **{taille_lisible(s.absent_vol)}** "
      f"({_pct(s.absent_vol, s.base_vol)})\n\n")
    natures = sorted(set(s.absent_par_nature) | set(s.present_par_nature),
                     key=lambda n: -(s.absent_par_nature.get(n, [0, 0])[1]))
    if natures:
        w(f"| Nature | Absent de {autre} | Présent sur {autre} |\n|---|---:|---:|\n")
        for n in natures:
            ab = s.absent_par_nature.get(n, [0, 0])
            pr = s.present_par_nature.get(n, [0, 0])
            w(f"| {_md(n)} | {taille_lisible(ab[1])} ({nombre(ab[0])}) | {taille_lisible(pr[1])} ({nombre(pr[0])}) |\n")
        w("\n")


def _section_unites(w, nom: str, s: Sens, autre: str, seuil: float) -> None:
    w(f"## Unités de {nom}\n\n")
    unites = sorted(s.unites.items(), key=lambda x: (-x[1][0], x[0]))
    montrees = [(u, v) for u, v in unites if v[0] >= SEUIL_UNITE]
    if not montrees:
        w(f"Aucune unité de plus de {taille_lisible(SEUIL_UNITE)}.\n\n")
    else:
        w(f"| Unité | Base | Présent sur {autre} |\n|---|---:|---:|\n")
        for u, (base, pres) in montrees[:UNITES_MAX]:
            w(f"| {_md(u)} | {taille_lisible(base)} | {taille_lisible(pres)} ({_pct(pres, base)}) |\n")
        if len(montrees) > UNITES_MAX:
            w(f"\n… et {nombre(len(montrees) - UNITES_MAX)} autres (voir le CSV des unités).\n")
        petites = len(unites) - len(montrees)
        if petites:
            w(f"\n{nombre(petites)} unités de moins de {taille_lisible(SEUIL_UNITE)} : voir le CSV.\n")
        w("\n")
    seules = [(u, v) for u, v in montrees if 100 * v[1] < seuil * v[0]]
    w(f"**N'existe que sur {nom}** (unités de plus de {taille_lisible(SEUIL_UNITE)} dont moins de "
      f"{seuil:g} % se retrouve sur {autre})\n\n")
    if not seules:
        w("Aucune.\n\n")
    for u, (base, pres) in seules:
        w(f"- {_md(u)} — {taille_lisible(base)} ({_pct(pres, base)} sur {autre})\n")
    if seules:
        w("\n")


def rendre_rapport(c: Comparaison) -> str:
    o = io.StringIO()
    w = o.write
    partielle = c.a.partiel or c.b.partiel
    w(f"# Comparaison de deux disques{' — COMPARAISON PARTIELLE' if partielle else ''}\n\n")
    w(f"*comparer.py v{VERSION} — {_dt.datetime.now():%d/%m/%Y %H:%M}. Aucun disque n'a été lu : seulement "
      "les deux inventaires. « Présent » = même nom (casse et accents composés ignorés) et même taille ; "
      "**contenu non vérifié**.*\n\n")
    if partielle:
        w("> **Comparaison partielle** : au moins un disque avait des dossiers illisibles au moment du scan. "
          "Un fichier qui s'y trouve peut passer à tort pour absent.\n\n")
        for nom, inv in (("A", c.a), ("B", c.b)):
            if inv.partiel:
                ill = inv.info.get("illisibles") or []
                w(f"Dossiers illisibles sur {nom} ({nombre(int(inv.info.get('nb_illisibles', len(ill))))}) :\n\n")
                for d in ill:
                    w(f"- {_md(d) or '(racine)'}\n")
                w("\n")
    if c.a.info.get("scan") != c.b.info.get("scan"):
        w(f"> **ATTENTION : versions du scan différentes** (A : scan.py {c.a.info.get('scan', '?')}, "
          f"B : scan.py {c.b.info.get('scan', '?')}). Depuis scan.py 2.4, les jeux retirés sont hors "
          "base : ils paraîtront absents d'un côté. Refaire le scan le plus ancien avant de conclure.\n\n")
    if c.meme_disque:
        w("> **Même disque des deux côtés** (même numéro de série, même racine) : la comparaison montre "
          "ce qui a changé entre les deux scans.\n\n")
    w("## 1. Les deux inventaires\n\n")
    w("*Base* : fichiers non vides, hors régénérable « sûr » (autre « à confirmer » compris ; depuis "
      "scan.py 2.4, les jeux retirés sont « sûrs », donc hors base : ne comparer que deux inventaires "
      "de la même version du scan). "
      "*Utile* : sans aucune étiquette de régénérable.\n\n")
    w("| | Racine | Scan | Disque | Statut | Fichiers | Volume | Base | Utile |\n"
      "|---|---|---|---|---|---:|---:|---:|---:|\n")
    _ecrire_inventaire(w, "A", c.a, c.ab)
    _ecrire_inventaire(w, "B", c.b, c.ba)
    w("\n")
    _section_sens(w, "2. A vers B", c.ab, "B")
    _section_sens(w, "3. B vers A", c.ba, "A")
    w("## 4. Par unité\n\n")
    w("Les unités sont celles du scan (section 7 de son rapport). Volumes de la base.\n\n")
    _section_unites(w, "A", c.ab, "B", c.seuil_absent)
    _section_unites(w, "B", c.ba, "A", c.seuil_absent)
    w("## 5. Volume estimé de la structure finale\n\n")
    w(f"- En gardant tout : utile A + utile B = **{taille_lisible(c.final_tout)}**\n")
    w(f"- Sans doublons (même nom + même taille comptés une fois) : **{taille_lisible(c.final_distinct)}**\n\n")
    w("Hors régénérable et hors jeux installés. Estimation sans lecture du contenu.\n\n")
    w("## 6. Limites\n\n")
    w("- Deux fichiers de même nom et de même taille sont tenus pour identiques sans être lus ; deux copies "
      "d'un même fichier renommé sont tenues pour différentes.\n")
    w("- Les dates ne sont pas utilisées.\n")
    w("- Les dossiers illisibles au moment du scan manquent à l'inventaire.\n")
    return o.getvalue()


def lignes_unites(c: Comparaison):
    yield ["Côté", "Unité", "Base (octets)", "Présent de l'autre côté (octets)", "Présent (%)"]
    for cote, s in (("A", c.ab), ("B", c.ba)):
        for u, (base, pres) in sorted(s.unites.items(), key=lambda x: (-x[1][0], x[0])):
            yield [cote, scan.neutraliser_cellule(u), base, pres,
                   round(100 * pres / base, 1) if base else ""]


def ecrire(c: Comparaison, sortie: str) -> tuple[str, str]:
    os.makedirs(sortie, exist_ok=True)
    horo = _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    texte = rendre_rapport(c)

    def ecrire_md(chemin):
        with open(chemin, "w", encoding="utf-8", newline="\n") as f:
            f.write(texte)

    def ecrire_csv(chemin):
        with open(chemin, "w", encoding="utf-8-sig", newline="") as f:
            csv.writer(f, delimiter=";").writerows(lignes_unites(c))

    md = scan._ecrire_sans_ecraser(sortie, f"comparaison_{horo}", ".md", ecrire_md)
    cs = scan._ecrire_sans_ecraser(sortie, f"comparaison_{horo}_unites", ".csv", ecrire_csv)
    return md, cs


# --------------------------------------------------------------------------------------
# Interface
# --------------------------------------------------------------------------------------


def inventaires_disponibles(dossier: str) -> list[str]:
    return sorted(glob.glob(os.path.join(dossier, "fichiers_*.csv.gz")), reverse=True)


def assistant(entree=input, afficher=print):
    afficher("TriSauvegardes — comparer deux disques (à partir de leurs inventaires)\n")
    defaut = scan._sortie_defaut()
    dispo = inventaires_disponibles(defaut)
    if dispo:
        afficher(f"Inventaires dans {sur(defaut)} (du plus récent au plus ancien) :")
        for n, p in enumerate(dispo, 1):
            afficher(f"  {n}. {sur(os.path.basename(p))}")
    else:
        afficher(f"Aucun inventaire dans {sur(defaut)} : indiquer les chemins complets.")

    def choisir(question):
        r = entree(question).strip().strip('"')
        if r.isdigit() and 1 <= int(r) <= len(dispo):
            return dispo[int(r) - 1]
        return r

    a = choisir("Inventaire A (numéro ou chemin) : ")
    if not a:
        afficher("Abandon : aucun inventaire indiqué.")
        return None
    b = choisir("Inventaire B (numéro ou chemin) : ")
    if not b:
        afficher("Abandon : aucun inventaire indiqué.")
        return None
    sortie = entree(f"Dossier du rapport [{defaut}] : ").strip().strip('"') or defaut
    afficher(f"\nA : {sur(a)}\nB : {sur(b)}\nRapport dans : {sur(sortie)}")
    afficher("Aucun disque n'est lu : seulement ces deux fichiers.")
    if entree("Lancer ? (o/n) : ").strip().lower() not in ("o", "oui", "y", "yes"):
        afficher("Abandon.")
        return None
    return a, b, os.path.abspath(sortie)


def main(argv=None, entree=input) -> int:
    scan._configurer_console()
    p = argparse.ArgumentParser(description="Compare les inventaires (fichiers_*.csv.gz) de deux disques.")
    p.add_argument("inventaire_a", nargs="?", help="inventaire du disque A")
    p.add_argument("inventaire_b", nargs="?", help="inventaire du disque B")
    p.add_argument("--sortie", help="dossier du rapport (par défaut : rapports\\ à côté des scripts)")
    p.add_argument("--seuil-absent", type=float, default=SEUIL_ABSENT_DEFAUT,
                   help="en %% : une unité dont moins de ce pourcentage se retrouve de l'autre côté "
                        f"« n'existe que » d'un côté (défaut {SEUIL_ABSENT_DEFAUT:g})")
    p.add_argument("--version", action="version", version=f"comparer.py {VERSION}")
    args = p.parse_args(argv)
    if not 0 <= args.seuil_absent <= 100:
        print("Erreur : --seuil-absent doit être entre 0 et 100.", file=sys.stderr)
        return 1
    if args.inventaire_a is None:
        choix = assistant(entree=entree)
        if choix is None:
            return 1
        a, b, sortie = choix
    else:
        if args.inventaire_b is None:
            print("Erreur : il faut deux inventaires (A et B).", file=sys.stderr)
            return 1
        a, b = args.inventaire_a, args.inventaire_b
        sortie = os.path.abspath(args.sortie) if args.sortie else scan._sortie_defaut()
    try:
        c = comparer(a, b, afficher=lambda t: print(t, flush=True), seuil_absent=args.seuil_absent)
    except Refus as exc:
        print(f"Refusé : {exc}", file=sys.stderr)
        return 1
    try:
        md, cs = ecrire(c, sortie)
    except OSError as exc:
        print(f"Erreur : impossible d'écrire le rapport dans {sur(sortie)} : {sur(str(exc))}", file=sys.stderr)
        return 1
    print(f"\nA vers B : {taille_lisible(c.ab.present_vol)} présents ({_pct(c.ab.present_vol, c.ab.base_vol)}), "
          f"{taille_lisible(c.ab.absent_vol)} absents.")
    print(f"B vers A : {taille_lisible(c.ba.present_vol)} présents ({_pct(c.ba.present_vol, c.ba.base_vol)}), "
          f"{taille_lisible(c.ba.absent_vol)} absents.")
    if c.a.partiel or c.b.partiel:
        print("COMPARAISON PARTIELLE : des dossiers étaient illisibles au moment du scan (voir le rapport).")
    print(f"Rapport : {sur(md)}\nUnités : {sur(cs)}")
    return 0


if __name__ == "__main__":
    sys.exit(journal_cmd.executer("comparer", main))
