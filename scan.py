#!/usr/bin/env python3
"""TriSauvegardes — scan.py : analyse en lecture seule de la structure d'un disque de sauvegardes.

Utilisation :
    python scan.py                      # assistant pas à pas
    python scan.py E:\\ [--sortie DOSSIER] [--profondeur N] [--oui]

Garanties :
- aucun fichier du disque scanné n'est ouvert : seulement la liste des dossiers et les
  informations de taille et de date (os.scandir + stat) ;
- rien n'est écrit sur le disque scanné (sortie refusée si elle est dedans) ;
- liens, jonctions et dossiers « points d'analyse » ne sont pas suivis ;
- les rapports ne sont jamais écrasés.

Bibliothèque standard uniquement, Python 3.10 ou plus récent.
"""
from __future__ import annotations

import argparse
import csv
import datetime as _dt
import hashlib
import heapq
import io
import os
import re
import stat as _stat
import sys
import time
from dataclasses import dataclass, field

VERSION = "1.0"

# --------------------------------------------------------------------------------------
# Paramètres
# --------------------------------------------------------------------------------------

PROFONDEUR_DEFAUT = 3
ENFANTS_MAX_ARBRE = 15
SEUIL_DOUBLON = 10 * 1024 * 1024          # 10 Mo
SEUIL_NOM_EVOCATEUR = 10 * 1024 * 1024    # 10 Mo
GROUPES_DOUBLONS_MAX = 50
GROS_FICHIERS_MAX = 30
ERREURS_DETAILLEES_MAX = 200
EXTENSIONS_MAX = 25
INTERVALLE_PROGRESSION = 2.0              # secondes
ANNEE_MIN_PLAUSIBLE = 1980

FILE_ATTRIBUTE_REPARSE_POINT = 0x400
# Bit « name surrogate » des points d'analyse : liens symboliques, jonctions, points de montage.
# Les dossiers OneDrive « en ligne seulement » n'ont pas ce bit : on les parcourt (sans rien télécharger).
IO_REPARSE_TAG_NAME_SURROGATE = 0x20000000

CATEGORIES = {
    "Photos": {
        "jpg", "jpeg", "jpe", "png", "gif", "bmp", "tif", "tiff", "heic", "heif", "webp",
        "raw", "cr2", "cr3", "nef", "arw", "dng", "orf", "rw2", "raf", "srw", "pef", "psd",
    },
    "Vidéos": {
        "mp4", "mov", "avi", "mkv", "wmv", "mpg", "mpeg", "m4v", "3gp", "3g2", "mts", "m2ts",
        "ts", "vob", "flv", "webm", "divx", "asf",
    },
    "Audio": {"mp3", "wav", "wma", "flac", "aac", "m4a", "ogg", "opus", "aiff", "mid", "midi"},
    "Documents": {
        "pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "odt", "ods", "odp", "rtf", "txt",
        "csv", "pub", "xps", "epub", "md", "htm", "html", "eml", "msg", "pst", "ost", "vcf",
    },
    "Archives": {"zip", "rar", "7z", "tar", "gz", "bz2", "xz", "cab", "tgz"},
    "Images disque / sauvegardes": {
        "tib", "tibx", "vhd", "vhdx", "wim", "gho", "ghs", "mrimg", "bkf", "iso", "img",
        "vmdk", "dmg", "nrg", "cue", "wbcat",
    },
    "Programmes / système": {
        "exe", "dll", "sys", "msi", "cab", "ini", "dat", "log", "tmp", "lnk", "db", "cat",
        "mui", "inf", "drv", "ocx", "cpl", "manifest", "pf", "etl", "evtx", "jar", "class",
        "pyc", "so", "bat", "cmd", "ps1", "reg", "bin",
    },
}
AUTRES = "Autres"
ORDRE_CATEGORIES = list(CATEGORIES) + [AUTRES]
INDICE_CATEGORIE = {c: i for i, c in enumerate(ORDRE_CATEGORIES)}
CATEGORIE_PAR_EXT: dict[str, str] = {}
for _cat, _exts in CATEGORIES.items():
    for _e in _exts:
        CATEGORIE_PAR_EXT.setdefault(_e, _cat)

EXT_SAUVEGARDE = {"tib", "tibx", "vhd", "vhdx", "wim", "gho", "mrimg", "bkf", "iso"}

MARQUEURS_PROFIL = {
    "desktop": "bureau", "bureau": "bureau",
    "documents": "documents", "mes documents": "documents", "my documents": "documents",
    "downloads": "téléchargements", "téléchargements": "téléchargements",
    "pictures": "images", "images": "images", "mes images": "images", "my pictures": "images",
    "music": "musique", "musique": "musique", "ma musique": "musique", "my music": "musique",
    "videos": "vidéos", "vidéos": "vidéos", "mes vidéos": "vidéos", "my videos": "vidéos",
    "appdata": "appdata", "favorites": "favoris", "favoris": "favoris",
    "contacts": "contacts", "saved games": "jeux", "ntuser.dat": "ntuser",
}
MARQUEURS_SYSTEME = {
    "windows", "program files", "program files (x86)", "users", "documents and settings",
    "programdata", "$recycle.bin", "recycler", "system volume information", "pagefile.sys",
    "hiberfil.sys", "boot.ini", "bootmgr",
}
MARQUEURS = set(MARQUEURS_PROFIL) | MARQUEURS_SYSTEME
NOMS_OUTIL_SAUVEGARDE = {"windowsimagebackup": "Image système Windows",
                         "filehistory": "Historique des fichiers Windows"}
