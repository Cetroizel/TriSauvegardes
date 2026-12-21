#!/usr/bin/env python3
"""TriSauvegardes — assembler.py : vérifie que plusieurs plans (un par disque source) peuvent être
copiés dans UNE même destination, sans se marcher dessus (cycle 5b).

Utilisation :
    python assembler.py                                   # assistant pas à pas
    python assembler.py PLAN_1.csv PLAN_2.csv [...] [--sortie DOSSIER]

Ce script ne lit AUCUN disque source : seulement les plans (CSV de plan.py), sur le PC. Il écrit
`assemblage_AAAAMMJJ_HHMMSS.csv` (fichier machine, pour copie.py) et son rapport `.md`.

Les plans ne sont jamais modifiés ni fusionnés : chacun reste lié à son disque (l'exigence du
ménage, « un nouveau plan identique octet pour octet », se vérifie disque par disque).

Un assemblage est INCOMPLET (et copie.py le refuse) si deux plans :
- visent la même cible (casse et forme Unicode ignorées) ;
- ou si la cible d'un plan est un dossier parent d'une cible de l'autre ;
- ou si un même dossier recevrait des fichiers des deux plans ;
- ou si un fichier d'un plan tomberait dans la destination d'une règle de l'autre (même
  destination de règle, ou destination imbriquée dans celle de l'autre disque), ou dans un de ses
  dossiers d'origine hors règle (`Non classé\\<type>\\<origine>`).
Aucune fusion de dossiers entre disques, comme entre deux règles (rangement cible, règles 2 et 9).
Aucun renommage n'est fait : on corrige les règles et on refait le plan.

Bibliothèque standard uniquement, Python 3.10 ou plus récent.
"""
from __future__ import annotations

import argparse
import csv
import datetime as _dt
import glob
import hashlib
import io
import json
import os
import re
import sys
from dataclasses import dataclass, field

import copie
import journal_cmd
import plan
import scan
from scan import nombre, sur, taille_lisible

VERSION = "1.0"
FORMAT = 1
LIGNE_FIN = "# FIN DE L'ASSEMBLAGE"
ENTETE = ["Plan", "SHA-256", "Statut", "Disque", "Fichiers à copier", "Volume à copier",
          "Contrôle du plan"]
LISTE_MAX = 200
STATUT_OK, STATUT_KO = "COMPLET", "INCOMPLET"
RACINE = -1                  # clé du dossier racine de la destination (jamais une clé de plan.cle)


class Refus(Exception):
    """Assemblage impossible : rien n'est écrit."""


@dataclass
class PlanLu:
    chemin: str
    info: copie.InfoPlan
    controle: str = ""          # colonne Détail de la ligne de contrôle (versions, règles)


@dataclass
class Assemblage:
    plans: list
    sha_ensemble: str = ""
    collisions: list = field(default_factory=list)       # (nature, cible, plan, autre plan)
    nb_collisions: dict = field(default_factory=dict)    # nature -> nombre
    volumes: dict = field(default_factory=dict)          # (niveau 1, niveau 2, plan) -> [nb, octets]

    @property
    def statut(self) -> str:
        return STATUT_KO if self.nb_collisions else STATUT_OK


C_MEME_CIBLE = "même cible"
C_FICHIER_DOSSIER = "un fichier de l'un est un dossier de l'autre"
C_DOSSIER_PARTAGE = "dossier qui recevrait des fichiers des deux plans"
C_DANS_REGLE = "fichier dans la destination d'une règle (ou le dossier d'origine) de l'autre plan"


def _lignes_copier(chemin: str):
    """(Enreg, source exacte, chemin de la règle) des lignes « copier » d'un plan déjà validé par
    copie.lire_plan. La source exacte vient de la colonne hex si le nom n'est pas encodable."""
    f, lecteur = copie._lecteur(chemin)
    with f:
        next(lecteur)
        n = 0
        for row in lecteur:
            if row[0] == plan.LIGNE_FIN and row[1] == "FIN":
                return
            n += 1
            if row[6] == "copier":
                source = copie._source_relative(row, lecteur.line_num)
                yield (copie.Enreg(n, source, int(row[2]), int(row[3]), row[8].split(plan.SEP_CIBLE),
                                   row[8]), source, row[10])


