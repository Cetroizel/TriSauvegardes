#!/usr/bin/env python3
"""TriSauvegardes — scan.py : analyse en lecture seule de la structure d'un disque de sauvegardes.

Utilisation :
    python scan.py                      # assistant pas à pas
    python scan.py E:\\ [--sortie DOSSIER] [--profondeur N] [--oui]

Sorties : rapport (scan_*.md), tableau des dossiers (dossiers_*.csv) et inventaire de tous les
fichiers (fichiers_*.csv.gz, pour comparer.py).

Garanties :
- aucun fichier du disque scanné n'est ouvert : seulement la liste des dossiers et les
  informations de taille et de date (os.scandir + stat) ;
- rien n'est écrit sur le disque scanné (sortie refusée si elle est dedans), inventaire et
  fichiers temporaires compris ;
- liens, jonctions et dossiers « points d'analyse » ne sont pas suivis ;
- les rapports ne sont jamais écrasés.

Bibliothèque standard uniquement, Python 3.10 ou plus récent.
"""
from __future__ import annotations

import argparse
import array
import csv
import datetime as _dt
import gzip
import hashlib
import heapq
import io
import json
import os
import re
import signal
import stat as _stat
import sys
import time
import unicodedata
import zlib
from dataclasses import dataclass, field

import journal_cmd

VERSION = "2.4"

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
LIGNES_ARBRE_MAX = 2000
SEUIL_UNITE = 1024 ** 3                   # 1 Go utile
SEUIL_COUPLE = 0.10                       # 10 %
COUPLES_MAX = 100
UNITES_MAX_PAR_FICHIER = 50               # au-delà, un fichier ne compte pas dans les couples
CHEMINS_PAR_CATEGORIE = 5
TAILLE_MIN_TS_VIDEO = 5 * 1024 * 1024     # un .ts de plus de 5 Mo est une vidéo MPEG-TS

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
        "vob", "flv", "webm", "divx", "asf", "lrv",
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
    "Code / développement": {
        "js", "mjs", "cjs", "jsx", "tsx", "map", "json", "java", "class", "jar", "war", "ear",
        "py", "pyc", "pyd", "c", "h", "cpp", "hpp", "cs", "go", "rb", "php", "css", "scss",
        "less", "vue", "svn-base", "pack", "idx", "xml", "xsd", "yml", "yaml", "properties",
        "sql", "sh", "gradle", "kt", "ts-map", "lock", "snap", "pom",
    },
    "Programmes / système": {
        "exe", "dll", "sys", "msi", "cab", "ini", "dat", "log", "tmp", "lnk", "db", "cat",
        "mui", "inf", "drv", "ocx", "cpl", "manifest", "pf", "etl", "evtx", "so", "bat",
        "cmd", "ps1", "reg", "bin", "dmp",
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
MARQUEURS_SYSTEME_FORTS = {
    "windows", "program files", "program files (x86)", "users", "documents and settings",
}
MARQUEURS_SYSTEME = MARQUEURS_SYSTEME_FORTS | {
    "programdata", "$recycle.bin", "recycler", "system volume information", "pagefile.sys",
    "hiberfil.sys", "boot.ini", "bootmgr",
}
# Fichiers qui signalent un projet de développement (pour target, build, dist… à côté).
FICHIERS_PROJET = {
    "pom.xml", "package.json", "build.gradle", "build.gradle.kts", "settings.gradle",
    "angular.json", "build.xml", ".project", ".classpath", "makefile", "cmakelists.txt",
    "setup.py", "pyproject.toml", "cargo.toml", "go.mod", "composer.json",
}
EXT_PROJET = {"csproj", "sln", "vbproj", "vcxproj", "fsproj"}
MARQUEUR_PROJET = "*projet*"
MARQUEURS = set(MARQUEURS_PROFIL) | MARQUEURS_SYSTEME | FICHIERS_PROJET | {"pyvenv.cfg"}

# --- Régénérable ou inutile -------------------------------------------------------------
SUR, A_CONFIRMER = "sûr", "à confirmer"
R_NODE = "Dépendances JS (node_modules)"
R_CACHE_WEB = "Caches de build web (.angular, .next…)"
R_SORTIES = "Sorties de compilation (target, build, dist…)"
R_PYTHON = "Python (__pycache__, venv…)"
R_OUTILS = "Caches d'outils de dev (.gradle, .m2, .sonarlint…)"
R_ANDROID = "SDK Android et émulateurs"
R_CACHE_APPLI = "Caches d'applications (AppData)"
R_VIGNETTES = "Vignettes (.thumbnails)"
R_CORBEILLE = "Corbeilles et dossiers système de disque"
R_SYSTEME = "Windows et programmes d'une copie système"
R_FICHIERS = "Fichiers système (pagefile, hiberfil, vidages .dmp)"
R_SVN = "Métadonnées SVN (.svn)"
R_IDE = "Réglages d'IDE (.idea, .vscode, .metadata…)"
R_APPDATA = "Reste des AppData"
R_PROGRAMDATA = "ProgramData d'une copie système"
R_JEUX = "Jeux installés"
R_JEUX_DONNEES = "Données de joueur sous un jeu installé"

NOMS_REGEN_SURS = {
    "node_modules": R_NODE, "bower_components": R_NODE,
    ".angular": R_CACHE_WEB, ".next": R_CACHE_WEB, ".nuxt": R_CACHE_WEB,
    ".parcel-cache": R_CACHE_WEB, ".svelte-kit": R_CACHE_WEB,
    "__pycache__": R_PYTHON, ".pytest_cache": R_PYTHON, ".mypy_cache": R_PYTHON,
    ".tox": R_PYTHON, ".ruff_cache": R_PYTHON,
    ".gradle": R_OUTILS, ".m2": R_OUTILS, ".sonarlint": R_OUTILS, ".npm": R_OUTILS,
    ".yarn": R_OUTILS, ".pnpm-store": R_OUTILS, ".nuget": R_OUTILS, "npm-cache": R_OUTILS,
    ".thumbnails": R_VIGNETTES,
    "$recycle.bin": R_CORBEILLE, "recycler": R_CORBEILLE,
    "system volume information": R_CORBEILLE, "found.000": R_CORBEILLE,
}
NOMS_SORTIES = {"target", "build", "dist", "out", "bin", "obj"}
NOMS_VENV = {"venv", ".venv", "env"}
NOMS_CACHE_APPLI = {
    "cache", "cache2", "code cache", "gpucache", "service worker", "cachestorage",
    "inetcache", "temporary internet files", "shadercache", "d3dscache", "crashpad",
    "crashdumps", "grshadercache", "dawncache",
}
NOMS_IDE = {".idea", ".vscode", ".vs", ".metadata", ".settings"}
NOMS_SYSTEME_SURS = {"windows", "program files", "program files (x86)"}
FICHIERS_REGEN = {"pagefile.sys", "hiberfil.sys", "swapfile.sys"}
EXT_FICHIERS_REGEN = {"dmp"}
# Jamais régénérables, quel que soit le contexte (l'étiquette héritée s'arrête là).
NOMS_JAMAIS_REGEN = {".git", "windows.old"}
# Jeux installés : nom exact du dossier (minuscules, NFC). Décisions du 18-19/11 et du 21/12 : ces
# jeux se réinstallent, ils sont régénérables « sûrs » (scan 2.4 ; « à confirmer » jusqu'au 2.3).
# Les jeux gardés (jeuGameJam2017, Jeux GameCube, Lichdom…) ne sont pas listés. Paradox Interactive :
# retiré le 21/12 (contenu d'un client de jeux).
NOMS_JEUX = {"steamlibrary", "steamapps", "battle.net", "riot games", "league of legends",
             "galaxyclient", "total_war_arena", "osu!", "ubisoft game launcher", "edlaunch",
             "paradox interactive"}
# Jeux gardés (décisions du 18-19/11 et du 21/12) : jamais étiquetés. Sous un jeu retiré (par exemple
# installés dans SteamLibrary\steamapps\common\), ils sortent de son « sûr », comme .git.
NOMS_JEUX_GARDES = {"jeugamejam2017", "jeux gamecube", "cdimages", "playstation", "pokémon gemme",
                    "pokemon prism", "beebem", "peterpan", "jurassic park operation genesis",
                    "garrytopper", "lichdom - battlemage", "lichdom", "dawn of war - soulstorm",
                    "infestation survivor stories"}
# Données de joueur sous un jeu retiré (sauvegardes, captures, replays) : elles ne se réinstallent
# pas. Ces dossiers sortent du « sûr » de leur jeu et restent copiés (« à confirmer »), comme une île.
NOMS_DONNEES_JOUEUR = {"userdata", "screenshots", "screenshot", "replays", "saves", "save",
                       "savegames", "save games", "saved games"}
# Noms trop banals seuls : il faut en plus un sous-dossier caractéristique.
NOMS_JEUX_SOUS_DOSSIER = {"steam": ("steamapps",), "frontier": ("edlaunch", "elite dangerous")}

# Conteneurs reconnus par leur nom (comparés en minuscules, NFC, sans accents) : rangements faits
# à la main sur le MyBook, et dossier de sauvegarde WD SmartWare.
NOMS_CONTENEURS = {"trie", "a trier"}
SUFFIXE_CONTENEUR = ".swstor"

RE_DATE_NOM = re.compile(r"(?<!\d)(19[89]\d|20[0-4]\d)[-_. ]?(0[1-9]|1[0-2])([-_. ]?([0-2]\d|3[01]))?(?!\d)")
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
                 "incomplet", "liste", "nb_liens", "regen", "regen_niveau",
                 "regen_fic_nb", "regen_fic_vol", "erreur_propre", "marqueurs_dossiers")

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
        self.regen: str | None = None          # catégorie de régénérable, ou None
        self.regen_niveau: str | None = None   # SUR ou A_CONFIRMER
        self.regen_fic_nb = 0                  # fichiers régénérables isolés (pagefile…)
        self.regen_fic_vol = 0
        self.erreur_propre = False             # erreur de lecture dans ce dossier même
        self.marqueurs_dossiers: set | None = None  # marqueurs de profil qui sont des dossiers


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
    # Une entrée par fichier (hors fichiers régénérables isolés et fichiers vides) :
    # empreinte (nom en minuscules, taille), taille, dossier. ≈ 20 octets par fichier.
    cles: array.array = field(default_factory=lambda: array.array("q"))
    tailles: array.array = field(default_factory=lambda: array.array("Q"))
    dos: array.array = field(default_factory=lambda: array.array("I"))
    unites: list = field(default_factory=list)          # [Unite]
    couples: list = field(default_factory=list)         # [(i, j, volume commun)]
    unite_de: list = field(default_factory=list)        # numéro d'unité de chaque dossier, -1 si aucune
    nb_brut: int = 0                                    # lignes écrites dans l'inventaire brut
    erreur_brut: str = ""                               # écriture de l'inventaire brut abandonnée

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