DOSSIERS_SYSTEME_REFUS_ATTENDU = {"system volume information", "$recycle.bin", "recycler",
                                  "found.000", "config.msi"}

RE_NOM_EVOCATEUR = re.compile(
    r"(sauvegard|backup|\bsave\b|\bsvg\b|\bcopie\b|archive|\bancien|\bold\b|\bbkp\b|\bbak\b)",
    re.IGNORECASE)
RE_ANNEE = re.compile(r"(?<!\d)(19[89]\d|20[0-4]\d)(?!\d)")
PROFONDEUR_MAX_ANNEE = 2

# --------------------------------------------------------------------------------------
# Outils
# --------------------------------------------------------------------------------------


def sur(texte: str) -> str:
    """Rend un nom affichable/écrivable en UTF-8 même s'il contient des caractères invalides."""
    return texte.encode("utf-8", "backslashreplace").decode("utf-8")


def taille_lisible(octets: int) -> str:
    unites = ["o", "Ko", "Mo", "Go", "To"]
    valeur = float(octets)
    for unite in unites:
        if valeur < 1024 or unite == unites[-1]:
            if unite == "o":
                return f"{int(valeur)} o"
            return f"{valeur:.1f} {unite}".replace(".", ",")
        valeur /= 1024
    return f"{octets} o"  # pragma: no cover


def nombre(n: int) -> str:
    return f"{n:,}".replace(",", " ")


def extension(nom: str) -> str:
    base, point, ext = nom.rpartition(".")
    if not point or not base.strip("."):
        return ""
    return ext.lower()