def destinations_regles(chemin: str, sep: str) -> dict:
    """Dossiers de destination propres à un disque, déduits des lignes « copier » :
    - pour une ligne sous règle, la destination de la règle : la cible moins le chemin du fichier
      sous le dossier source de la règle (l'assainissement des noms ne change pas le nombre de
      composants) ; le dossier de la règle est retrouvé dans la source exacte ;
    - hors règle, le dossier d'origine : `Non classé\\<type>\\<origine>`, ou `<type>\\<origine>`
      pour un plan sans règles (deux disques ne doivent pas remplir la même origine).
    Clé : plan.cle de la destination. Refus si une ligne est incohérente (toute ambiguïté = refus)."""
    dests = {}
    for e, source, regle in _lignes_copier(chemin):
        brut = source.split(sep)
        if regle:
            k = next((k for k in range(1, len(brut)) if scan.sur(sep.join(brut[:k])) == regle), None)
            sous = len(brut) - k if k is not None else 0
            if k is None or sous >= len(e.parts):
                raise Refus(f"{sur(chemin)} : ligne {e.n}, la règle « {sur(regle)} » ne correspond pas à "
                            f"la source « {sur(source)} » : plan incohérent, refusé.")
            parts = e.parts[:len(e.parts) - sous]
        else:
            n = 3 if e.parts[0] == plan.NON_CLASSE else 2
            if len(e.parts) <= n:
                raise Refus(f"{sur(chemin)} : ligne {e.n}, cible hors règle trop courte « {sur(e.cible)} » : "
                            "plan incohérent, refusé.")
            parts = e.parts[:n]
        dests.setdefault(plan.cle(plan.SEP_CIBLE.join(parts)), plan.SEP_CIBLE.join(parts))
    return dests


def sha_ensemble(shas: list[str]) -> str:
    """Empreinte de l'ensemble, indépendante de l'ordre des plans."""
    return hashlib.sha256(("assemblage v1\n" + "\n".join(sorted(shas)) + "\n").encode()).hexdigest()


def _controle_du_plan(chemin: str) -> str:
    f, lecteur = copie._lecteur(chemin)
    with f:
        for row in lecteur:
            if row and row[0] == plan.LIGNE_FIN and len(row) > 7 and row[1] == "FIN":
                return row[7]
    return ""


def lire_plans(chemins: list[str]) -> list[PlanLu]:
    if len(chemins) < 2:
        raise Refus("Il faut au moins deux plans à assembler.")
    lus = []
    for ch in chemins:
        try:
            info = copie.lire_plan(ch)
        except copie.Refus as e:
            raise Refus(f"{sur(ch)} : {e}") from None
        lus.append(PlanLu(os.path.abspath(ch), info, _controle_du_plan(ch)))
    for i, a in enumerate(lus):
        for b in lus[i + 1:]:
            if a.info.sha256 == b.info.sha256:
                raise Refus(f"Le même plan est donné deux fois : {sur(a.chemin)} et {sur(b.chemin)}.")
            if a.info.identite.get("serie") == b.info.identite.get("serie"):
                raise Refus(f"Deux plans du même disque : {sur(a.chemin)} et {sur(b.chemin)}. "
                            "Un assemblage réunit des disques différents (un plan par disque).")
    return sorted(lus, key=lambda p: p.info.sha256)