LIEN, DOSSIER, FICHIER, AUTRE = "lien", "dossier", "fichier", "autre"


def classer_entree(entree) -> tuple[str, os.stat_result]:
    """Nature d'une entrée de os.scandir, sans jamais suivre un lien : (genre, stat).
    Lève OSError si l'entrée ne peut pas être lue. Partagé par scan.py et plan.py."""
    st = entree.stat(follow_symlinks=False)
    est_lien = entree.is_symlink()
    est_jonction = getattr(entree, "is_junction", lambda: False)()
    est_rep = _stat.S_ISDIR(st.st_mode)
    reparse = getattr(st, "st_file_attributes", 0) & FILE_ATTRIBUTE_REPARSE_POINT
    tag = getattr(st, "st_reparse_tag", 0)
    # Dossier point d'analyse : on ne le suit pas s'il redirige ailleurs, ou dans le doute.
    redirige = est_rep and reparse and (not tag or tag & IO_REPARSE_TAG_NAME_SURROGATE)
    if est_lien or est_jonction or redirige:
        return LIEN, st
    if est_rep:
        return DOSSIER, st
    if _stat.S_ISREG(st.st_mode):
        return FICHIER, st
    return AUTRE, st  # périphériques, tubes… (n'existent pas sur un disque Windows)


def sans_accents(nom: str) -> str:
    """Minuscules, sans accents ni signes combinants (« À trier » -> « a trier »)."""
    nfd = unicodedata.normalize("NFD", nom.lower())
    return "".join(c for c in nfd if not unicodedata.combining(c))


def cle_fichier(nom: str, taille: int) -> int:
    """Clé déterministe d'un fichier pour les comparaisons entre disques : nom en minuscules et en
    NFC, plus la taille, condensés sur 64 bits (BLAKE2b). Le contenu n'est jamais lu."""
    nom = unicodedata.normalize("NFC", sur(nom).lower())
    h = hashlib.blake2b(nom.encode("utf-8") + b"\0" + str(taille).encode(), digest_size=8)
    return int.from_bytes(h.digest(), "big")


def nom_marqueur(nom: str) -> str:
    """Forme de comparaison des marqueurs : minuscules, Unicode NFC (noms venus d'un Mac)."""
    nom = nom.lower()
    return nom if nom.isascii() else unicodedata.normalize("NFC", nom)


def _noter_erreur(res: Resultat, chemin: str, exc: OSError, nom: str) -> None:
    genre = type_erreur(exc, nom)
    res.erreurs_par_type[genre] = res.erreurs_par_type.get(genre, 0) + 1
    if len(res.erreurs) < ERREURS_DETAILLEES_MAX:
        res.erreurs.append((chemin, genre, sur(str(getattr(exc, "strerror", None) or exc))))