def neutraliser_cellule(valeur):
    """Empêche Excel d'interpréter un nom de fichier comme une formule."""
    if isinstance(valeur, str) and valeur[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + valeur
    return valeur


def normaliser_racine(chemin: str) -> str:
    """'E:' -> 'E:\\' (sinon Windows comprend « dossier courant de E: »)."""
    chemin = chemin.strip().strip('"')
    if re.fullmatch(r"[A-Za-z]:", chemin):
        chemin += "\\"
    return os.path.abspath(chemin)


def chemin_long(chemin: str) -> str:
    """Préfixe \\\\?\\ sous Windows pour dépasser 260 caractères."""
    if os.name != "nt" or chemin.startswith("\\\\?\\"):
        return chemin
    if chemin.startswith("\\\\"):
        return "\\\\?\\UNC\\" + chemin[2:]
    return "\\\\?\\" + chemin


def _comparable(chemin: str) -> str:
    chemin = os.path.realpath(chemin)
    if chemin.startswith("\\\\?\\UNC\\"):
        chemin = "\\\\" + chemin[8:]
    elif chemin.startswith("\\\\?\\"):
        chemin = chemin[4:]
    return os.path.normcase(chemin)


def est_dans(chemin: str, racine: str) -> bool:
    """Vrai si `chemin` est `racine` ou se trouve dessous (liens résolus, casse ignorée sous Windows)."""
    c, r = _comparable(chemin), _comparable(racine)
    try:
        return os.path.commonpath([c, r]) == r
    except ValueError:  # lecteurs différents
        return False


def annee_de(mtime: float, annee_max: int) -> int | None:
    try:
        annee = _dt.datetime.fromtimestamp(mtime).year
    except (OverflowError, OSError, ValueError):
        return None
    if annee < ANNEE_MIN_PLAUSIBLE or annee > annee_max:
        return None
    return annee


def type_erreur(exc: OSError, nom_dossier: str) -> str:
    if nom_dossier.lower() in DOSSIERS_SYSTEME_REFUS_ATTENDU:
        return "Dossier système (refus attendu)"
    if isinstance(exc, PermissionError):
        return "Accès refusé"
    if isinstance(exc, FileNotFoundError):
        return "Introuvable (disparu ou chemin trop long)"
    if getattr(exc, "winerror", None) == 206 or getattr(exc, "errno", None) == 36:
        return "Chemin trop long"
    return f"Autre erreur ({type(exc).__name__})"


# --------------------------------------------------------------------------------------
# Modèle
# --------------------------------------------------------------------------------------


class Dossier:
    __slots__ = ("nom", "parent", "profondeur", "enfants", "noms_entrees",
                 "nb_fichiers", "volume", "sous_fichiers", "sous_volume", "sous_dossiers",
                 "date_min", "date_max", "volume_cat", "signature", "empreinte",
                 "incomplet", "liste", "nb_liens")

    def __init__(self, nom: str, parent: int | None, profondeur: int):
        self.nom = nom
        self.parent = parent
        self.profondeur = profondeur
        self.enfants: list[int] = []
        self.noms_entrees: set[str] = set()
        self.nb_fichiers = 0
        self.volume = 0
        self.sous_fichiers = 0
        self.sous_volume = 0
        self.sous_dossiers = 0
        self.date_min: float | None = None
        self.date_max: float | None = None
        self.volume_cat = [0] * len(ORDRE_CATEGORIES)
        self.signature = b""
        self.empreinte = b""
        self.incomplet = False
        self.liste = False
        self.nb_liens = 0


@dataclass
class Resultat:
    racine: str
    debut: float
    fin: float = 0.0
    interrompu: bool = False
    dossiers: list[Dossier] = field(default_factory=list)
    nb_fichiers: int = 0
    volume: int = 0
    cat_nb: dict = field(default_factory=lambda: {c: 0 for c in ORDRE_CATEGORIES})
    cat_volume: dict = field(default_factory=lambda: {c: 0 for c in ORDRE_CATEGORIES})
    ext_nb: dict = field(default_factory=dict)
    ext_volume: dict = field(default_factory=dict)
    annees: dict = field(default_factory=dict)          # année ou None -> volume
    annees_nb: dict = field(default_factory=dict)
    gros_fichiers: list = field(default_factory=list)   # tas (taille, chemin)
    fichiers_sauvegarde: list = field(default_factory=list)  # (chemin, taille)
    liens: list = field(default_factory=list)
    nb_liens: int = 0
    erreurs: list = field(default_factory=list)
    erreurs_par_type: dict = field(default_factory=dict)
    redondant_nb: int = 0
    redondant_volume: int = 0

    def chemin(self, idx: int) -> str:
        morceaux = []
        while idx is not None:
            d = self.dossiers[idx]
            if d.parent is None:
                break
            morceaux.append(d.nom)
            idx = d.parent
        return os.path.join(self.racine, *reversed(morceaux)) if morceaux else self.racine


# --------------------------------------------------------------------------------------
# Scan
# --------------------------------------------------------------------------------------


def _noter_erreur(res: Resultat, chemin: str, exc: OSError, nom: str) -> None:
    genre = type_erreur(exc, nom)
    res.erreurs_par_type[genre] = res.erreurs_par_type.get(genre, 0) + 1
    if len(res.erreurs) < ERREURS_DETAILLEES_MAX:
        res.erreurs.append((chemin, genre, sur(str(getattr(exc, "strerror", None) or exc))))


def scanner(racine: str, afficher=None, horloge=time.monotonic) -> Resultat:
    """Parcourt `racine` sans rien ouvrir ni écrire. `afficher(texte)` reçoit la progression."""
    racine = normaliser_racine(racine)
    res = Resultat(racine=racine, debut=time.time())
    annee_max = _dt.date.today().year + 1
    compteurs_noms: dict[int, int] = {}
    dossiers = res.dossiers
    dossiers.append(Dossier(os.path.basename(racine.rstrip("\\/")) or racine, None, 0))
    a_faire = [0]
    nb_entrees = 0
    prochain_affichage = horloge() + INTERVALLE_PROGRESSION

    def chemin_systeme(idx: int) -> str:
        return chemin_long(res.chemin(idx))

    try:
        while a_faire:
            idx = a_faire.pop()
            d = dossiers[idx]
            chemin = res.chemin(idx)
            sig: list[tuple[str, int]] = []
            try:
                it = os.scandir(chemin_systeme(idx))
            except OSError as exc:
                d.incomplet = True
                _noter_erreur(res, sur(chemin), exc, d.nom)
                continue
            with it:
                while True:
                    try:
                        entree = next(it)
                    except StopIteration:
                        break
                    except OSError as exc:
                        d.incomplet = True
                        _noter_erreur(res, sur(chemin), exc, d.nom)
                        break
                    nom = entree.name
                    nb_entrees += 1
                    if afficher and nb_entrees % 500 == 0 and horloge() >= prochain_affichage:
                        prochain_affichage = horloge() + INTERVALLE_PROGRESSION
                        afficher(_ligne_progression(res, chemin))
                    nom_min = nom.lower()
                    if nom_min in MARQUEURS:
                        d.noms_entrees.add(nom_min)
                    try:
                        st = entree.stat(follow_symlinks=False)
                        est_lien = entree.is_symlink()
                        est_jonction = getattr(entree, "is_junction", lambda: False)()
                        est_rep = _stat.S_ISDIR(st.st_mode)
                        reparse = getattr(st, "st_file_attributes", 0) & FILE_ATTRIBUTE_REPARSE_POINT
                        tag = getattr(st, "st_reparse_tag", 0)
                    except OSError as exc:
                        d.incomplet = True
                        _noter_erreur(res, sur(os.path.join(chemin, nom)), exc, nom)
                        continue
                    # Dossier point d'analyse : on ne le suit pas s'il redirige ailleurs, ou dans le doute.
                    redirige = est_rep and reparse and (not tag or tag & IO_REPARSE_TAG_NAME_SURROGATE)
                    if est_lien or est_jonction or redirige:
                        res.nb_liens += 1
                        d.nb_liens += 1
                        if len(res.liens) < ERREURS_DETAILLEES_MAX:
                            res.liens.append(sur(os.path.join(chemin, nom)))
                        continue
                    if est_rep:
                        enfant = Dossier(nom, idx, d.profondeur + 1)
                        dossiers.append(enfant)
                        d.enfants.append(len(dossiers) - 1)
                        a_faire.append(len(dossiers) - 1)
                        continue
                    if not _stat.S_ISREG(st.st_mode):
                        continue  # périphériques, tubes… (n'existent pas sur un disque Windows)
                    taille = st.st_size
                    ext = extension(nom)
                    cat = CATEGORIE_PAR_EXT.get(ext, AUTRES)
                    ic = INDICE_CATEGORIE[cat]
                    d.nb_fichiers += 1
                    d.volume += taille
                    d.volume_cat[ic] += taille
                    res.nb_fichiers += 1
                    res.volume += taille
                    res.cat_nb[cat] += 1
                    res.cat_volume[cat] += taille
                    cle_ext = ext or "(sans extension)"
                    res.ext_nb[cle_ext] = res.ext_nb.get(cle_ext, 0) + 1
                    res.ext_volume[cle_ext] = res.ext_volume.get(cle_ext, 0) + taille
                    annee = annee_de(st.st_mtime, annee_max)
                    res.annees[annee] = res.annees.get(annee, 0) + taille
                    res.annees_nb[annee] = res.annees_nb.get(annee, 0) + 1
                    if annee is not None:
                        if d.date_min is None or st.st_mtime < d.date_min:
                            d.date_min = st.st_mtime
                        if d.date_max is None or st.st_mtime > d.date_max:
                            d.date_max = st.st_mtime
                    if len(res.gros_fichiers) < GROS_FICHIERS_MAX:
                        heapq.heappush(res.gros_fichiers, (taille, sur(os.path.join(chemin, nom))))
                    elif taille > res.gros_fichiers[0][0]:
                        heapq.heapreplace(res.gros_fichiers, (taille, sur(os.path.join(chemin, nom))))
                    if ext in EXT_SAUVEGARDE:
                        res.fichiers_sauvegarde.append((sur(os.path.join(chemin, nom)), taille))
                    if taille > 0:
                        cle = hash((nom_min, taille))
                        deja = compteurs_noms.get(cle, 0)
                        if deja:
                            res.redondant_nb += 1
                            res.redondant_volume += taille
                        compteurs_noms[cle] = deja + 1
                    sig.append((nom_min, taille))
            d.liste = True
            sig.sort()
            h = hashlib.blake2b(digest_size=16)
            for n, t in sig:
                h.update(sur(n).encode("utf-8") + b"\0" + str(t).encode() + b"\n")
            d.signature = h.digest()
    except KeyboardInterrupt:
        res.interrompu = True

    _consolider(res)
    res.fin = time.time()
    return res


def _ligne_progression(res: Resultat, chemin: str) -> str:
    duree = time.time() - res.debut
    texte = sur(chemin)
    if len(texte) > 70:
        texte = "…" + texte[-69:]
    return (f"  {nombre(res.nb_fichiers)} fichiers, {taille_lisible(res.volume)}, "
            f"{nombre(len(res.dossiers))} dossiers, {int(duree)} s — {texte}")


def _consolider(res: Resultat) -> None:
    """Remonte les totaux et calcule les empreintes, des feuilles vers la racine."""
    dossiers = res.dossiers
    for d in dossiers:
        d.sous_fichiers = d.nb_fichiers
        d.sous_volume = d.volume
        if not d.liste:
            d.incomplet = True
    for idx in range(len(dossiers) - 1, -1, -1):
        d = dossiers[idx]
        h = hashlib.blake2b(d.signature, digest_size=16)
        for e in sorted(d.enfants, key=lambda i: dossiers[i].nom.lower()):
            enfant = dossiers[e]
            h.update(b"/" + sur(enfant.nom.lower()).encode("utf-8") + b"\0" + enfant.empreinte)
        d.empreinte = h.digest()
        if d.parent is not None:
            p = dossiers[d.parent]
            p.sous_fichiers += d.sous_fichiers
            p.sous_volume += d.sous_volume
            p.sous_dossiers += 1 + d.sous_dossiers
            p.incomplet = p.incomplet or d.incomplet
            for i, v in enumerate(d.volume_cat):
                p.volume_cat[i] += v
            if d.date_min is not None and (p.date_min is None or d.date_min < p.date_min):
                p.date_min = d.date_min
            if d.date_max is not None and (p.date_max is None or d.date_max > p.date_max):
                p.date_max = d.date_max


# --------------------------------------------------------------------------------------
# Analyse
# --------------------------------------------------------------------------------------


@dataclass
class Candidat:
    idx: int
    genres: list
    dans: int | None = None


def reperer_sauvegardes(res: Resultat) -> list[Candidat]:
    candidats: dict[int, Candidat] = {}
    for idx, d in enumerate(res.dossiers):
        genres = []
        noms = d.noms_entrees
        profil = {MARQUEURS_PROFIL[n] for n in noms if n in MARQUEURS_PROFIL}
        if len(profil) >= 2:
            genres.append("Profil utilisateur (" + ", ".join(sorted(profil)) + ")")
        systeme = noms & MARQUEURS_SYSTEME
        if len(systeme) >= 2:
            genres.append("Copie de disque système")
        nom = d.nom.lower()
        if nom in NOMS_OUTIL_SAUVEGARDE and d.parent is not None:
            genres.append(NOMS_OUTIL_SAUVEGARDE[nom])
        if d.parent is not None and d.sous_volume >= SEUIL_NOM_EVOCATEUR:
            if RE_NOM_EVOCATEUR.search(d.nom):
                genres.append("Nom évocateur")
            elif d.profondeur <= PROFONDEUR_MAX_ANNEE and RE_ANNEE.search(d.nom):
                genres.append("Année dans le nom")
        if genres:
            candidats[idx] = Candidat(idx, genres)
    for c in candidats.values():
        p = res.dossiers[c.idx].parent
        while p is not None:
            if p in candidats:
                c.dans = p
                break
            p = res.dossiers[p].parent
    return sorted(candidats.values(), key=lambda c: res.chemin(c.idx).lower())


def arborescences_identiques(res: Resultat) -> list[list[int]]:
    """Groupes maximaux de dossiers de même empreinte (noms + tailles), complets et assez gros."""
    if res.interrompu:
        return []
    groupes: dict[bytes, list[int]] = {}
    for idx, d in enumerate(res.dossiers):
        if d.parent is None or d.incomplet or d.sous_fichiers == 0 or d.sous_volume < SEUIL_DOUBLON:
            continue
        groupes.setdefault(d.empreinte, []).append(idx)
    multiples = {fp: m for fp, m in groupes.items() if len(m) >= 2}
    resultat = []
    for fp, membres in multiples.items():
        parents = [res.dossiers[m].parent for m in membres]
        if all(p is not None and res.dossiers[p].parent is not None for p in parents):
            fps = {res.dossiers[p].empreinte for p in parents}
            if len(fps) == 1:
                fp_parent = next(iter(fps))
                if fp_parent in multiples and len(set(parents)) == len(parents):
                    continue  # déjà couvert par le groupe des parents
        resultat.append(sorted(membres, key=lambda i: res.chemin(i).lower()))
    resultat.sort(key=lambda m: -res.dossiers[m[0]].sous_volume * (len(m) - 1))
    return resultat


def categorie_dominante(d: Dossier) -> str:
    total = sum(d.volume_cat)
    if not total:
        return ""
    i = max(range(len(d.volume_cat)), key=lambda k: d.volume_cat[k])
    return f"{ORDRE_CATEGORIES[i]} {round(100 * d.volume_cat[i] / total)} %"


def periode(d: Dossier) -> str:
    if d.date_min is None:
        return ""
    a = _dt.datetime.fromtimestamp(d.date_min).year
    b = _dt.datetime.fromtimestamp(d.date_max).year
    return str(a) if a == b else f"{a}–{b}"


# --------------------------------------------------------------------------------------
# Rapports
# --------------------------------------------------------------------------------------


def rendre_rapport(res: Resultat, profondeur: int) -> str:
    o = io.StringIO()
    w = o.write
    d0 = res.dossiers[0]
    w(f"# Analyse de structure — {sur(res.racine)}\n\n")
    if res.interrompu:
        w("> **SCAN INTERROMPU** : ce rapport est partiel. Les chiffres ne couvrent que la partie "
          "parcourue et la recherche d'arborescences identiques n'a pas été faite.\n\n")
    w(f"*scan.py v{VERSION} — {_dt.datetime.fromtimestamp(res.debut):%d/%m/%Y %H:%M}, "
      f"durée {int(res.fin - res.debut)} s. Lecture seule : aucun fichier ouvert, aucun fichier créé ni modifié sur le disque.*\n\n")

    w("## 1. Résumé\n\n")
    w(f"- Fichiers : **{nombre(res.nb_fichiers)}** ({taille_lisible(res.volume)})\n")
    w(f"- Dossiers : {nombre(len(res.dossiers))}\n")
    w(f"- Période (date de modification) : {periode(d0) or '—'}\n")
    w(f"- Liens / jonctions non suivis : {nombre(res.nb_liens)}\n")
    w(f"- Erreurs d'accès : {nombre(sum(res.erreurs_par_type.values()))}\n")
    w(f"- Fichiers « même nom + même taille » en plusieurs exemplaires : {nombre(res.redondant_nb)} "
      f"exemplaires en trop, soit **{taille_lisible(res.redondant_volume)}** probablement redondants "
      f"(estimation sans lecture du contenu)\n\n")

    w("## 2. Types de fichiers\n\n| Catégorie | Fichiers | Volume |\n|---|---:|---:|\n")
    for c in ORDRE_CATEGORIES:
        if res.cat_nb[c]:
            w(f"| {c} | {nombre(res.cat_nb[c])} | {taille_lisible(res.cat_volume[c])} |\n")
    w(f"\n**{EXTENSIONS_MAX} premières extensions (par volume)**\n\n| Extension | Fichiers | Volume |\n|---|---:|---:|\n")
    for ext in sorted(res.ext_volume, key=lambda e: (-res.ext_volume[e], e))[:EXTENSIONS_MAX]:
        w(f"| {sur(ext)} | {nombre(res.ext_nb[ext])} | {taille_lisible(res.ext_volume[ext])} |\n")

    w("\n## 3. Volume par année de modification\n\n| Année | Fichiers | Volume |\n|---|---:|---:|\n")
    for a in sorted(res.annees, key=lambda x: (x is None, x or 0)):
        libelle = str(a) if a is not None else "date aberrante"
        w(f"| {libelle} | {nombre(res.annees_nb[a])} | {taille_lisible(res.annees[a])} |\n")

    w(f"\n## 4. Arborescence (profondeur {profondeur}, {ENFANTS_MAX_ARBRE} plus gros dossiers par niveau)\n\n```\n")
    _arbre(res, 0, "", profondeur, w, est_racine=True)
    w("```\n")

    w("\n## 5. Sauvegardes repérées\n\n")
    candidats = reperer_sauvegardes(res)
    if not candidats:
        w("Aucune.\n")
    else:
        w("| Dossier | Indices | Volume | Fichiers | Période | Dans |\n|---|---|---:|---:|---|---|\n")
        for c in candidats:
            d = res.dossiers[c.idx]
            dans = _rel(res, c.dans) if c.dans is not None else ""
            w(f"| {_md(_rel(res, c.idx))} | {'; '.join(c.genres)} | {taille_lisible(d.sous_volume)} | "
              f"{nombre(d.sous_fichiers)} | {periode(d)} | {_md(dans)} |\n")
    if res.fichiers_sauvegarde:
        w("\n**Fichiers d'image disque ou de logiciel de sauvegarde**\n\n| Fichier | Taille |\n|---|---:|\n")
        for chemin, taille in sorted(res.fichiers_sauvegarde, key=lambda x: -x[1])[:100]:
            w(f"| {_md(_rel_chemin(res, chemin))} | {taille_lisible(taille)} |\n")
        if len(res.fichiers_sauvegarde) > 100:
            w(f"\n… et {nombre(len(res.fichiers_sauvegarde) - 100)} autres.\n")

    w("\n## 6. Arborescences probablement identiques\n\n")
    if res.interrompu:
        w("Non calculé (scan interrompu).\n")
    else:
        groupes = arborescences_identiques(res)
        w("Mêmes noms et mêmes tailles à tous les niveaux. **Contenu non vérifié.** "
          f"Seuls les dossiers complets de plus de {taille_lisible(SEUIL_DOUBLON)} sont considérés.\n\n")
        if not groupes:
            w("Aucune.\n")
        total = 0
        for n, membres in enumerate(groupes[:GROUPES_DOUBLONS_MAX], 1):
            d = res.dossiers[membres[0]]
            gain = d.sous_volume * (len(membres) - 1)
            total += gain
            w(f"**Groupe {n}** — {len(membres)} exemplaires de {taille_lisible(d.sous_volume)} "
              f"({nombre(d.sous_fichiers)} fichiers), {taille_lisible(gain)} en trop :\n\n")
            for m in membres:
                w(f"- {_md(_rel(res, m))}\n")
            w("\n")
        if len(groupes) > GROUPES_DOUBLONS_MAX:
            w(f"… et {len(groupes) - GROUPES_DOUBLONS_MAX} autres groupes.\n\n")
        if groupes:
            w(f"Volume en trop dans les groupes affichés : **{taille_lisible(total)}**.\n")

    w(f"\n## 7. Les {GROS_FICHIERS_MAX} plus gros fichiers\n\n| Fichier | Taille |\n|---|---:|\n")
    for taille, chemin in sorted(res.gros_fichiers, reverse=True):
        w(f"| {_md(_rel_chemin(res, chemin))} | {taille_lisible(taille)} |\n")

    w("\n## 8. Erreurs et liens\n\n")
    if not res.erreurs_par_type and not res.nb_liens:
        w("Aucune.\n")
    for genre, n in sorted(res.erreurs_par_type.items()):
        w(f"- {genre} : {nombre(n)}\n")
    if res.erreurs:
        w("\n| Chemin | Type | Message |\n|---|---|---|\n")
        for chemin, genre, msg in res.erreurs:
            w(f"| {_md(chemin)} | {genre} | {_md(msg)} |\n")
        reste = sum(res.erreurs_par_type.values()) - len(res.erreurs)
        if reste > 0:
            w(f"\n… et {nombre(reste)} autres erreurs.\n")
    if res.liens:
        w(f"\n**Liens et jonctions non suivis ({nombre(res.nb_liens)})**\n\n")
        for l in res.liens:
            w(f"- {_md(l)}\n")
        if res.nb_liens > len(res.liens):
            w(f"\n… et {nombre(res.nb_liens - len(res.liens))} autres.\n")
    return o.getvalue()


def _md(texte: str) -> str:
    return sur(texte).replace("|", "\\|").replace("\n", " ").replace("\r", " ")


def _rel(res: Resultat, idx: int) -> str:
    return _rel_chemin(res, res.chemin(idx))


def _rel_chemin(res: Resultat, chemin: str) -> str:
    if chemin == res.racine:
        return "(racine)"
    rel = os.path.relpath(chemin, res.racine) if chemin.startswith(res.racine) else chemin
    return sur(rel)


def _arbre(res: Resultat, idx: int, prefixe: str, profondeur: int, w, est_racine=False) -> None:
    d = res.dossiers[idx]
    nom = sur(res.racine if est_racine else d.nom) + ("  [incomplet]" if d.incomplet else "")
    w(f"{nom}  —  {taille_lisible(d.sous_volume)}, {nombre(d.sous_fichiers)} fichiers"
      + (f", {periode(d)}" if periode(d) else "")
      + (f", {categorie_dominante(d)}" if categorie_dominante(d) else "") + "\n")
    if d.profondeur >= profondeur or not d.enfants:
        return
    enfants = sorted(d.enfants, key=lambda i: (-res.dossiers[i].sous_volume, res.dossiers[i].nom.lower()))
    montres, caches = enfants[:ENFANTS_MAX_ARBRE], enfants[ENFANTS_MAX_ARBRE:]
    for n, e in enumerate(montres):
        dernier = n == len(montres) - 1 and not caches
        w(prefixe + ("└─ " if dernier else "├─ "))
        _arbre(res, e, prefixe + ("   " if dernier else "│  "), profondeur, w)
    if caches:
        vol = sum(res.dossiers[i].sous_volume for i in caches)
        w(prefixe + f"└─ … {nombre(len(caches))} autres dossiers, {taille_lisible(vol)}\n")


def lignes_csv(res: Resultat):
    yield ["Chemin", "Profondeur", "Fichiers (dossier seul)", "Octets (dossier seul)",
           "Fichiers (avec sous-dossiers)", "Octets (avec sous-dossiers)", "Sous-dossiers",
           "Première année", "Dernière année", "Catégorie dominante", "Incomplet"]
    for idx, d in enumerate(res.dossiers):
        a = _dt.datetime.fromtimestamp(d.date_min).year if d.date_min is not None else ""
        b = _dt.datetime.fromtimestamp(d.date_max).year if d.date_max is not None else ""
        yield [neutraliser_cellule(_rel(res, idx)), d.profondeur, d.nb_fichiers, d.volume,
               d.sous_fichiers, d.sous_volume, d.sous_dossiers, a, b, categorie_dominante(d),
               "oui" if d.incomplet else ""]


def _ecrire_sans_ecraser(dossier: str, base: str, ext: str, ecrire) -> str:
    """Réserve un nom libre (création exclusive), écrit dans un temporaire, puis remplace la réservation."""
    n = 0
    while True:
        nom = f"{base}{'' if n == 0 else f'_{n}'}{ext}"
        final = os.path.join(dossier, nom)
        try:
            with open(final, "x"):
                pass
            break
        except FileExistsError:
            n += 1
    temp = final + ".partiel"
    try:
        ecrire(temp)
        os.replace(temp, final)
    except BaseException:
        for f in (temp, final):
            try:
                os.remove(f)
            except OSError:
                pass
        raise
    return final


def ecrire_rapports(res: Resultat, sortie: str, profondeur: int) -> tuple[str, str]:
    if est_dans(sortie, res.racine):
        raise ValueError("Le dossier de sortie est sur le disque scanné : refusé.")
    os.makedirs(sortie, exist_ok=True)
    horo = _dt.datetime.fromtimestamp(res.debut).strftime("%Y%m%d_%H%M%S")
    texte = rendre_rapport(res, profondeur)

    def ecrire_md(chemin):
        with open(chemin, "w", encoding="utf-8", newline="\n") as f:
            f.write(texte)

    def ecrire_csv(chemin):
        with open(chemin, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f, delimiter=";")
            for ligne in lignes_csv(res):
                writer.writerow(ligne)

    md = _ecrire_sans_ecraser(sortie, f"scan_{horo}", ".md", ecrire_md)
    cs = _ecrire_sans_ecraser(sortie, f"dossiers_{horo}", ".csv", ecrire_csv)
    return md, cs


# --------------------------------------------------------------------------------------
# Interface
# --------------------------------------------------------------------------------------


def _sortie_defaut() -> str:
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "rapports")