def assembler(chemins: list[str], afficher=None) -> Assemblage:
    """Lit et valide les plans, puis cherche toutes les collisions entre plans. N'écrit rien.
    Mémoire : une clé de 8 octets par cible, par dossier cible et par dossier qui reçoit des
    fichiers (comme plan.py)."""
    lus = lire_plans(chemins)
    a = Assemblage(plans=lus, sha_ensemble=sha_ensemble([p.info.sha256 for p in lus]))
    fichiers: dict = {}     # clé de cible -> indice du plan
    dossiers: dict = {}     # clé de dossier (ancêtre d'une cible) -> indice du premier plan
    parents: dict = {}      # clé du dossier qui contient directement un fichier -> indice du plan
    partages: set = set()   # dossiers partagés déjà signalés (une ligne par dossier)
    def noter(nature: str, cible: str, i: int, j: int) -> None:
        a.nb_collisions[nature] = a.nb_collisions.get(nature, 0) + 1
        if len(a.collisions) < LISTE_MAX:
            a.collisions.append((nature, cible, lus[i].chemin, lus[j].chemin))

    regles: dict = {}       # clé d'une destination de règle -> indice du plan
    dans_regle: set = set() # (destination de règle, plan) déjà signalés
    for i, p in enumerate(lus):
        for k, texte in destinations_regles(p.chemin, p.info.identite.get("sep") or os.sep).items():
            if k in regles and regles[k] != i:
                noter(C_DANS_REGLE, texte, i, regles[k])
            regles.setdefault(k, i)

    for i, p in enumerate(lus):
        if afficher:
            afficher(f"  plan {i + 1}/{len(lus)} : {sur(os.path.basename(p.chemin))} "
                     f"({nombre(p.info.n_copier)} fichiers à copier)")
        f_i, d_i, p_i = set(), set(), set()
        for e in copie.iterer_copier(p.chemin):
            k = plan.cle(e.cible)
            f_i.add(k)
            ancetres = [plan.cle(plan.SEP_CIBLE.join(e.parts[:n])) for n in range(1, len(e.parts))]
            d_i.update(ancetres)
            parent = ancetres[-1] if ancetres else RACINE
            p_i.add(parent)
            for n, kd in enumerate(ancetres, start=1):
                autre = regles.get(kd)
                if autre is not None and autre != i and (kd, i) not in dans_regle:
                    dans_regle.add((kd, i))
                    noter(C_DANS_REGLE, plan.SEP_CIBLE.join(e.parts[:n]), i, autre)
            if k in fichiers:
                noter(C_MEME_CIBLE, e.cible, i, fichiers[k])
            elif k in dossiers:
                noter(C_FICHIER_DOSSIER, e.cible, i, dossiers[k])
            else:
                for n, kd in enumerate(ancetres, start=1):
                    if kd in fichiers:
                        noter(C_FICHIER_DOSSIER, plan.SEP_CIBLE.join(e.parts[:n]), i, fichiers[kd])
                        break
            if parent in parents and parents[parent] != i and parent not in partages:
                partages.add(parent)
                noter(C_DOSSIER_PARTAGE, plan.SEP_CIBLE.join(e.parts[:-1]) or "(racine de la destination)",
                      i, parents[parent])
            n1 = e.parts[0] if len(e.parts) > 1 else "(racine)"
            n2 = e.parts[1] if len(e.parts) > 2 else ""
            v = a.volumes.setdefault((n1, n2, i), [0, 0])
            v[0] += 1
            v[1] += e.taille
        for k in f_i:
            fichiers.setdefault(k, i)
        for k in d_i:
            dossiers.setdefault(k, i)
        for k in p_i:
            parents.setdefault(k, i)
    return a


# --------------------------------------------------------------------------------------
# Écriture
# --------------------------------------------------------------------------------------


def _ligne_controle(a: Assemblage) -> list:
    info = {"format": FORMAT, "assembler": VERSION, "plans": len(a.plans),
            "collisions": sum(a.nb_collisions.values())}
    return [LIGNE_FIN, "FIN", a.statut, a.sha_ensemble,
            sum(p.info.n_copier for p in a.plans), sum(p.info.volume_copier for p in a.plans),
            json.dumps(info, ensure_ascii=False, sort_keys=True)]