def scanner(racine: str, afficher=None, horloge=time.monotonic, brut=None) -> Resultat:
    """Parcourt `racine` sans rien ouvrir ni écrire. `afficher(texte)` reçoit la progression.

    `brut` (facultatif) : un csv.writer qui reçoit une ligne par fichier (n° du dossier, nom,
    taille, date en ns, catégorie, fichier système isolé 0/1), pour l'inventaire. Il écrit sur le
    PC, jamais sur le disque scanné. Avec `brut`, Ctrl+C est différé au prochain fichier : une
    ligne n'est jamais coupée en deux dans le fichier compressé."""
    racine = normaliser_racine(racine)
    journal_cmd.proteger(racine)     # le journal de la commande n'est jamais écrit sur ce disque
    res = Resultat(racine=racine, debut=time.time())
    annee_max = _dt.date.today().year + 1
    dossiers = res.dossiers
    dossiers.append(Dossier(os.path.basename(racine.rstrip("\\/")) or racine, None, 0))
    a_faire = [0]
    nb_entrees = 0
    prochain_affichage = horloge() + INTERVALLE_PROGRESSION

    def chemin_systeme(idx: int) -> str:
        return chemin_long(res.chemin(idx))

    arret = [False]
    ancien_gestionnaire = None

    def demander_arret(*_):
        if arret[0]:          # 2e Ctrl+C : arrêt immédiat (l'inventaire pourra être refusé)
            raise KeyboardInterrupt
        arret[0] = True

    if brut is not None:
        try:
            ancien_gestionnaire = signal.signal(signal.SIGINT, demander_arret)
        except (ValueError, OSError):  # pas dans le fil principal : Ctrl+C reste immédiat
            ancien_gestionnaire = None

    try:
        while a_faire:
            idx = a_faire.pop()
            d = dossiers[idx]
            chemin = res.chemin(idx)
            sig: list[tuple[str, int]] = []
            try:
                it = os.scandir(chemin_systeme(idx))
            except OSError as exc:
                d.incomplet = d.erreur_propre = True
                _noter_erreur(res, sur(chemin), exc, d.nom)
                continue
            with it:
                while True:
                    try:
                        entree = next(it)
                    except StopIteration:
                        break
                    except OSError as exc:
                        d.incomplet = d.erreur_propre = True
                        _noter_erreur(res, sur(chemin), exc, d.nom)
                        break
                    if arret[0]:
                        raise KeyboardInterrupt
                    nom = entree.name
                    nb_entrees += 1
                    if afficher and nb_entrees % 500 == 0 and horloge() >= prochain_affichage:
                        prochain_affichage = horloge() + INTERVALLE_PROGRESSION
                        journal_cmd.progression(afficher, _ligne_progression(res, chemin))
                    nom_min = nom.lower()
                    nom_m = nom_min if nom_min.isascii() else unicodedata.normalize("NFC", nom_min)
                    if nom_m in MARQUEURS and nom_m != "ntuser.dat":
                        d.noms_entrees.add(nom_m)
                    elif extension(nom) in EXT_PROJET:
                        d.noms_entrees.add(MARQUEUR_PROJET)
                    try:
                        genre, st = classer_entree(entree)
                    except OSError as exc:
                        d.incomplet = d.erreur_propre = True
                        _noter_erreur(res, sur(os.path.join(chemin, nom)), exc, nom)
                        continue
                    if genre == LIEN:
                        res.nb_liens += 1
                        d.nb_liens += 1
                        if len(res.liens) < ERREURS_DETAILLEES_MAX:
                            res.liens.append(sur(os.path.join(chemin, nom)))
                        continue
                    if genre == DOSSIER:
                        if nom_m in MARQUEURS_PROFIL:
                            if d.marqueurs_dossiers is None:
                                d.marqueurs_dossiers = set()
                            d.marqueurs_dossiers.add(nom_m)
                        enfant = Dossier(nom, idx, d.profondeur + 1)
                        dossiers.append(enfant)
                        d.enfants.append(len(dossiers) - 1)
                        a_faire.append(len(dossiers) - 1)
                        continue
                    if genre != FICHIER:
                        continue
                    if nom_m == "ntuser.dat":  # seulement le vrai fichier (pas un lien ni un dossier)
                        d.noms_entrees.add(nom_m)
                    taille = st.st_size
                    ext = extension(nom)
                    if ext == "ts":  # TypeScript, ou vidéo MPEG-TS si gros
                        cat = "Vidéos" if taille > TAILLE_MIN_TS_VIDEO else "Code / développement"
                    else:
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
                    fic_regen = nom_min in FICHIERS_REGEN or ext in EXT_FICHIERS_REGEN
                    if brut is not None:
                        try:
                            brut.writerow((idx, sur(nom), taille, st.st_mtime_ns, cat, int(fic_regen)))
                            res.nb_brut += 1
                        except OSError as exc:  # PC plein… : le scan continue, sans inventaire
                            res.erreur_brut = sur(str(exc))
                            brut = None
                    if fic_regen:
                        d.regen_fic_nb += 1
                        d.regen_fic_vol += taille
                    elif taille > 0:
                        res.cles.append(hash((nom_min, taille)))
                        res.tailles.append(taille)
                        res.dos.append(idx)
                    sig.append((nom_min, taille))
            d.liste = True
            sig.sort()
            h = hashlib.blake2b(digest_size=16)
            for n, t in sig:
                h.update(sur(n).encode("utf-8") + b"\0" + str(t).encode() + b"\n")
            d.signature = h.digest()
    except KeyboardInterrupt:
        res.interrompu = True
    finally:
        if ancien_gestionnaire is not None:
            signal.signal(signal.SIGINT, ancien_gestionnaire)

    _consolider(res)
    etiqueter_regenerable(res)
    try:
        analyser_fichiers(res)
    except KeyboardInterrupt:  # Ctrl+C pendant l'analyse : le rapport est écrit sans elle
        res.interrompu = True
        res.unites, res.couples, res.unite_de = [], [], []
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


# Rôle des dossiers standard d'un profil (pour la détection stricte et le rangement).
ROLES_STANDARD = {
    "desktop": "Bureau", "bureau": "Bureau",
    "documents": "Documents", "mes documents": "Documents", "my documents": "Documents",
    "downloads": "Téléchargements", "téléchargements": "Téléchargements",
    "pictures": "Images", "images": "Images", "mes images": "Images", "my pictures": "Images",
    "music": "Musique", "musique": "Musique", "ma musique": "Musique", "my music": "Musique",
    "videos": "Vidéos", "vidéos": "Vidéos", "mes vidéos": "Vidéos", "my videos": "Vidéos",
}


def est_profil_strict(d: Dossier) -> bool:
    """Profil utilisateur pour le rangement : NTUSER.DAT ou un dossier AppData, ou au moins
    3 dossiers standard de rôles différents ; pas de fichier de projet ; pas lui-même un dossier
    standard ; jamais la racine."""
    if d.parent is None or nom_marqueur(d.nom) in ROLES_STANDARD:
        return False
    if d.noms_entrees & (FICHIERS_PROJET | {MARQUEUR_PROJET}):
        return False
    dossiers = d.marqueurs_dossiers or set()
    if "appdata" in dossiers:
        return True
    if "ntuser.dat" in d.noms_entrees:  # n'y est que si c'est un vrai fichier
        return True
    return len({ROLES_STANDARD[n] for n in dossiers if n in ROLES_STANDARD}) >= 3


def est_profil_fort(d: Dossier) -> bool:
    """Profil prouvé par NTUSER.DAT ou un dossier AppData (pas seulement par des dossiers
    standard). Seul un profil fort annule le statut de conteneur : des copies « Bureau »,
    « Documents », « Images » posées en vrac dans « Sauvegardes » ne doivent pas l'avaler."""
    return est_profil_strict(d) and ("ntuser.dat" in d.noms_entrees
                                     or "appdata" in (d.marqueurs_dossiers or ()))