def lecteurs_disponibles() -> list[str]:
    if os.name != "nt":
        return []
    if hasattr(os, "listdrives"):
        try:
            return list(os.listdrives())
        except OSError:
            pass
    return [f"{l}:\\" for l in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" if os.path.exists(f"{l}:\\")]


def verifier(racine: str, sortie: str) -> str | None:
    """Renvoie un message d'erreur, ou None si tout va bien."""
    if not os.path.isdir(chemin_long(racine)):
        return f"Le dossier à analyser n'existe pas ou n'est pas un dossier : {sur(racine)}"
    if est_dans(sortie, racine):
        return (f"Le dossier de sortie ({sur(sortie)}) est sur le disque analysé. "
                "Choisissez un dossier ailleurs avec --sortie (rien ne doit être écrit sur ce disque).")
    return None


def assistant(entree=input, afficher=print) -> tuple[str, str, int] | None:
    afficher("TriSauvegardes — analyse de structure (lecture seule)\n")
    lecteurs = lecteurs_disponibles()
    if lecteurs:
        afficher("Lecteurs présents : " + "  ".join(lecteurs))
    racine = entree("Dossier ou disque à analyser (ex. E:\\) : ").strip()
    if not racine:
        afficher("Abandon : aucun dossier indiqué.")
        return None
    racine = normaliser_racine(racine)
    defaut = _sortie_defaut()
    sortie = entree(f"Dossier des rapports [{defaut}] : ").strip().strip('"') or defaut
    sortie = os.path.abspath(sortie)
    prof = entree(f"Profondeur de l'arbre dans le rapport [{PROFONDEUR_DEFAUT}] : ").strip()
    try:
        profondeur = int(prof) if prof else PROFONDEUR_DEFAUT
        if profondeur < 1:
            raise ValueError
    except ValueError:
        afficher("Abandon : la profondeur doit être un nombre entier positif.")
        return None
    erreur = verifier(racine, sortie)
    if erreur:
        afficher("Abandon : " + erreur)
        return None
    afficher(f"\nAnalyse de {sur(racine)}, rapports dans {sur(sortie)}, profondeur {profondeur}.")
    afficher("Rien ne sera ouvert ni modifié sur le disque analysé.")
    if entree("Lancer ? (o/n) : ").strip().lower() not in ("o", "oui", "y", "yes"):
        afficher("Abandon.")
        return None
    return racine, sortie, profondeur


def _configurer_console() -> None:
    for flux in (sys.stdout, sys.stderr):
        try:
            flux.reconfigure(errors="backslashreplace")
        except (AttributeError, ValueError):
            pass


def main(argv=None, entree=input) -> int:
    _configurer_console()
    parser = argparse.ArgumentParser(
        description="Analyse en lecture seule la structure d'un disque de sauvegardes.")
    parser.add_argument("racine", nargs="?", help="dossier ou disque à analyser (ex. E:\\)")
    parser.add_argument("--sortie", help="dossier des rapports (par défaut : rapports\\ à côté de scan.py)")
    parser.add_argument("--profondeur", type=int, default=PROFONDEUR_DEFAUT,
                        help=f"profondeur de l'arbre dans le rapport (défaut {PROFONDEUR_DEFAUT})")
    parser.add_argument("--version", action="version", version=f"scan.py {VERSION}")
    args = parser.parse_args(argv)

    if args.racine is None:
        choix = assistant(entree=entree)
        if choix is None:
            return 1
        racine, sortie, profondeur = choix
    else:
        racine = normaliser_racine(args.racine)
        sortie = os.path.abspath(args.sortie) if args.sortie else _sortie_defaut()
        profondeur = args.profondeur
        if profondeur < 1:
            print("Erreur : --profondeur doit être au moins 1.", file=sys.stderr)
            return 1
        erreur = verifier(racine, sortie)
        if erreur:
            print("Erreur : " + erreur, file=sys.stderr)
            return 1

    print(f"Analyse de {sur(racine)} en cours… (Ctrl+C pour arrêter : un rapport partiel sera écrit)")
    res = scanner(racine, afficher=lambda t: print(t, flush=True))
    try:
        md, cs = ecrire_rapports(res, sortie, profondeur)
    except (OSError, ValueError) as exc:
        print(f"Erreur : impossible d'écrire les rapports dans {sur(sortie)} : {sur(str(exc))}", file=sys.stderr)
        return 1
    statut = "INTERROMPU — rapport partiel" if res.interrompu else "terminé"
    print(f"\nScan {statut} : {nombre(res.nb_fichiers)} fichiers, {taille_lisible(res.volume)}, "
          f"{nombre(len(res.dossiers))} dossiers, {nombre(sum(res.erreurs_par_type.values()))} erreurs.")
    print(f"Rapport : {sur(md)}\nTableau des dossiers : {sur(cs)}")
    return 130 if res.interrompu else 0


if __name__ == "__main__":
    sys.exit(main())