def rendre_csv(a: Assemblage) -> str:
    o = io.StringIO()
    w = csv.writer(o, delimiter=";", lineterminator="\r\n")
    w.writerow(ENTETE)
    for p in a.plans:
        w.writerow([p.chemin, p.info.sha256, p.info.statut,
                    json.dumps(p.info.identite, ensure_ascii=False, sort_keys=True),
                    p.info.n_copier, p.info.volume_copier, p.controle])
    w.writerow(_ligne_controle(a))
    return o.getvalue()


def rendre_rapport(a: Assemblage) -> str:
    o = io.StringIO()
    w = o.write
    w("# Assemblage de plans\n\n")
    if a.statut == STATUT_KO:
        w("> **ASSEMBLAGE INCOMPLET** — copie.py le refusera. Des plans se marchent dessus "
          "(section 2) : corriger les règles, refaire le ou les plans, puis relancer assembler.py.\n\n")
    else:
        w("> **ASSEMBLAGE COMPLET** : aucun fichier, aucun dossier rempli ne se recouvre entre les "
          "plans. Ils peuvent être copiés dans la même destination, un disque à la fois.\n\n")
    w(f"*assembler.py v{VERSION} — {_dt.datetime.now():%d/%m/%Y %H:%M}. Aucun disque n'a été lu : "
      f"seulement les plans. Empreinte de l'ensemble : `{a.sha_ensemble[:16]}…`.*\n\n")
    w("## 1. Les plans\n\n| Plan | SHA-256 | Statut | Disque | Fichiers à copier | Volume |\n"
      "|---|---|---|---|---:|---:|\n")
    for p in a.plans:
        ident = p.info.identite
        disque = f"série {ident.get('serie')}, {ident.get('fs') or '?'}"
        w(f"| {scan._md(os.path.basename(p.chemin))} | `{p.info.sha256[:16]}…` | {p.info.statut} | "
          f"{scan._md(disque)} | {nombre(p.info.n_copier)} | {taille_lisible(p.info.volume_copier)} |\n")
    tot_n = sum(p.info.n_copier for p in a.plans)
    tot_v = sum(p.info.volume_copier for p in a.plans)
    w(f"| **Total** | | | | **{nombre(tot_n)}** | **{taille_lisible(tot_v)}** |\n\n")
    w("Contrôle de chaque plan (versions, règles) :\n\n")
    for p in a.plans:
        w(f"- {scan._md(os.path.basename(p.chemin))} : {scan._md(p.controle) or '—'}\n")
    w("\n## 2. Collisions entre plans\n\n")
    if not a.nb_collisions:
        w("Aucune.\n\n")
    else:
        for nature, nb in sorted(a.nb_collisions.items()):
            w(f"- {nature} : **{nombre(nb)}**\n")
        w(f"\n| Nature | Chemin cible | Plan | Autre plan |\n|---|---|---|---|\n")
        for nature, cible, p1, p2 in a.collisions:
            w(f"| {nature} | {scan._md(cible)} | {scan._md(os.path.basename(p1))} | "
              f"{scan._md(os.path.basename(p2))} |\n")
        if sum(a.nb_collisions.values()) > len(a.collisions):
            w(f"\n… liste limitée aux {LISTE_MAX} premières.\n")
        w("\n")
    w("## 3. Volumes par destination (deux premiers niveaux)\n\n| Niveau 1 | Niveau 2 | Plan | "
      "Fichiers | Volume |\n|---|---|---|---:|---:|\n")
    for (n1, n2, i), (nb, vol) in sorted(a.volumes.items(), key=lambda x: (x[0][0].casefold(),
                                                                             x[0][1].casefold(), x[0][2])):
        w(f"| {scan._md(n1)} | {scan._md(n2)} | {scan._md(os.path.basename(a.plans[i].chemin))} | "
          f"{nombre(nb)} | {taille_lisible(vol)} |\n")
    w("\n## 4. Suite\n\n")
    w("Copier chaque plan depuis son disque, dans la même destination, avec "
      "`copie.py copier PLAN SOURCE DESTINATION --assemblage <ce fichier .csv>`, puis vérifier la "
      "destination entière (`copie.py verifier DESTINATION --apres-ejection`) : elle n'est COMPLÈTE "
      "que lorsque tous les plans sont copiés et relus.\n")
    return o.getvalue()