def volumes_utiles(res: Resultat) -> list[int]:
    """Volume de chaque sous-arborescence hors régénérable (dossiers étiquetés et fichiers
    système isolés). Calculé à part : le parcours n'est pas modifié."""
    dossiers = res.dossiers
    vol = [0] * len(dossiers)
    for i in range(len(dossiers) - 1, -1, -1):
        d = dossiers[i]
        if d.regen is None:
            vol[i] += d.volume - d.regen_fic_vol
        if d.parent is not None:
            vol[d.parent] += vol[i]
    return vol


def est_copie_systeme(d: Dossier) -> bool:
    """Au moins 2 marqueurs de disque système, dont un fort (Windows, Program Files, Users…)."""
    systeme = d.noms_entrees & MARQUEURS_SYSTEME
    return len(systeme) >= 2 and bool(systeme & MARQUEURS_SYSTEME_FORTS)


def _regle_regen(res: Resultat, d: Dossier, sous_appdata: bool) -> tuple[str, str] | None:
    """Étiquette propre d'un dossier (sans tenir compte de ses ancêtres), ou None."""
    nom = d.nom.lower()
    if d.parent is None:
        return None
    parent = res.dossiers[d.parent]
    if nom in NOMS_REGEN_SURS:
        return NOMS_REGEN_SURS[nom], SUR
    if nom in NOMS_SORTIES and (parent.noms_entrees & (FICHIERS_PROJET | {MARQUEUR_PROJET})):
        return R_SORTIES, SUR
    if nom in NOMS_VENV and "pyvenv.cfg" in d.noms_entrees:
        return R_PYTHON, SUR
    if nom == "sdk" and parent.nom.lower() == "android" and parent.parent is not None \
            and res.dossiers[parent.parent].nom.lower() == "local":
        return R_ANDROID, SUR
    if nom == "avd" and parent.nom.lower() == ".android":
        return R_ANDROID, SUR
    if est_copie_systeme(parent):
        if nom in NOMS_SYSTEME_SURS:
            return R_SYSTEME, SUR
        if nom == "programdata":
            return R_PROGRAMDATA, A_CONFIRMER
    if sous_appdata and (nom in NOMS_CACHE_APPLI or (nom == "temp" and parent.nom.lower() == "local")):
        return R_CACHE_APPLI, SUR
    nom_n = nom_marqueur(d.nom)
    if nom_n in NOMS_JEUX:
        return R_JEUX, SUR
    if nom_n in NOMS_JEUX_SOUS_DOSSIER:
        attendus = NOMS_JEUX_SOUS_DOSSIER[nom_n]
        if any(nom_marqueur(res.dossiers[e].nom).startswith(attendus) for e in d.enfants):
            return R_JEUX, SUR
    if nom == ".svn":
        return R_SVN, A_CONFIRMER
    if nom in NOMS_IDE:
        return R_IDE, A_CONFIRMER
    if nom == "appdata":
        return R_APPDATA, A_CONFIRMER
    return None


def _sous_appdata(res: Resultat) -> list[bool]:
    """Pour chaque dossier : un de ses ancêtres s'appelle AppData."""
    appdata = [False] * len(res.dossiers)
    for i, d in enumerate(res.dossiers):
        if d.parent is not None:
            appdata[i] = appdata[d.parent] or res.dossiers[d.parent].nom.lower() == "appdata"
    return appdata


def _etiqueter_dossier(res: Resultat, i: int, appdata: list[bool]) -> None:
    """Étiquette du dossier i, son parent étant déjà étiqueté."""
    d = res.dossiers[i]
    parent = res.dossiers[d.parent]
    d.regen, d.regen_niveau = None, None
    if d.nom.lower() in NOMS_JAMAIS_REGEN:
        return
    if parent.regen_niveau == SUR:
        if parent.regen == R_JEUX and nom_marqueur(d.nom) in NOMS_JEUX_GARDES:
            return      # jeu gardé installé sous un jeu retiré : copié, comme une île
        if parent.regen == R_JEUX and nom_marqueur(d.nom) in NOMS_DONNEES_JOUEUR:
            d.regen, d.regen_niveau = R_JEUX_DONNEES, A_CONFIRMER
        else:
            d.regen, d.regen_niveau = parent.regen, SUR
        return
    propre = _regle_regen(res, d, appdata[i])
    if propre is not None:
        d.regen, d.regen_niveau = propre
    elif parent.regen_niveau == A_CONFIRMER:
        d.regen, d.regen_niveau = parent.regen, A_CONFIRMER


def etiqueter_regenerable(res: Resultat) -> None:
    """De la racine vers les feuilles (un parent a toujours un indice plus petit que ses enfants).
    Sous un dossier « sûr », tout est « sûr » ; sous un dossier « à confirmer », un enfant peut
    devenir « sûr ». .git et Windows.old ne sont jamais régénérables ; les données de joueur sous
    un jeu retiré sortent de son « sûr » (« à confirmer »)."""
    appdata = _sous_appdata(res)
    for i, d in enumerate(res.dossiers):
        if d.parent is not None:
            _etiqueter_dossier(res, i, appdata)


def recuperer_dossier(res: Resultat, idx: int) -> None:
    """Récupération nommée (plan.py 1.6, colonne « Récupérer ») : le dossier idx perd son étiquette
    et ses descendants sont réétiquetés comme s'il n'était pas sous du régénérable (un
    `node_modules` dedans reste « sûr »). Ne change que la mémoire du scan, jamais le disque."""
    dossiers = res.dossiers
    appdata = _sous_appdata(res)
    dedans = [False] * len(dossiers)
    dedans[idx] = True
    dossiers[idx].regen, dossiers[idx].regen_niveau = None, None
    for i in range(idx + 1, len(dossiers)):
        p = dossiers[i].parent
        if p is not None and dedans[p]:
            dedans[i] = True
            _etiqueter_dossier(res, i, appdata)


def est_utile(d: Dossier) -> bool:
    return d.regen is None


@dataclass
class Unite:
    idx: int
    volume: int = 0          # volume distinct (couples nom+taille distincts), hors régénérable
    fichiers: int = 0
    ailleurs: int = 0        # part de ce volume présente dans une autre unité


def _est_conteneur(res: Resultat, idx: int) -> bool:
    d = res.dossiers[idx]
    if d.parent is None:
        return True
    if est_profil_fort(d):  # un profil prouvé n'est jamais un conteneur : c'est une unité
        return False
    if RE_NOM_EVOCATEUR.search(d.nom):
        return True
    nom = sans_accents(d.nom)
    if nom in NOMS_CONTENEURS or nom.endswith(SUFFIXE_CONTENEUR):
        return True
    # Le dossier qui porte un « Trié » ou un « A trier » est la racine d'un rangement fait à la
    # main (par exemple WD SmartWare.swstor\<nom du PC>\Trié) : on descend jusqu'à eux.
    if any(sans_accents(res.dossiers[e].nom) in NOMS_CONTENEURS for e in d.enfants):
        return True
    dates = sum(1 for e in d.enfants if RE_DATE_NOM.search(res.dossiers[e].nom))
    return dates >= 2