def ecrire(a: Assemblage, sortie: str) -> tuple[str, str]:
    """Rapport d'abord, CSV ensuite (jamais de CSV sans rapport) ; jamais d'écrasement."""
    os.makedirs(sortie, exist_ok=True)
    horo = _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    base = f"assemblage_{horo}" + ("_INCOMPLET" if a.statut == STATUT_KO else "")
    temp_md = temp_csv = None
    try:
        temp_md = plan._temporaire(sortie, base + ".md")
        with open(temp_md, "w", encoding="utf-8", newline="\n") as f:
            f.write(rendre_rapport(a))
        temp_csv = plan._temporaire(sortie, base + ".csv")
        with open(temp_csv, "w", encoding="utf-8-sig", newline="") as f:
            f.write(rendre_csv(a))
        md = plan._publier(temp_md, sortie, base, ".md")
        temp_md = None
        cs = plan._publier(temp_csv, sortie, base, ".csv")
        temp_csv = None
    finally:
        for t in (temp_md, temp_csv):
            if t:
                try:
                    os.remove(t)
                except OSError:
                    pass
    return md, cs


# --------------------------------------------------------------------------------------
# Lecture d'un assemblage (pour copie.py)
# --------------------------------------------------------------------------------------


@dataclass
class InfoAssemblage:
    chemin: str
    sha256: str            # empreinte du FICHIER d'assemblage
    sha_ensemble: str
    statut: str
    plans: list            # [(chemin, sha256, identité, n_copier, volume_copier)]


def lire_assemblage(chemin: str) -> InfoAssemblage:
    """Valide un fichier d'assemblage. Refus au moindre doute ; rien n'est écrit."""
    try:
        sha = copie.sha256_fichier(chemin)
        with open(chemin, encoding="utf-8-sig", newline="") as f:
            rows = list(csv.reader(f, delimiter=";"))
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        raise Refus(f"Assemblage illisible : {e}") from None
    if not rows or rows[0] != ENTETE:
        raise Refus("Ce fichier n'est pas un assemblage d'assembler.py (en-tête inattendu).")
    if len(rows) < 2 or not rows[-1] or rows[-1][0] != LIGNE_FIN or rows[-1][1] != "FIN":
        raise Refus("Assemblage sans ligne de contrôle : tronqué, refusé.")
    fin = rows[-1]
    plans = []
    for k, row in enumerate(rows[1:-1], start=2):
        if len(row) != len(ENTETE):
            raise Refus(f"Assemblage : ligne {k}, {len(row)} champs au lieu de {len(ENTETE)}.")
        try:
            ident = json.loads(row[3])
            n, v = int(row[4]), int(row[5])
        except ValueError:
            raise Refus(f"Assemblage : ligne {k} illisible.") from None
        if not isinstance(ident, dict) or not re.fullmatch(r"[0-9a-f]{64}", row[1]):
            raise Refus(f"Assemblage : ligne {k} illisible.")
        plans.append((row[0], row[1], ident, n, v))
    if len(fin) != len(ENTETE):
        raise Refus("Assemblage : ligne de contrôle mal formée.")
    try:
        info = json.loads(fin[6])
        tot_n, tot_v = int(fin[4]), int(fin[5])
    except ValueError:
        raise Refus("Assemblage : ligne de contrôle illisible.") from None
    if not isinstance(info, dict) or info.get("format") != FORMAT or info.get("plans") != len(plans):
        raise Refus("Assemblage : format inconnu ou nombre de plans incohérent.")
    if tot_n != sum(p[3] for p in plans) or tot_v != sum(p[4] for p in plans):
        raise Refus("Assemblage : les totaux ne correspondent pas aux plans.")
    if fin[3] != sha_ensemble([p[1] for p in plans]):
        raise Refus("Assemblage : l'empreinte de l'ensemble ne correspond pas aux plans.")
    if len({p[1] for p in plans}) != len(plans) or len(plans) < 2:
        raise Refus("Assemblage : plans en double ou moins de deux plans.")
    if fin[2] not in (STATUT_OK, STATUT_KO):
        raise Refus("Assemblage : statut inconnu.")
    if not isinstance(info.get("collisions"), int) or (fin[2] == STATUT_OK) != (info["collisions"] == 0):
        raise Refus("Assemblage : statut incohérent avec le nombre de collisions (fichier modifié ?).")
    return InfoAssemblage(os.path.abspath(chemin), sha, fin[3], fin[2], plans)


# --------------------------------------------------------------------------------------
# Interface
# --------------------------------------------------------------------------------------


def assistant(entree=input, afficher=print):
    afficher("Assembler des plans : vérifier qu'ils peuvent aller dans une même destination.")
    defaut = scan._sortie_defaut()
    plans_trouves = sorted(x for x in glob.glob(os.path.join(defaut, "plan_*.csv"))
                           if "_INCOMPLET" not in os.path.basename(x))
    if plans_trouves:
        afficher(f"Plans complets trouvés dans {defaut} :")
        for k, x in enumerate(plans_trouves, start=1):
            afficher(f"  {k}. {os.path.basename(x)}")
    chemins = []
    while True:
        r = entree(f"Plan n° {len(chemins) + 1} (numéro ou chemin ; vide pour terminer) : ").strip().strip('"')
        if not r:
            break
        if r.isdigit() and 1 <= int(r) <= len(plans_trouves):
            r = plans_trouves[int(r) - 1]
        chemins.append(r)
    if len(chemins) < 2:
        afficher("Il faut au moins deux plans.")
        return None
    sortie = entree(f"Dossier du rapport [{defaut}] : ").strip().strip('"') or defaut
    return chemins, sortie


def main(argv=None, entree=input) -> int:
    scan._configurer_console()
    p = argparse.ArgumentParser(description="Vérifie que plusieurs plans peuvent être copiés dans une "
                                            "même destination.")
    p.add_argument("plans", nargs="*", help="plans (plan_*.csv), un par disque")
    p.add_argument("--sortie", help="dossier du rapport (par défaut : rapports\\ à côté des scripts)")
    p.add_argument("--version", action="version", version=f"assembler.py {VERSION}")
    args = p.parse_args(argv)
    if not args.plans:
        choix = assistant(entree=entree)
        if choix is None:
            return 1
        chemins, sortie = choix
    else:
        chemins = args.plans
        sortie = os.path.abspath(args.sortie) if args.sortie else scan._sortie_defaut()
    try:
        a = assembler(chemins, afficher=lambda t: print(t, flush=True))
    except Refus as exc:
        print(f"Refusé : {exc}", file=sys.stderr)
        return 1
    try:
        md, cs = ecrire(a, sortie)
    except OSError as exc:
        print(f"Erreur : impossible d'écrire dans {sur(sortie)} : {sur(str(exc))}", file=sys.stderr)
        return 1
    print(f"\nASSEMBLAGE {a.statut} : {len(a.plans)} plans, "
          f"{nombre(sum(p.info.n_copier for p in a.plans))} fichiers, "
          f"{taille_lisible(sum(p.info.volume_copier for p in a.plans))} à copier.")
    if a.nb_collisions:
        print(f"{nombre(sum(a.nb_collisions.values()))} collisions entre plans (voir le rapport).")
    print(f"Rapport : {md}\nAssemblage : {cs}")
    return 0 if a.statut == STATUT_OK else 2


if __name__ == "__main__":
    sys.exit(journal_cmd.executer("assembler", main))