def trouver_unites(res: Resultat) -> list[int]:
    """Enfants non conteneurs des conteneurs, à partir de la racine, hors régénérable."""
    unites, a_voir = [], [0]
    while a_voir:
        idx = a_voir.pop()
        for e in res.dossiers[idx].enfants:
            enfant = res.dossiers[e]
            if not est_utile(enfant):
                continue
            if _est_conteneur(res, e):
                a_voir.append(e)
            else:
                unites.append(e)
    return sorted(unites, key=lambda i: res.chemin(i).lower())


def analyser_fichiers(res: Resultat) -> None:
    """Redondance (même nom + même taille) et recouvrement entre unités, hors régénérable."""
    dossiers = res.dossiers
    utile = [est_utile(d) for d in dossiers]
    # Unité de chaque dossier (la plus proche au-dessus), -1 si aucune.
    unites = trouver_unites(res) if not res.interrompu else []
    unite_de = [-1] * len(dossiers)
    num = {u: k for k, u in enumerate(unites)}
    for i, d in enumerate(dossiers):  # parents avant enfants
        if i in num:
            unite_de[i] = num[i]
        elif d.parent is not None:
            unite_de[i] = unite_de[d.parent]
    res.unites = [Unite(u) for u in unites]
    res.unite_de = unite_de

    # 1er passage : nombre d'exemplaires utiles par clé.
    compte: dict[int, int] = {}
    cles, tailles, dos = res.cles, res.tailles, res.dos
    for k in range(len(cles)):
        if utile[dos[k]]:
            c = cles[k]
            compte[c] = compte.get(c, 0) + 1
    res.redondant_nb = res.redondant_volume = 0
    # 2e passage : redondance, et unités où apparaît chaque clé répétée.
    # presences[c] : numéro d'unité (int, -1 = hors unité) tant qu'il n'y en a qu'une, puis un set.
    presences: dict[int, object] = {}
    taille_de: dict[int, int] = {}
    unites_res = res.unites
    for k in range(len(cles)):
        if not utile[dos[k]]:
            continue
        c, t = cles[k], tailles[k]
        u = unite_de[dos[k]]
        if compte[c] == 1:  # clé unique : rien à dédoublonner
            if u >= 0:
                unites_res[u].volume += t
                unites_res[u].fichiers += 1
            continue
        p = presences.get(c)
        if p is None:
            taille_de[c] = t
            presences[c] = u
            nouvelle = u >= 0
        else:
            res.redondant_nb += 1
            res.redondant_volume += t
            if u < 0:
                nouvelle = False
            elif isinstance(p, set):
                nouvelle = u not in p
                p.add(u)
            elif p == u:
                nouvelle = False
            elif p < 0:
                presences[c] = u
                nouvelle = True
            else:
                presences[c] = {p, u}
                nouvelle = True
        if nouvelle:
            unites_res[u].volume += t
            unites_res[u].fichiers += 1
    del compte
    commun: dict[tuple, int] = {}
    for c, p in presences.items():
        if not isinstance(p, set):
            continue
        t = taille_de[c]
        for u in p:
            unites_res[u].ailleurs += t
        if len(p) > UNITES_MAX_PAR_FICHIER:
            continue  # fichier banal présent presque partout (desktop.ini…) : pas dans les couples
        liste = sorted(p)
        for a in range(len(liste)):
            for b in range(a + 1, len(liste)):
                cle = (liste[a], liste[b])
                commun[cle] = commun.get(cle, 0) + t
    res.couples = sorted(((a, b, v) for (a, b), v in commun.items()), key=lambda x: -x[2])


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
        if est_copie_systeme(d):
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
    utile = volumes_utiles(res)
    groupes: dict[bytes, list[int]] = {}
    for idx, d in enumerate(res.dossiers):
        if d.parent is None or d.incomplet or d.sous_fichiers == 0 or utile[idx] < SEUIL_DOUBLON \
                or not est_utile(d):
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
    resultat.sort(key=lambda m: (-min(utile[i] for i in m) * (len(m) - 1), res.chemin(m[0]).lower()))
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


@dataclass
class PosteRegen:
    categorie: str
    niveau: str
    volume: int = 0
    fichiers: int = 0
    dossiers: int = 0                     # dossiers « de tête » (parent d'une autre étiquette)
    chemins: list = field(default_factory=list)   # [(volume de l'étiquette, idx)]


def bilan_regenerable(res: Resultat) -> list[PosteRegen]:
    """Volumes par catégorie, sans double comptage : chaque fichier compte pour son dossier."""
    dossiers = res.dossiers
    postes: dict[str, PosteRegen] = {}
    vol_etiquette = [0] * len(dossiers)   # volume des descendants contigus de même étiquette
    nb_etiquette = [0] * len(dossiers)
    for i in range(len(dossiers) - 1, -1, -1):
        d = dossiers[i]
        if d.regen is None:
            if d.regen_fic_vol or d.regen_fic_nb:
                p = postes.setdefault(R_FICHIERS, PosteRegen(R_FICHIERS, SUR))
                p.volume += d.regen_fic_vol
                p.fichiers += d.regen_fic_nb
            continue
        vol_etiquette[i] += d.volume
        nb_etiquette[i] += d.nb_fichiers
        p = postes.setdefault(d.regen, PosteRegen(d.regen, d.regen_niveau))
        p.volume += d.volume
        p.fichiers += d.nb_fichiers
        parent = dossiers[d.parent]
        if parent.regen == d.regen and parent.regen_niveau == d.regen_niveau:
            vol_etiquette[d.parent] += vol_etiquette[i]
            nb_etiquette[d.parent] += nb_etiquette[i]
        else:
            p.dossiers += 1
            p.chemins.append((vol_etiquette[i], i))
    for p in postes.values():
        p.chemins.sort(key=lambda x: (-x[0], x[1]))
        p.chemins = p.chemins[:CHEMINS_PAR_CATEGORIE]
    return sorted(postes.values(), key=lambda p: (p.niveau != SUR, -p.volume))


def rendre_rapport(res: Resultat, profondeur: int) -> str:
    o = io.StringIO()
    w = o.write
    d0 = res.dossiers[0]
    w(f"# Analyse de structure — {sur(res.racine)}\n\n")
    if res.interrompu:
        w("> **SCAN INTERROMPU** : ce rapport est partiel. Les chiffres ne couvrent que la partie "
          "parcourue ; le recouvrement entre sauvegardes et la recherche d'arborescences identiques "
          "n'ont pas été faits.\n\n")
    w(f"*scan.py v{VERSION} — {_dt.datetime.fromtimestamp(res.debut):%d/%m/%Y %H:%M}, "
      f"durée {int(res.fin - res.debut)} s. Lecture seule : aucun fichier ouvert, aucun fichier créé ni modifié sur le disque.*\n\n")

    w("## 1. Résumé\n\n")
    w(f"- Fichiers : **{nombre(res.nb_fichiers)}** ({taille_lisible(res.volume)})\n")
    w(f"- Dossiers : {nombre(len(res.dossiers))}\n")
    w(f"- Période (date de modification) : {periode(d0) or '—'}\n")
    w(f"- Liens / jonctions non suivis : {nombre(res.nb_liens)}\n")
    w(f"- Erreurs d'accès : {nombre(sum(res.erreurs_par_type.values()))}\n")
    postes = bilan_regenerable(res)
    vol_sur = sum(p.volume for p in postes if p.niveau == SUR)
    vol_conf = sum(p.volume for p in postes if p.niveau == A_CONFIRMER)
    w(f"- Régénérable ou inutile (section 5) : **{taille_lisible(vol_sur)}** sûr, "
      f"{taille_lisible(vol_conf)} à confirmer\n")
    w(f"- Volume utile (hors régénérable) : **{taille_lisible(res.volume - vol_sur - vol_conf)}**\n")
    w(f"- Fichiers utiles « même nom + même taille » en plusieurs exemplaires : {nombre(res.redondant_nb)} "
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
    lignes = [0]
    _arbre(res, 0, "", profondeur, w, est_racine=True, lignes=lignes)
    w("```\n")
    if lignes[0] > LIGNES_ARBRE_MAX:
        w(f"\n*Arbre tronqué à {nombre(LIGNES_ARBRE_MAX)} lignes : réduire la profondeur, ou voir le CSV.*\n")

    w("\n## 5. Régénérable ou inutile\n\n")
    if not postes:
        w("Aucun.\n")
    else:
        w("*Sûr* : se reconstruit (dépendances, caches, compilations) ou n'a pas de valeur (copie de Windows, "
          "corbeille). *À confirmer* : probablement inutile, à vérifier avant de s'en séparer. "
          "Rien n'est supprimé par ce script.\n\n")
        w("| Catégorie | Niveau | Volume | Fichiers | Dossiers |\n|---|---|---:|---:|---:|\n")
        for p in postes:
            w(f"| {p.categorie} | {p.niveau} | {taille_lisible(p.volume)} | {nombre(p.fichiers)} | "
              f"{nombre(p.dossiers) if p.dossiers else '—'} |\n")
        w(f"| **Total sûr** | | **{taille_lisible(vol_sur)}** | | |\n")
        w(f"| **Total à confirmer** | | **{taille_lisible(vol_conf)}** | | |\n")
        w("\n**Principaux dossiers par catégorie**\n")
        for p in postes:
            if not p.chemins:
                continue
            w(f"\n*{p.categorie}* ({p.niveau})\n\n")
            for vol, i in p.chemins:
                w(f"- {_md(_rel(res, i))} — {taille_lisible(vol)}\n")

    w("\n## 6. Sauvegardes repérées\n\n")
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

    w("\n## 7. Recouvrement entre sauvegardes\n\n")
    if res.interrompu:
        w("Non calculé (scan interrompu).\n")
    else:
        _section_recouvrement(res, w)

    w("\n## 8. Arborescences probablement identiques\n\n")
    if res.interrompu:
        w("Non calculé (scan interrompu).\n")
    else:
        groupes = arborescences_identiques(res)
        w("Mêmes noms et mêmes tailles à tous les niveaux. **Contenu non vérifié.** "
          f"Seuls les dossiers complets de plus de {taille_lisible(SEUIL_DOUBLON)}, hors régénérable, "
          "sont considérés.\n\n")
        if not groupes:
            w("Aucune.\n")
        total = 0
        utile = volumes_utiles(res) if groupes else []
        for n, membres in enumerate(groupes[:GROUPES_DOUBLONS_MAX], 1):
            d = res.dossiers[membres[0]]
            vol = min(utile[i] for i in membres)  # prudent : le plus petit volume utile du groupe
            gain = vol * (len(membres) - 1)
            total += gain
            regen = f", dont {taille_lisible(d.sous_volume - vol)} régénérable non compté" \
                if d.sous_volume > vol else ""
            w(f"**Groupe {n}** — {len(membres)} exemplaires de {taille_lisible(vol)} utiles "
              f"({nombre(d.sous_fichiers)} fichiers, régénérable compris{regen}), "
              f"{taille_lisible(gain)} en trop :\n\n")
            for m in membres:
                w(f"- {_md(_rel(res, m))}\n")
            w("\n")
        if len(groupes) > GROUPES_DOUBLONS_MAX:
            w(f"… et {len(groupes) - GROUPES_DOUBLONS_MAX} autres groupes.\n\n")
        if groupes:
            w(f"Volume en trop dans les groupes affichés : **{taille_lisible(total)}**.\n")

    w(f"\n## 9. Les {GROS_FICHIERS_MAX} plus gros fichiers\n\n| Fichier | Taille |\n|---|---:|\n")
    for taille, chemin in sorted(res.gros_fichiers, reverse=True):
        w(f"| {_md(_rel_chemin(res, chemin))} | {taille_lisible(taille)} |\n")

    w("\n## 10. Erreurs et liens\n\n")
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


def _section_recouvrement(res: Resultat, w) -> None:
    w("Les *unités* sont les sauvegardes du disque : les sous-dossiers de la racine, d'un dossier au "
      "nom de sauvegarde ou d'un dossier qui contient des copies datées (sauf un profil prouvé par "
      "NTUSER.DAT ou AppData, qui reste une seule unité). Volumes hors régénérable, "
      "chaque fichier (nom + taille) compté une fois par unité. « Présent ailleurs » : même nom et "
      "même taille dans une autre unité. **Contenu non vérifié.**\n\n")
    montrees = [k for k, u in enumerate(res.unites) if u.volume >= SEUIL_UNITE]
    if not montrees:
        w(f"Aucune unité de plus de {taille_lisible(SEUIL_UNITE)}.\n")
        return
    meilleur: dict[int, tuple[int, int]] = {}
    for a, b, v in res.couples:
        for x, y in ((a, b), (b, a)):
            if v > meilleur.get(x, (-1, 0))[1]:
                meilleur[x] = (y, v)
    w("| Unité | Volume utile | Fichiers distincts | Présent ailleurs | Surtout dans |\n|---|---:|---:|---:|---|\n")
    for k in montrees:
        u = res.unites[k]
        part = f"{taille_lisible(u.ailleurs)} ({round(100 * u.ailleurs / u.volume)} %)"
        if k in meilleur and round(100 * meilleur[k][1] / u.volume) >= 1:  # au moins 1 % affiché
            y, v = meilleur[k]
            dans = f"{_md(_rel(res, res.unites[y].idx))} ({round(100 * v / u.volume)} %)"
        else:
            dans = "—"
        w(f"| {_md(_rel(res, u.idx))} | {taille_lisible(u.volume)} | {nombre(u.fichiers)} | {part} | {dans} |\n")
    petites = len(res.unites) - len(montrees)
    if petites:
        w(f"\n{nombre(petites)} unités de moins de {taille_lisible(SEUIL_UNITE)} non affichées.\n")
    couples = []
    for a, b, v in res.couples:
        va, vb = res.unites[a].volume, res.unites[b].volume
        if va and vb and (v / va >= SEUIL_COUPLE or v / vb >= SEUIL_COUPLE) \
                and max(va, vb) >= SEUIL_UNITE:
            couples.append((a, b, v))
    w("\n**Couples de sauvegardes qui se recouvrent** (au moins "
      f"{round(100 * SEUIL_COUPLE)} % de l'une dans l'autre)\n\n")
    if not couples:
        w("Aucun.\n")
        return
    w("| Unité A | Unité B | En commun | % de A | % de B |\n|---|---|---:|---:|---:|\n")
    for a, b, v in couples[:COUPLES_MAX]:
        ua, ub = res.unites[a], res.unites[b]
        w(f"| {_md(_rel(res, ua.idx))} | {_md(_rel(res, ub.idx))} | {taille_lisible(v)} | "
          f"{round(100 * v / ua.volume)} % | {round(100 * v / ub.volume)} % |\n")
    if len(couples) > COUPLES_MAX:
        w(f"\n… et {nombre(len(couples) - COUPLES_MAX)} autres couples.\n")


def _md(texte: str) -> str:
    return sur(texte).replace("|", "\\|").replace("\n", " ").replace("\r", " ")


def _rel(res: Resultat, idx: int) -> str:
    return _rel_chemin(res, res.chemin(idx))


def _rel_chemin(res: Resultat, chemin: str) -> str:
    if chemin == res.racine:
        return "(racine)"
    rel = os.path.relpath(chemin, res.racine) if chemin.startswith(res.racine) else chemin
    return sur(rel)


def _arbre(res: Resultat, idx: int, prefixe: str, profondeur: int, w, est_racine=False,
           lignes=None) -> None:
    if lignes is None:
        lignes = [0]
    lignes[0] += 1
    if lignes[0] > LIGNES_ARBRE_MAX:
        return
    d = res.dossiers[idx]
    nom = sur(res.racine if est_racine else d.nom) + {"oui": "  [incomplet]", "hérité": "  [incomplet : sous-dossier]",
                                                      "": ""}[incomplet(d)]
    if d.regen_niveau == SUR and (d.parent is None or res.dossiers[d.parent].regen_niveau != SUR):
        nom += "  [régénérable]"
    elif d.regen_niveau == A_CONFIRMER and (d.parent is None or res.dossiers[d.parent].regen != d.regen):
        nom += "  [à confirmer]"
    w(f"{nom}  —  {taille_lisible(d.sous_volume)}, {nombre(d.sous_fichiers)} fichiers"
      + (f", {periode(d)}" if periode(d) else "")
      + (f", {categorie_dominante(d)}" if categorie_dominante(d) else "") + "\n")
    if d.profondeur >= profondeur or not d.enfants:
        return
    enfants = sorted(d.enfants, key=lambda i: (-res.dossiers[i].sous_volume, res.dossiers[i].nom.lower()))
    montres, caches = enfants[:ENFANTS_MAX_ARBRE], enfants[ENFANTS_MAX_ARBRE:]
    for n, e in enumerate(montres):
        dernier = n == len(montres) - 1 and not caches
        if lignes[0] >= LIGNES_ARBRE_MAX:
            lignes[0] = LIGNES_ARBRE_MAX + 1  # signale la troncature
            return
        w(prefixe + ("└─ " if dernier else "├─ "))
        _arbre(res, e, prefixe + ("   " if dernier else "│  "), profondeur, w, lignes=lignes)
    if caches and lignes[0] < LIGNES_ARBRE_MAX:
        lignes[0] += 1
        vol = sum(res.dossiers[i].sous_volume for i in caches)
        w(prefixe + f"└─ … {nombre(len(caches))} autres dossiers, {taille_lisible(vol)}\n")


def lignes_csv(res: Resultat):
    yield ["Chemin", "Profondeur", "Fichiers (dossier seul)", "Octets (dossier seul)",
           "Fichiers (avec sous-dossiers)", "Octets (avec sous-dossiers)", "Sous-dossiers",
           "Première année", "Dernière année", "Catégorie dominante", "Incomplet", "Régénérable"]
    for idx, d in enumerate(res.dossiers):
        a = _dt.datetime.fromtimestamp(d.date_min).year if d.date_min is not None else ""
        b = _dt.datetime.fromtimestamp(d.date_max).year if d.date_max is not None else ""
        yield [neutraliser_cellule(_rel(res, idx)), d.profondeur, d.nb_fichiers, d.volume,
               d.sous_fichiers, d.sous_volume, d.sous_dossiers, a, b, categorie_dominante(d),
               incomplet(d),
               f"{d.regen_niveau} : {d.regen}" if d.regen else ""]


def incomplet(d: Dossier) -> str:
    """« oui » : le dossier lui-même n'a pas pu être lu entièrement ; « hérité » : il n'est
    incomplet qu'à cause d'un sous-dossier ; vide : complet."""
    if d.erreur_propre or not d.liste:
        return "oui"
    return "hérité" if d.incomplet else ""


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
# Inventaire de tous les fichiers (fichiers_*.csv.gz)
# --------------------------------------------------------------------------------------

ENTETE_INVENTAIRE = ["Dossier", "Nom", "Taille", "Modifié (ns)", "Catégorie", "Régénérable", "Unité"]
LIGNE_FIN_INVENTAIRE = "# FIN DE L'INVENTAIRE"
FORMAT_INVENTAIRE = 1
STATUT_COMPLET, STATUT_INTERROMPU = "COMPLET", "INTERROMPU"
PREFIXE_AVEC_ERREURS = "AVEC ERREURS"


class _FichierBrut:
    """Texte UTF-8 compressé écrit dans un fichier créé en exclusivité ; close() ferme tout,
    dans l'ordre, même en cas d'erreur (le fichier est ensuite supprimable sous Windows)."""

    def __init__(self, chemin: str):
        self.binaire = open(chemin, "xb")
        try:
            self.gz = gzip.GzipFile(fileobj=self.binaire, mode="wb", compresslevel=1)
            self.texte = io.TextIOWrapper(self.gz, encoding="utf-8", newline="")
        except BaseException:
            self.binaire.close()
            raise

    def write(self, s: str) -> int:
        return self.texte.write(s)

    def close(self) -> None:
        try:
            try:
                self.texte.close()
            finally:
                self.gz.close()
        finally:
            self.binaire.close()


def ouvrir_brut(sortie: str):
    """Fichier temporaire de l'inventaire brut, dans le dossier de sortie (sur le PC).
    Renvoie (chemin, fichier, csv.writer)."""
    os.makedirs(sortie, exist_ok=True)
    n = 0
    while True:
        chemin = os.path.join(sortie, f"fichiers_{os.getpid()}_{n}.brut.partiel")
        try:
            brut = _FichierBrut(chemin)
            break
        except FileExistsError:
            n += 1
        except BaseException:
            _supprimer(chemin)
            raise
    return chemin, brut, csv.writer(brut, delimiter=";")


def _supprimer(chemin: str | None) -> None:
    if chemin:
        try:
            os.remove(chemin)
        except OSError:
            pass


def dossiers_illisibles(res: Resultat) -> list[int]:
    """Dossiers qui n'ont pas pu être lus entièrement, hors refus attendus des dossiers système
    (System Volume Information, $RECYCLE.BIN…), toujours refusés sans que rien ne manque."""
    return [i for i, d in enumerate(res.dossiers)
            if (d.erreur_propre or not d.liste) and d.nom.lower() not in DOSSIERS_SYSTEME_REFUS_ATTENDU
            and not (res.interrompu and not d.liste)]


def statut_inventaire(res: Resultat) -> str:
    if res.interrompu:
        return STATUT_INTERROMPU
    n = len(dossiers_illisibles(res))
    return f"{PREFIXE_AVEC_ERREURS} ({n} dossiers illisibles)" if n else STATUT_COMPLET


def _rel_inventaire(res: Resultat, idx: int) -> str:
    """Chemin d'un dossier relatif à la racine, séparateur « \\ » quel que soit le système."""
    morceaux = []
    while idx is not None:
        d = res.dossiers[idx]
        if d.parent is None:
            break
        morceaux.append(sur(d.nom))
        idx = d.parent
    return "\\".join(reversed(morceaux))


def ecrire_inventaire(res: Resultat, sortie: str, chemin_brut: str) -> str:
    """Relit l'inventaire brut (écrit pendant le scan) et écrit fichiers_AAAAMMJJ_HHMMSS.csv.gz,
    avec les étiquettes et les unités, puis une ligne de contrôle. Jamais d'écrasement."""
    if est_dans(sortie, res.racine):
        raise ValueError("Le dossier de sortie est sur le disque scanné : refusé.")
    import plan  # import à la demande : plan.py importe scan.py
    identite = plan.identite_stable(plan.identite_volume(res.racine))
    horo = _dt.datetime.fromtimestamp(res.debut).strftime("%Y%m%d_%H%M%S")
    statut = statut_inventaire(res)
    illisibles = [] if res.interrompu else dossiers_illisibles(res)
    unite_de = res.unite_de if len(res.unite_de) == len(res.dossiers) else []
    noms_unites = {}

    def ecrire(temp):
        nb = vol = 0
        dernier, rel, regen, unite = None, "", "", ""
        with gzip.open(chemin_brut, "rt", encoding="utf-8", newline="") as entree, \
                gzip.open(temp, "wt", encoding="utf-8", newline="", compresslevel=6) as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(ENTETE_INVENTAIRE)
            for row in csv.reader(entree, delimiter=";"):
                if len(row) != 6:
                    raise ValueError(f"inventaire brut abîmé (ligne {nb + 1})")
                idx, nom, taille, mtime, cat, fic_regen = row
                idx = int(idx)
                if idx != dernier:
                    dernier = idx
                    d = res.dossiers[idx]
                    rel = _rel_inventaire(res, idx)
                    regen = f"{d.regen_niveau} : {d.regen}" if d.regen else ""
                    k = unite_de[idx] if unite_de else -1
                    if k >= 0:
                        if k not in noms_unites:
                            noms_unites[k] = _rel_inventaire(res, res.unites[k].idx)
                        unite = noms_unites[k]
                    else:
                        unite = ""
                regen_f = regen if (regen or fic_regen != "1") else f"{SUR} : {R_FICHIERS}"
                w.writerow((rel, nom, taille, mtime, cat, regen_f, unite))
                nb += 1
                vol += int(taille)
            if nb != res.nb_brut or (not res.interrompu and (nb != res.nb_fichiers or vol != res.volume)):
                raise ValueError(f"inventaire brut incohérent ({nb} lignes pour {res.nb_fichiers} fichiers)")
            info = {"format": FORMAT_INVENTAIRE, "scan": VERSION, "racine": sur(res.racine),
                    "debut": _dt.datetime.fromtimestamp(res.debut).isoformat(timespec="seconds"),
                    "identite": identite,
                    "illisibles": [_rel_inventaire(res, i) for i in illisibles[:ERREURS_DETAILLEES_MAX]],
                    "nb_illisibles": len(illisibles),
                    "refus_attendus": sum(1 for d in res.dossiers if d.erreur_propre
                                          and d.nom.lower() in DOSSIERS_SYSTEME_REFUS_ATTENDU)}
            w.writerow([LIGNE_FIN_INVENTAIRE, "FIN", nb, vol,
                        json.dumps(info, ensure_ascii=False, sort_keys=True), statut, ""])

    def ecrire_controle(temp):
        try:
            ecrire(temp)
        except (EOFError, csv.Error, UnicodeDecodeError, zlib.error, gzip.BadGzipFile) as exc:
            raise ValueError(f"inventaire brut illisible ({type(exc).__name__})") from None

    base = f"fichiers_{horo}" + ("_PARTIEL" if res.interrompu else "")
    return _ecrire_sans_ecraser(sortie, base, ".csv.gz", ecrire_controle)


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
        journal_cmd.proteger(racine)
    else:
        racine = normaliser_racine(args.racine)
        journal_cmd.proteger(racine)
        sortie = os.path.abspath(args.sortie) if args.sortie else _sortie_defaut()
        profondeur = args.profondeur
        if profondeur < 1:
            print("Erreur : --profondeur doit être au moins 1.", file=sys.stderr)
            return 1
        erreur = verifier(racine, sortie)
        if erreur:
            print("Erreur : " + erreur, file=sys.stderr)
            return 1

    try:
        chemin_brut, fichier_brut, brut = ouvrir_brut(sortie)
    except OSError as exc:
        print(f"Erreur : impossible d'écrire dans {sur(sortie)} : {sur(str(exc))}", file=sys.stderr)
        return 1
    try:
        print(f"Analyse de {sur(racine)} en cours… (Ctrl+C pour arrêter : un rapport partiel sera écrit)")
        try:
            res = scanner(racine, afficher=lambda t: print(t, flush=True), brut=brut)
        finally:
            try:
                fichier_brut.close()
            except OSError as exc:
                erreur_fermeture = sur(str(exc))
            else:
                erreur_fermeture = ""
        try:
            md, cs = ecrire_rapports(res, sortie, profondeur)
        except (OSError, ValueError) as exc:
            print(f"Erreur : impossible d'écrire les rapports dans {sur(sortie)} : {sur(str(exc))}",
                  file=sys.stderr)
            return 1
        statut = "INTERROMPU — rapport partiel" if res.interrompu else "terminé"
        print(f"\nScan {statut} : {nombre(res.nb_fichiers)} fichiers, {taille_lisible(res.volume)}, "
              f"{nombre(len(res.dossiers))} dossiers, {nombre(sum(res.erreurs_par_type.values()))} erreurs.")
        print(f"Rapport : {sur(md)}\nTableau des dossiers : {sur(cs)}")
        if res.erreur_brut or erreur_fermeture:
            print(f"Erreur : inventaire non écrit (écriture du fichier temporaire impossible : "
                  f"{res.erreur_brut or erreur_fermeture}). Le rapport et le tableau des dossiers sont "
                  "bons ; libérer de la place et relancer le scan pour avoir l'inventaire.", file=sys.stderr)
            return 1
        print("Écriture de l'inventaire de tous les fichiers…", flush=True)
        try:
            inv = ecrire_inventaire(res, sortie, chemin_brut)
        except (OSError, ValueError) as exc:
            print(f"Erreur : inventaire non écrit ({sur(str(exc))}). Le rapport et le tableau des "
                  "dossiers sont bons ; relancer le scan pour avoir l'inventaire.", file=sys.stderr)
            return 1
        print(f"Inventaire ({statut_inventaire(res)}) : {sur(inv)}")
        return 130 if res.interrompu else 0
    finally:
        _supprimer(chemin_brut)


if __name__ == "__main__":
    sys.exit(journal_cmd.executer("scan", main))
