#!/usr/bin/env python3
"""TriSauvegardes — plan.py : plan de rangement, en lecture seule.

Décide, fichier par fichier, où chaque fichier du disque de sauvegardes irait dans une seule
sauvegarde rangée comme un profil Windows (Bureau, Documents, Images, Vidéos…), et l'écrit dans
un plan (CSV machine + rapport Markdown). NE COPIE, NE DÉPLACE ET NE SUPPRIME RIEN.

Utilisation :
    python plan.py                      # assistant pas à pas
    python plan.py E:\\ [--sortie DOSSIER] [--avec-regenerable] [--exceptions FICHIER]

Deux passages : le premier est le scan de scan.py (étiquettes, unités) ; le second relit tous
les dossiers, vérifie qu'ils n'ont pas changé et écrit le plan au fil de l'eau.
Au moindre doute, le plan est marqué INCOMPLET (nom de fichier et bandeau).
"""
from __future__ import annotations

import argparse
import csv
import datetime as _dt
import hashlib
import io
import json
import os
import re
import sys
import time
import unicodedata
from dataclasses import dataclass, field

import journal_cmd
import scan
from scan import (A_CONFIRMER, CATEGORIE_PAR_EXT, DOSSIER, FICHIER, FICHIERS_PROJET,
                  FICHIERS_REGEN, EXT_FICHIERS_REGEN, INDICE_CATEGORIE, MARQUEUR_PROJET,
                  ORDRE_CATEGORIES, ROLES_STANDARD, SUR, TAILLE_MIN_TS_VIDEO, chemin_long,
                  classer_entree, est_dans, est_profil_strict, extension, nom_marqueur, nombre,
                  sur, taille_lisible)

VERSION = "1.6"

# --------------------------------------------------------------------------------------
# Paramètres
# --------------------------------------------------------------------------------------

ORIGINE_RACINE = "Hors sauvegarde"
T_BUREAU, T_DOCUMENTS, T_IMAGES, T_VIDEOS = "Bureau", "Documents", "Images", "Vidéos"
T_MUSIQUE, T_TELECH, T_PROJETS, T_LOGICIELS = "Musique", "Téléchargements", "Projets", "Logiciels"
T_IMAGES_DISQUE, T_DIVERS, T_A_CONFIRMER, T_REGEN = ("Images disque", "Divers", "À confirmer",
                                                      "Régénérable")
TYPE_PAR_CATEGORIE = {
    "Photos": T_IMAGES, "Vidéos": T_VIDEOS, "Audio": T_MUSIQUE, "Code / développement": T_PROJETS,
    "Programmes / système": T_LOGICIELS, "Images disque / sauvegardes": T_IMAGES_DISQUE,
    "Documents": T_DOCUMENTS, "Archives": T_DOCUMENTS, "Autres": T_DOCUMENTS,
}
# Conteneurs au nom purement générique, retirés des noms d'origine (ils n'apportent rien).
CONTENEURS_GENERIQUES = {"sauvegardes", "sauvegarde", "backup", "backups", "save", "saves",
                         "svg", "archives", "archive", "old", "anciens", "copies", "bak"}
DOSSIERS_DIVERS_PROFIL = {"favorites", "favoris", "contacts", "links", "liens", "searches",
                          "recherches", "saved games", "jeux enregistrés"}

D_COPIER, D_REGEN, D_NON_PLANIFIE, D_ACCEPTE = ("copier", "régénérable", "non planifié",
                                                "non planifié (accepté)")
X_A_CONFIRMER, X_RENOMME, X_AGREGE, X_SYSTEME, X_ILLISIBLE = ("à confirmer", "renommé",
                                                              "dossier agrégé", "fichier système",
                                                              "dossier illisible")

LONGUEUR_ALERTE = 200
LISTE_MAX = 200
SEUIL_SECONDAIRE = 1024 ** 3  # catégories secondaires d'une branche affichées au-delà de 1 Go
NOM_MAX = 255
EXT_MAX = 50
CARACTERES_INTERDITS = set('<>:"/\\|?*')
NOMS_RESERVES = ({"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"} | {f"COM{c}" for c in "123456789¹²³"}
                 | {f"LPT{c}" for c in "123456789¹²³"})
SEP_CIBLE = "\\"  # la cible est un chemin Windows, quel que soit le système qui fait le plan

LIGNE_FIN = "# FIN DU PLAN"   # dernière ligne du CSV : statut et totaux (contrôle pour la copie)
ENTETE_CSV = ["Source", "Source exacte (hex)", "Taille", "Modifié (ns)", "Catégorie", "Origine",
              "Décision", "Détail", "Cible", "Fichiers", "Règle"]

# Règles de rangement (cycle 4a)
PREMIERS_NIVEAUX = ("Travail", "Études", "Perso", "Famille")
NON_CLASSE = "Non classé"
X_CONFLIT_REGLES = "conflit entre règles"
SQUELETTE_PROFONDEUR = 5
SQUELETTE_SEUIL = 50 * 1024 * 1024
# Récupération nommée (cycle 5b) : colonne facultative du fichier de règles, permise seulement pour
# un dossier sous une corbeille (Eyeshield 21 et Nisekoi dans la corbeille du MyBook).
COL_RECUPERER = "Récupérer"
VALEURS_RECUPERER = {"oui": True, "": False}
NOMS_CORBEILLES = {"$recycle.bin", "recycler"}
SEUIL_RACINE_FAUSSE = 0.5   # part des sources absentes au-delà de laquelle la racine est suspecte



# --------------------------------------------------------------------------------------
# Identité du volume (plan.py 1.4) : lie le plan au disque, pour que la copie refuse un autre
# disque aux arborescences semblables. Lecture seule : aucune écriture, aucun fichier ouvert.
# --------------------------------------------------------------------------------------

FILE_READ_ONLY_VOLUME = 0x00080000


def identite_volume(chemin: str) -> dict:
    """Numéro de série, système de fichiers, nom et point de montage du volume de `chemin`.

    Renvoie un dict ; en cas d'échec, {"erreur": "..."} (la copie refusera alors le plan).
    Clés : serie, fs, nom, point, dans_volume (chemin relatif au point de montage, "." à la
    racine du volume), lecture_seule (bool), sep, racine.
    """
    chemin = os.path.abspath(chemin)
    try:
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes
            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            tampon = ctypes.create_unicode_buffer(1024)
            if not k32.GetVolumePathNameW(ctypes.c_wchar_p(chemin), tampon, 1024):
                raise OSError(ctypes.get_last_error(), "GetVolumePathNameW")
            point = tampon.value
            nom = ctypes.create_unicode_buffer(261)
            fs = ctypes.create_unicode_buffer(261)
            serie, longueur, drapeaux = wintypes.DWORD(), wintypes.DWORD(), wintypes.DWORD()
            if not k32.GetVolumeInformationW(ctypes.c_wchar_p(point), nom, 261, ctypes.byref(serie),
                                             ctypes.byref(longueur), ctypes.byref(drapeaux), fs, 261):
                raise OSError(ctypes.get_last_error(), "GetVolumeInformationW")
            infos = {"serie": f"{serie.value:08X}", "fs": fs.value, "nom": nom.value, "point": point,
                     "lecture_seule": bool(drapeaux.value & FILE_READ_ONLY_VOLUME)}
        else:
            dev = os.stat(chemin).st_dev
            point = chemin
            while True:
                parent = os.path.dirname(point)
                if parent == point or os.stat(parent).st_dev != dev:
                    break
                point = parent
            fs = ""
            try:
                with open("/proc/mounts", encoding="utf-8", errors="replace") as f:
                    for ligne in f:
                        champs = ligne.split()
                        if len(champs) >= 3 and champs[1] == point:
                            fs = champs[2]
            except OSError:
                pass
            infos = {"serie": f"{dev:X}", "fs": fs, "nom": "", "point": point,
                     "lecture_seule": bool(os.statvfs(chemin).f_flag & os.ST_RDONLY)}
        dans = os.path.relpath(chemin, infos["point"])
        infos.update({"dans_volume": dans, "sep": os.sep, "racine": chemin})
        return infos
    except (OSError, ValueError, AttributeError) as e:
        return {"erreur": f"{type(e).__name__}: {e}", "sep": os.sep, "racine": chemin}


# --------------------------------------------------------------------------------------
# Noms
# --------------------------------------------------------------------------------------


def empreinte(texte: str, n: int = 6) -> str:
    """Empreinte hexadécimale stable d'un texte (identique d'une exécution à l'autre)."""
    return hashlib.blake2b(texte.encode("utf-8", "surrogatepass"), digest_size=16).hexdigest()[:n]


def cle(chemin: str) -> int:
    """Clé de comparaison sans casse (comme Windows) et indépendante de la forme Unicode."""
    forme = unicodedata.normalize("NFC", chemin.encode("utf-8", "surrogatepass")
                                  .decode("utf-8", "replace")).casefold()
    return int.from_bytes(hashlib.blake2b(forme.encode("utf-8"), digest_size=8).digest(), "big")


def encodable(texte: str) -> bool:
    try:
        texte.encode("utf-8")
        return True
    except UnicodeEncodeError:
        return False


def longueur16(texte: str) -> int:
    """Longueur en unités UTF-16, celle que limite NTFS (255 par nom)."""
    return sum(2 if ord(ch) > 0xFFFF else 1 for ch in texte)


def _tronquer16(texte: str, unites: int) -> str:
    """Les premiers caractères de `texte` tenant dans `unites` unités UTF-16 (jamais une demi-paire)."""
    total, fin = 0, 0
    for ch in texte:
        n = 2 if ord(ch) > 0xFFFF else 1
        if total + n > unites:
            break
        total += n
        fin += 1
    return texte[:fin]


def _couper(nom: str, suffixe: str) -> str:
    """Insère `suffixe` avant l'extension en garantissant NOM_MAX unités UTF-16 au plus."""
    base, point, ext = nom.rpartition(".")
    if not point or not base:
        base, ext = nom, ""
    else:
        ext = "." + _tronquer16(ext, EXT_MAX)
    place = NOM_MAX - longueur16(suffixe) - longueur16(ext)
    return (_tronquer16(base, max(place, 1)) or "_") + suffixe + ext


def assainir(nom: str) -> tuple[str, bool]:
    """Nom valide sous Windows, déterministe. Renvoie (nom, changé)."""
    morceaux = []
    for ch in nom:
        o = ord(ch)
        if ch in CARACTERES_INTERDITS or o < 32 or 0xD800 <= o <= 0xDFFF:
            morceaux.append("_")
        else:
            morceaux.append(ch)
    propre = "".join(morceaux)
    if propre != propre.rstrip(" ."):
        propre = propre.rstrip(" .") + "_"
    if propre.split(".")[0].upper().rstrip(" ") in NOMS_RESERVES:
        propre = "_" + propre
    if propre == nom and longueur16(nom) <= NOM_MAX:
        return nom, False
    return _couper(propre, "~" + empreinte(nom)), True


def renommer_collision(nom: str, source: str, essai: int) -> str:
    """Nom de remplacement déterministe pour une collision : ~6, ~8, ~12 hexa, puis compteur."""
    longueurs = (6, 8, 12)
    if essai < len(longueurs):
        suffixe = "~" + empreinte(source, longueurs[essai])
    else:
        suffixe = f"~{empreinte(source, 12)}-{essai - len(longueurs) + 2}"
    return _couper(nom, suffixe)


def type_de_fichier(nom: str, taille: int) -> str:
    ext = extension(nom)
    if ext == "ts":
        cat = "Vidéos" if taille > TAILLE_MIN_TS_VIDEO else "Code / développement"
    else:
        cat = CATEGORIE_PAR_EXT.get(ext, scan.AUTRES)
    return cat


# --------------------------------------------------------------------------------------
# Préparation (à partir du passage 1)
# --------------------------------------------------------------------------------------


@dataclass
class Preparation:
    res: scan.Resultat
    ancre: list            # ancre de chaque dossier (indice), 0 = racine
    est_ancre_profil: list  # l'ancre est un profil (dossiers standard reconnus)
    passage: list          # dossier ancêtre d'une ancre (on descend dedans)
    type_dossier: list     # type cible décidé pour le dossier, ou None (non décidé)
    origine: dict          # ancre -> nom d'origine (assaini)
    secondaires: dict = field(default_factory=dict)  # tête de branche -> {catégorie: volume}
    regles: list = field(default_factory=list)       # [Regle]
    regle_de: list = field(default_factory=list)     # indice de la règle de chaque dossier, ou -1
    unites: set = field(default_factory=set)
    identite: dict = field(default_factory=dict)  # identité du volume (1.4)


def _categorie_dominante_utile(res: scan.Resultat, tete: int) -> tuple[str | None, dict]:
    """Catégorie dominante du volume utile d'une branche (hors régénérable et fichiers système)."""
    dossiers = res.dossiers
    totaux = [0] * len(ORDRE_CATEGORIES)
    pile = [tete]
    i_prog = INDICE_CATEGORIE["Programmes / système"]
    while pile:
        j = pile.pop()
        d = dossiers[j]
        pile.extend(d.enfants)
        if d.regen is not None:
            continue
        propre = list(d.volume_cat)  # cumulé : on retire les enfants
        for e in d.enfants:
            for k, v in enumerate(dossiers[e].volume_cat):
                propre[k] -= v
        propre[i_prog] -= d.regen_fic_vol  # pagefile, hiberfil, .dmp : « Programmes / système »
        for k in range(len(totaux)):
            totaux[k] += max(propre[k], 0)
    vols = {ORDRE_CATEGORIES[k]: v for k, v in enumerate(totaux) if v > 0}
    if not vols:
        return None, {}
    dominante = max(vols, key=lambda c: (vols[c], -ORDRE_CATEGORIES.index(c)))
    return dominante, vols


def _type_branche(res: scan.Resultat, i: int, secondaires: dict) -> str:
    """Type d'une branche : à confirmer, projet, ou catégorie dominante du volume utile."""
    d = res.dossiers[i]
    if d.regen_niveau == A_CONFIRMER:
        return T_A_CONFIRMER
    if d.noms_entrees & (FICHIERS_PROJET | {MARQUEUR_PROJET}):
        return T_PROJETS
    dominante, vols = _categorie_dominante_utile(res, i)
    if any(c != dominante and v >= SEUIL_SECONDAIRE for c, v in vols.items()):
        secondaires[i] = (dominante, vols)
    return TYPE_PAR_CATEGORIE.get(dominante, T_DOCUMENTS) if dominante else T_DOCUMENTS


def _rel_parts(res: scan.Resultat, idx: int, jusqua: int) -> list[str]:
    """Noms des dossiers de `jusqua` (exclu) à `idx` (inclus)."""
    morceaux = []
    while idx != jusqua and idx is not None:
        morceaux.append(res.dossiers[idx].nom)
        idx = res.dossiers[idx].parent
    return list(reversed(morceaux))


def preparer(res: scan.Resultat) -> Preparation:
    dossiers = res.dossiers
    n = len(dossiers)
    unites = {u.idx for u in res.unites}
    ancre = [0] * n
    est_ancre_profil = [False] * n
    unite_de = [-1] * n
    sous_projet = [False] * n  # un ancêtre (dans l'unité) contient un fichier de projet
    sous_sur = [False] * n     # un ancêtre est régénérable « sûr » (corbeille…)
    marqueurs_projet = FICHIERS_PROJET | {MARQUEUR_PROJET}
    for i, d in enumerate(dossiers):  # parents avant enfants
        if d.parent is None:
            continue
        p = d.parent
        sous_sur[i] = sous_sur[p] or dossiers[p].regen_niveau == SUR
        sous_projet[i] = p != 0 and ((sous_projet[p] and p not in unites)
                                     or bool(dossiers[p].noms_entrees & marqueurs_projet))
        if i in unites:
            unite_de[i] = i
            ancre[i] = i
            est_ancre_profil[i] = est_profil_strict(d)
            continue
        unite_de[i] = unite_de[p]
        ancre[i] = ancre[p]
        if unite_de[i] >= 0 and d.regen is None and not est_ancre_profil[ancre[p]] \
                and not sous_projet[i] and not sous_sur[i] and est_profil_strict(d):
            # Profil sous l'unité, sans profil-ancre au-dessus : nouvelle ancre.
            ancre[i] = i
            est_ancre_profil[i] = True
    passage = [False] * n
    # Conteneurs (parcourus pour trouver les unités) : toujours des dossiers de passage.
    a_voir = [0]
    while a_voir:
        k = a_voir.pop()
        for e in dossiers[k].enfants:
            if scan.est_utile(dossiers[e]) and e not in unites and scan._est_conteneur(res, e):
                passage[e] = True
                a_voir.append(e)
    for i in range(n):
        if ancre[i] == i and i != 0:
            p = dossiers[i].parent
            while p is not None and not passage[p]:
                passage[p] = True
                p = dossiers[p].parent
    # Origines
    noms = {0: ORIGINE_RACINE}
    deja = {cle(ORIGINE_RACINE)}
    # Les moins profondes d'abord : en cas d'homonymie, le nom court va au profil le plus direct.
    ancres = sorted((i for i in range(1, n) if ancre[i] == i),
                    key=lambda i: (dossiers[i].profondeur, res.chemin(i).lower(), res.chemin(i)))

    def nom_unite(i: int) -> str:
        """Chemin de l'unité, sans les conteneurs au nom générique (« Sauvegardes\\ »…)."""
        parts, j = [], i
        while j:
            dj = dossiers[j]
            if j == i or not (nom_marqueur(dj.nom) in CONTENEURS_GENERIQUES
                              and scan._est_conteneur(res, j)):
                parts.append(dj.nom)
            j = dj.parent
        return " - ".join(reversed(parts))

    for i in ancres:
        u = unite_de[i]
        if u == i:
            candidats = [nom_unite(i), " - ".join(_rel_parts(res, i, 0))]
        else:
            candidats = [nom_unite(u) + " - " + dossiers[i].nom,
                         nom_unite(u) + " - " + " - ".join(_rel_parts(res, i, u))]
        choisi = None
        for c in candidats:
            if cle(c) not in deja:
                choisi = c
                break
        if choisi is None:
            k = 2
            while cle(f"{candidats[-1]} ({k})") in deja:
                k += 1
            choisi = f"{candidats[-1]} ({k})"
        deja.add(cle(choisi))
        noms[i] = choisi
    origine = {i: assainir(nom)[0] for i, nom in noms.items()}
    # Types des dossiers
    type_dossier: list = [None] * n
    secondaires = {}
    for i, d in enumerate(dossiers):
        if d.parent is None or ancre[i] == i:
            continue
        p = d.parent
        herite = type_dossier[p]
        if herite is not None and not (herite == T_REGEN and d.regen_niveau != SUR):
            type_dossier[i] = herite
            continue
        nom = nom_marqueur(d.nom)
        if herite == T_REGEN:
            # Île non régénérable (.git, Windows.old…) sous du régénérable : décidée comme une
            # branche, jamais rangée dans Régénérable\.
            type_dossier[i] = _type_branche(res, i, secondaires)
            continue
        if p == ancre[i] and est_ancre_profil[ancre[i]] and nom in ROLES_STANDARD:
            type_dossier[i] = ROLES_STANDARD[nom]
        elif p == ancre[i] and est_ancre_profil[ancre[i]] and nom in DOSSIERS_DIVERS_PROFIL:
            type_dossier[i] = T_DIVERS
        elif passage[i]:
            continue  # on descend
        elif d.regen_niveau == SUR:
            type_dossier[i] = T_REGEN
        else:
            type_dossier[i] = _type_branche(res, i, secondaires)
    return Preparation(res, ancre, est_ancre_profil, passage, type_dossier, origine, secondaires,
                       unites=unites)


# --------------------------------------------------------------------------------------
# Règles de rangement
# --------------------------------------------------------------------------------------


@dataclass
class Regle:
    idx: int            # dossier source (indice dans le scan)
    source: str         # chemin réel du dossier, relatif à la racine (séparateur du système)
    destination: str    # chemin cible relatif (séparateur \)
    parts: list         # composants de la destination
    ligne: int          # ligne du fichier de règles
    recuperer: bool = False   # récupération nommée sous une corbeille (plan.py 1.6)


class ErreurRegles(Exception):
    """Une ou plusieurs erreurs dans le fichier de règles : aucun plan ne doit être produit."""

    def __init__(self, erreurs: list[str]):
        super().__init__("\n".join(erreurs))
        self.erreurs = erreurs


def _norm(texte: str) -> str:
    """Forme de comparaison : NFC et sans casse (robuste aux noms non encodables)."""
    return unicodedata.normalize("NFC", texte.encode("utf-8", "surrogatepass")
                                 .decode("utf-8", "replace")).casefold()


def lire_fichier_regles(chemin: str) -> list[tuple]:
    """Lit le CSV des règles : [(numéro de ligne, source, destination, récupérer)] des lignes
    actives ; récupérer vaut True si la colonne facultative « Récupérer » vaut « oui »
    (plan.py 1.6), sinon False.
    Lève ErreurRegles pour un problème de format (encodage, séparateur, en-tête, CSV cassé),
    et pour toutes les destinations invalides, AVANT le long passage 1."""
    try:
        with open(chemin, "rb") as f:
            brut = f.read()
    except OSError as exc:
        raise ErreurRegles([f"fichier de règles illisible : {sur(str(exc))}"])
    try:
        texte = brut.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ErreurRegles(["le fichier de règles n'est pas en UTF-8 : dans Excel, « Enregistrer "
                            "sous » → « CSV UTF-8 (délimité par des points-virgules) »"])
    lecteur = csv.reader(io.StringIO(texte, newline=""), delimiter=";")
    lignes = []
    debut = 1   # ligne physique où commence l'enregistrement suivant
    try:
        for ligne in lecteur:
            lignes.append((debut, ligne))
            debut = lecteur.line_num + 1
    except csv.Error as exc:
        raise ErreurRegles([f"fichier de règles mal formé vers la ligne {lecteur.line_num} : "
                            f"{sur(str(exc))} (guillemet non fermé ?)"])
    if not lignes:
        raise ErreurRegles(["le fichier de règles est vide"])
    entete = [c.strip() for c in lignes[0][1]]
    if len(entete) == 1 and "," in entete[0]:
        raise ErreurRegles(["le séparateur doit être le point-virgule « ; » (pas la virgule)"])
    erreurs = []
    for nom in ("Source", "Destination"):
        n = entete.count(nom)
        if n != 1:
            erreurs.append(f"l'en-tête doit contenir exactement une colonne « {nom} » (trouvé : {n})")
    n_recup = entete.count(COL_RECUPERER)
    if n_recup > 1:
        erreurs.append(f"l'en-tête contient {n_recup} colonnes « {COL_RECUPERER} » (une au plus)")
    if erreurs:
        raise ErreurRegles(erreurs)
    i_s, i_d = entete.index("Source"), entete.index("Destination")
    i_r = entete.index(COL_RECUPERER) if n_recup else None
    actives = []
    for numero, ligne in lignes[1:]:
        if not any(c.strip() for c in ligne):
            continue
        source = ligne[i_s] if len(ligne) > i_s else ""
        destination = ligne[i_d] if len(ligne) > i_d else ""
        if not destination.strip():
            continue
        if source.startswith("#"):
            erreurs.append(f"ligne {numero} : ligne commentée (#) avec une destination : retirez le # "
                           "pour l'appliquer, ou videz la destination pour l'ignorer")
            continue
        erreur = erreur_destination(destination)
        if erreur:
            erreurs.append(f"ligne {numero} : {erreur}")
        if _composants(source) is None:
            erreurs.append(f"ligne {numero} : source mal formée « {sur(source)} » (vide, racine, "
                           "lecteur, « . », « .. » ou séparateur en trop)")
        valeur = (ligne[i_r] if i_r is not None and len(ligne) > i_r else "").strip().lower()
        if valeur not in VALEURS_RECUPERER:
            erreurs.append(f"ligne {numero} : colonne « {COL_RECUPERER} » : « {sur(valeur)} » "
                           "(attendu : « oui » ou vide)")
            continue
        actives.append((numero, source, destination, VALEURS_RECUPERER[valeur]))
    valides = [(n, composants_destination(d)) for n, _, d, _ in actives if not erreur_destination(d)]
    erreurs += _erreurs_destinations(valides)
    if erreurs:
        raise ErreurRegles(erreurs)
    if not actives:
        raise ErreurRegles(["aucune règle active (Source et Destination remplies) : "
                            "le fichier ressemble à un squelette non rempli"])
    return actives


def _composants(chemin: str) -> list[str] | None:
    """Composants d'un chemin relatif (barre oblique inverse ou /), ou None s'il est mal formé."""
    t = chemin.replace("/", "\\")
    if t in ("", ".", "\\"):
        return None
    parts = t.split("\\")
    if any(p in ("", ".", "..") for p in parts) or re.fullmatch(r"[A-Za-z]:", parts[0]):
        return None
    return parts


def composants_destination(destination: str) -> list[str] | None:
    """Composants normalisés (NFC) d'une destination, ou None si elle est mal formée."""
    parts = _composants(destination)
    return None if parts is None else [unicodedata.normalize("NFC", p) for p in parts]


def erreur_destination(destination: str) -> str | None:
    """Message d'erreur pour une destination invalide, sinon None (ne dépend pas du scan)."""
    parts = composants_destination(destination)
    if parts is None:
        return (f"destination mal formée « {sur(destination)} » (vide, absolue, lecteur, « . », "
                "« .. » ou séparateur en trop)")
    if parts[0] not in PREMIERS_NIVEAUX:
        return (f"la destination doit commencer par {', '.join(PREMIERS_NIVEAUX)} (orthographe "
                f"exacte) : « {sur(destination)} »")
    invalides = [c for c in parts if assainir(c) != (c, False)]
    if invalides:
        return f"nom invalide sous Windows dans la destination : « {sur(invalides[0])} »"
    return None


def _erreurs_destinations(valides: list[tuple[int, list[str]]]) -> list[str]:
    """Contrôles d'ensemble des destinations (indépendants du scan) : destination en double,
    composants ne différant que par la casse ou la forme Unicode."""
    erreurs = []
    par_dest: dict = {}
    for numero, parts in valides:
        par_dest.setdefault(cle(SEP_CIBLE.join(parts)), []).append((numero, parts))
    for liste in par_dest.values():
        if len(liste) > 1:
            erreurs.append(f"lignes {', '.join(str(n) for n, _ in liste)} : même destination « "
                           f"{sur(SEP_CIBLE.join(liste[0][1]))} » pour plusieurs règles")
    graphie: dict = {}
    signales: set = set()
    for numero, parts in valides:
        parent = ""
        for c in parts:
            k = (cle(parent) if parent else 0, _norm(c))
            if k in graphie and graphie[k][0] != c and (k, c) not in signales:
                signales.add((k, c))
                erreurs.append(f"lignes {graphie[k][1]} et {numero} : « {sur(graphie[k][0])} » et "
                               f"« {sur(c)} » ne diffèrent que par la casse ou la forme Unicode")
            graphie.setdefault(k, (c, numero))
            parent = c if not parent else parent + SEP_CIBLE + c
    return erreurs


def resoudre_regles(res: scan.Resultat, actives: list[tuple]) -> list[Regle]:
    """Relie chaque règle à un dossier réel du scan et vérifie l'ensemble.
    Toutes les erreurs sont rassemblées (source ET destination de chaque ligne) ;
    ErreurRegles si au moins une. Chaque élément : (numéro, source, destination) ou
    (numéro, source, destination, récupérer). Une règle « Récupérer » (4e élément True) doit viser un dossier
    sous une corbeille ; ses étiquettes de régénérable sont alors retirées en mémoire (le scan
    n'est pas réécrit, le disque n'est pas touché), avant les autres contrôles."""
    dossiers = res.dossiers
    erreurs, regles = [], []
    if not actives:
        raise ErreurRegles(["aucune règle active (Source et Destination remplies) : "
                            "le fichier ressemble à un squelette non rempli"])
    index: dict = {}   # dossier -> {nom normalisé: [enfants]}, construit à la demande

    def enfants_nommes(cur: int, nom: str) -> list[int]:
        if cur not in index:
            table: dict = {}
            for e in dossiers[cur].enfants:
                table.setdefault(_norm(dossiers[e].nom), []).append(e)
            index[cur] = table
        return index[cur].get(_norm(nom), [])

    resolues = []      # (numero, source, destination, recuperer, dossier)
    absentes = 0
    for item in actives:
        numero, source, destination = item[:3]
        recuperer = len(item) > 3 and bool(item[3])
        lieu = f"ligne {numero}"
        erreur_d = erreur_destination(destination)
        if erreur_d:
            erreurs.append(f"{lieu} : {erreur_d}")
        comps = _composants(source)
        if comps is None:
            erreurs.append(f"{lieu} : source mal formée « {sur(source)} » (vide, racine, lecteur, "
                           "« . », « .. » ou séparateur en trop)")
            continue
        cur, ok = 0, True
        for k, c in enumerate(comps):
            cand = enfants_nommes(cur, c)
            if not cand:
                existant = "\\".join(comps[:k]) or "(racine)"
                erreurs.append(f"{lieu} : source absente du scan « {sur(source)} » "
                               f"(plus long début existant : « {sur(existant)} »)")
                absentes += 1
                ok = False
                break
            if len(cand) > 1:
                erreurs.append(f"{lieu} : source ambiguë « {sur(source)} » (plusieurs dossiers ne "
                               "diffèrent que par la casse ou la forme Unicode)")
                ok = False
                break
            cur = cand[0]
        if not ok:
            continue
        resolues.append((numero, source, destination, recuperer, cur, erreur_d))
    # Récupérations : contrôlées, puis appliquées avant le contrôle « sous du régénérable ».
    a_recuperer = []
    for numero, source, destination, recuperer, cur, erreur_d in resolues:
        if not recuperer:
            continue
        d = dossiers[cur]
        p = d.parent   # une corbeille parmi les ancêtres, sans rien d'autre que du « sûr » entre
        while p is not None and dossiers[p].regen_niveau == SUR \
                and dossiers[p].nom.lower() not in NOMS_CORBEILLES:
            p = dossiers[p].parent
        sous_corbeille = p is not None and dossiers[p].regen_niveau == SUR   # arrêt sur le nom
        if d.regen_niveau != SUR or not sous_corbeille:
            erreurs.append(f"ligne {numero} : « {COL_RECUPERER} » n'est permis que pour un dossier "
                           f"situé sous une corbeille ($RECYCLE.BIN, RECYCLER), pas pour "
                           f"« {sur(source)} »")
            continue
        a_recuperer.append(cur)
    for numero, source, destination, recuperer, cur, erreur_d in resolues:
        if recuperer and cur in a_recuperer:
            for autre in a_recuperer:   # une récupération dans une autre : la plus haute suffit
                p = dossiers[cur].parent
                while p is not None and p != autre:
                    p = dossiers[p].parent
                if p is not None:
                    erreurs.append(f"ligne {numero} : récupération « {sur(source)} » déjà comprise "
                                   "dans une autre récupération (garder une seule ligne « oui »)")
                    break
    if not erreurs:
        for cur in sorted(a_recuperer):
            scan.recuperer_dossier(res, cur)
    lieu = ""
    for numero, source, destination, recuperer, cur, erreur_d in resolues:
        lieu = f"ligne {numero}"
        if recuperer and cur not in a_recuperer:
            continue
        p, sous_sur = cur, False
        while p is not None:
            if p in a_recuperer:
                break   # la récupération a levé le régénérable au-dessus
            if dossiers[p].regen_niveau == SUR:
                sous_sur = True
                break
            q = dossiers[p].parent
            if q is not None and dossiers[q].regen_niveau == SUR:
                break   # île (jeu gardé, .git…) sous du régénérable : planifiée comme une branche
            p = q
        if sous_sur:
            erreurs.append(f"{lieu} : source régénérable « {sur(source)} » (ou sous un dossier "
                           "régénérable) : une règle ne peut pas s'y appliquer")
            continue
        if erreur_d:
            continue
        dparts = composants_destination(destination)
        rel = os.path.join(*_rel_parts(res, cur, 0))
        regles.append(Regle(cur, rel, SEP_CIBLE.join(dparts), dparts, numero, recuperer))
    # Contrôles d'ensemble
    par_source: dict = {}
    for r in regles:
        par_source.setdefault(r.idx, []).append(r)
    for idx, rs in par_source.items():
        if len(rs) > 1:
            erreurs.append(f"lignes {', '.join(str(r.ligne) for r in rs)} : même source « "
                           f"{sur(rs[0].source)} » plusieurs fois")
    erreurs += _erreurs_destinations([(r.ligne, r.parts) for r in regles])
    if absentes and absentes > SEUIL_RACINE_FAUSSE * len(actives):
        erreurs.insert(0, f"{absentes} sources sur {len(actives)} sont absentes : la racine "
                          f"« {sur(res.racine)} » est probablement fausse (fichier de règles écrit "
                          "pour une autre racine, par exemple D:\\ au lieu de D:\\Sauvegardes\\, ou "
                          "pour un autre disque)")
    if erreurs:
        raise ErreurRegles(erreurs)
    return sorted(regles, key=lambda r: (_norm(r.source), r.source))


def empreinte_regles(regles: list[Regle]) -> str:
    """Empreinte canonique (indépendante de l'ordre des lignes et de la mise en forme)."""
    h = hashlib.blake2b(digest_size=8)
    for src, dst, rec in sorted((r.source.replace(os.sep, "\\"), r.destination, r.recuperer)
                                for r in regles):
        # Sans récupération, empreinte identique à celle de plan.py 1.5.
        fin = b"\0R\n" if rec else b"\n"
        h.update(src.encode("utf-8", "surrogatepass") + b"\0" + dst.encode("utf-8") + fin)
    return h.hexdigest()


def appliquer_regles(prep: Preparation, regles: list[Regle]) -> None:
    """Règle de chaque dossier : la sienne, sinon celle du plus proche ancêtre (héritage)."""
    dossiers = prep.res.dossiers
    propre = {r.idx: k for k, r in enumerate(regles)}
    regle_de = [-1] * len(dossiers)
    for i, d in enumerate(dossiers):  # parents avant enfants
        if i in propre:
            regle_de[i] = propre[i]
        elif d.parent is not None:
            regle_de[i] = regle_de[d.parent]
    prep.regles = regles
    prep.regle_de = regle_de


# --------------------------------------------------------------------------------------
# Passage 2
# --------------------------------------------------------------------------------------


@dataclass
class Bilan:
    statut_raisons: list = field(default_factory=list)   # raisons d'INCOMPLET
    reserves: list = field(default_factory=list)         # dossiers illisibles acceptés
    exceptions_inutiles: list = field(default_factory=list)
    interrompu: bool = False
    nb_par_decision: dict = field(default_factory=dict)
    vol_par_decision: dict = field(default_factory=dict)
    vol_par_type_origine: dict = field(default_factory=dict)   # (type, origine) -> [nb, vol]
    renommes: list = field(default_factory=list)
    nb_renommes: int = 0
    longs: list = field(default_factory=list)
    nb_longs: int = 0
    long_max: int = 0
    ecarts: list = field(default_factory=list)
    nb_ecarts: int = 0
    illisibles: list = field(default_factory=list)
    conflits: list = field(default_factory=list)
    total_fichiers: int = 0
    total_volume: int = 0
    duree: float = 0.0
    couverture: dict = field(default_factory=dict)      # règle -> [lignes, nb copiés, vol copiés, vol régénérable]
    non_classe: dict = field(default_factory=dict)      # (origine, branche) -> [nb, vol]
    regles_vides: list = field(default_factory=list)
    conflits_regles: list = field(default_factory=list)

    def incomplet(self) -> bool:
        return bool(self.statut_raisons)

    def raison(self, texte: str) -> None:
        if texte not in self.statut_raisons:
            self.statut_raisons.append(texte)


def _norm_rel(chemin: str) -> str:
    chemin = chemin.replace("\\", "/").strip("/")
    return unicodedata.normalize("NFC", chemin).casefold()


def lire_exceptions(chemin: str | None) -> list[str]:
    """Une ligne = un chemin relatif (fin de ligne retirée, rien d'autre : un espace final compte).
    Lignes vides ou commençant par # ignorées."""
    if not chemin:
        return []
    with open(chemin, encoding="utf-8-sig") as f:
        lignes = [l.rstrip("\r\n") for l in f]
    return [l for l in lignes if l.strip() and not l.lstrip().startswith("#")]


class Planificateur:
    def __init__(self, prep: Preparation, ecrire_ligne, avec_regen: bool = False,
                 exceptions: list[str] | None = None, afficher=None, horloge=time.monotonic):
        self.prep = prep
        self.res = prep.res
        self.ecrire = ecrire_ligne
        self.avec_regen = avec_regen
        self.afficher = afficher
        self.horloge = horloge
        self.bilan = Bilan()
        self.exceptions = {_norm_rel(e): e for e in (exceptions or [])}
        self.exceptions_utilisees: set = set()
        self.cles_fichiers: set = set()
        self.cles_dossiers: set = set()
        self.prochain = horloge() + scan.INTERVALLE_PROGRESSION
        self._cache: dict = {}
        self.regles = prep.regles
        self.actives = bool(prep.regles)
        # Clés de chaque destination et de ses ancêtres -> règles concernées (contrôle B2).
        self.cles_regles: dict = {}
        for k, r in enumerate(self.regles):
            chemin = ""
            for c in r.parts:
                chemin = c if not chemin else chemin + SEP_CIBLE + c
                self.cles_regles.setdefault(cle(chemin), set()).add(k)

    # -- utilitaires ------------------------------------------------------------------
    def rel(self, idx: int) -> str:
        return os.path.join(*_rel_parts(self.res, idx, 0)) if idx else ""

    def _compter(self, decision: str, nb: int, vol: int, typ: str | None, origine: str | None):
        b = self.bilan
        b.nb_par_decision[decision] = b.nb_par_decision.get(decision, 0) + nb
        b.vol_par_decision[decision] = b.vol_par_decision.get(decision, 0) + vol
        b.total_fichiers += nb
        b.total_volume += vol
        if typ is not None:
            t = b.vol_par_type_origine.setdefault((typ, origine), [0, 0])
            t[0] += nb
            t[1] += vol

    def _ligne(self, source: str, taille, mtime_ns, categorie, origine, decision, detail, cible,
               nb: int, r: int = -1):
        hexa = "" if encodable(source) else source.encode("utf-8", "surrogatepass").hex()
        regle = ""
        if r >= 0:
            regle = sur(self.regles[r].source)
            cv = self.bilan.couverture.setdefault(r, [0, 0, 0, 0])
            cv[0] += 1
        self.ecrire([sur(source), hexa, taille, mtime_ns, categorie, origine or "", decision,
                     detail, cible or "", nb, regle])

    def regle(self, idx: int) -> int:
        return self.prep.regle_de[idx] if self.actives else -1

    def _conflit_regle(self, k: int, r: int):
        """Autre règle dont la destination (ou un de ses ancêtres) porte la clé k, sinon None."""
        autres = self.cles_regles.get(k)
        if autres and (autres - {r}):
            return min(autres - {r})
        return None

    def _reserver_dossiers(self, parts: list[str], r: int = -1):
        """Réserve les dossiers parents d'une cible. Renvoie None si tout va bien, sinon
        « fichier » (un dossier tomberait sur un fichier) ou l'indice d'une autre règle."""
        chemin = ""
        seuil = len(self.regles[r].parts) if r >= 0 else len(parts) + 1
        for n, p in enumerate(parts, start=1):
            chemin = p if not chemin else chemin + SEP_CIBLE + p
            k = cle(chemin)
            if n > seuil:
                autre = self._conflit_regle(k, r)
                if autre is not None:
                    return autre
            if k in self.cles_fichiers:
                return "fichier"
            self.cles_dossiers.add(k)
        return None

    def cible(self, parts_dossier: list[str], nom: str, source: str, r: int = -1):
        """Cible finale d'un fichier : (cible, renommé, conflit). conflit vaut None, « fichier »
        ou l'indice d'une autre règle. Les dossiers sont assainis et réservés une fois par
        dossier source, type et règle (cache vidé à chaque dossier)."""
        cle_cache = (tuple(parts_dossier), r)
        if cle_cache not in self._cache:
            propres, renomme_d = [], False
            for p in parts_dossier:
                q, change = assainir(p)
                propres.append(q)
                renomme_d = renomme_d or change
            conflit = self._reserver_dossiers(propres, r)
            self._cache[cle_cache] = (propres, renomme_d, conflit)
        propres, renomme, conflit = self._cache[cle_cache]
        if conflit is not None:
            return None, renomme, conflit
        nom_propre, change = assainir(nom)
        renomme = renomme or change
        base = SEP_CIBLE.join(propres)
        candidat = base + SEP_CIBLE + nom_propre
        if r >= 0:
            autre = self._conflit_regle(cle(candidat), r)
            if autre is not None:  # jamais de renommage entre deux règles
                return None, renomme, autre
        essai = 0
        while cle(candidat) in self.cles_fichiers or cle(candidat) in self.cles_dossiers:
            candidat = base + SEP_CIBLE + renommer_collision(nom_propre, source, essai)
            renomme = True
            essai += 1
        self.cles_fichiers.add(cle(candidat))
        return candidat, renomme, None

    # -- passage 2 ----------------------------------------------------------------------
    def executer(self) -> Bilan:
        debut = time.time()
        res = self.res
        pile = [0]
        try:
            while pile:
                idx = pile.pop()
                d = res.dossiers[idx]
                enfants = sorted(d.enfants, key=lambda e: res.dossiers[e].nom, reverse=True)
                pile.extend(enfants)
                self._traiter_dossier(idx)
        except KeyboardInterrupt:
            self.bilan.interrompu = True
            self.bilan.raison("plan interrompu (Ctrl+C)")
        for norm, brut in self.exceptions.items():
            if norm not in self.exceptions_utilisees:
                self.bilan.exceptions_inutiles.append(brut)
        if self.actives and not self.bilan.interrompu:
            for k, r in enumerate(self.regles):
                if self.bilan.couverture.get(k, [0])[0] == 0:
                    self.bilan.regles_vides.append(r)
            if self.bilan.regles_vides:
                self.bilan.raison("règles qui ne captent aucun fichier (voir la couverture des règles)")
        if not self.bilan.interrompu and not self.bilan.incomplet():
            if self.bilan.total_fichiers != res.nb_fichiers or self.bilan.total_volume != res.volume:
                self.bilan.raison("invariant non respecté : le plan ne couvre pas exactement le scan")
        self.bilan.duree = time.time() - debut
        return self.bilan

    def _ecart(self, idx: int, texte: str) -> None:
        b = self.bilan
        b.nb_ecarts += 1
        if len(b.ecarts) < LISTE_MAX:
            b.ecarts.append((sur(self.rel(idx)) or "(racine)", texte))
        b.raison("le disque a changé entre les deux passages (ou lecture incohérente)")

    def _illisible(self, idx: int, nb: int, vol: int, cause: str) -> None:
        """Fichiers propres d'un dossier illisible : non planifiés (ou acceptés par exception)."""
        rel = self.rel(idx)
        norm = _norm_rel(rel)
        b = self.bilan
        if norm in self.exceptions:
            self.exceptions_utilisees.add(norm)
            decision = D_ACCEPTE
            b.reserves.append((sur(rel) or "(racine)", cause))
        else:
            decision = D_NON_PLANIFIE
            if len(b.illisibles) < LISTE_MAX:
                b.illisibles.append((sur(rel) or "(racine)", cause))
            b.raison("dossiers illisibles (voir la liste ; à corriger ou à accepter par --exceptions)")
        self._ligne(rel or ".", vol, "", "", self.prep.origine.get(self.prep.ancre[idx]),
                    decision, X_ILLISIBLE, None, nb, self.regle(idx))
        self._compter(decision, nb, vol, None, None)

    def _traiter_dossier(self, idx: int) -> None:
        res = self.res
        d = res.dossiers[idx]
        chemin = res.chemin(idx)
        rel_dossier = self.rel(idx)
        self._cache = {}
        a = self.prep.ancre[idx]
        self._rel_ancre = _rel_parts(res, idx, a)
        r = self.regle(idx)
        self._rel_regle = _rel_parts(res, idx, self.regles[r].idx) if r >= 0 else None
        agrege = d.regen_niveau == SUR and not self.avec_regen
        if agrege:
            parent = res.dossiers[d.parent] if d.parent is not None else None
            if parent is None or parent.regen_niveau != SUR:
                self._ligne_agregee(idx)
        if d.erreur_propre:
            if not agrege:  # le régénérable sûr illisible est déjà compté dans sa ligne agrégée
                self._illisible(idx, d.nb_fichiers, d.volume, "illisible au premier passage")
            return
        try:
            with os.scandir(chemin_long(chemin)) as it:
                entrees = list(it)
        except OSError as exc:
            if not agrege:
                self._illisible(idx, d.nb_fichiers, d.volume, "illisible au second passage ("
                                + sur(str(getattr(exc, "strerror", None) or exc)) + ")")
            self._ecart(idx, "dossier devenu illisible")
            return
        entrees.sort(key=lambda e: e.name)
        sous_dossiers, fichiers = set(), []
        for e in entrees:
            try:
                genre, st = classer_entree(e)
            except OSError:
                self._ecart(idx, f"entrée illisible : {sur(e.name)}")
                continue
            if genre == DOSSIER:
                sous_dossiers.add(e.name)
            elif genre == FICHIER:
                fichiers.append((e.name, st))
        attendus = {res.dossiers[e].nom for e in d.enfants}
        if sous_dossiers != attendus:
            self._ecart(idx, "sous-dossiers différents du premier passage")
        if len(fichiers) != d.nb_fichiers or sum(st.st_size for _, st in fichiers) != d.volume:
            self._ecart(idx, "fichiers différents du premier passage (nombre ou volume)")
        for nom, st in fichiers:
            self._traiter_fichier(idx, d, rel_dossier, nom, st)
            if self.afficher and self.horloge() >= self.prochain:
                self.prochain = self.horloge() + scan.INTERVALLE_PROGRESSION
                journal_cmd.progression(self.afficher, f"  plan : {nombre(self.bilan.total_fichiers)} "
                                        f"fichiers, {taille_lisible(self.bilan.total_volume)}")

    def _ligne_agregee(self, idx: int) -> None:
        """Une ligne pour toute une tête régénérable « sûre » (chiffres du passage 1, vérifiés
        dossier par dossier au passage 2)."""
        res = self.res
        nb = vol = 0
        pile = [idx]
        while pile:
            j = pile.pop()
            dj = res.dossiers[j]
            if dj.regen_niveau != SUR:
                continue  # île non régénérable : ses fichiers, et le SUR en dessous, ont leurs lignes
            nb += dj.nb_fichiers
            vol += dj.volume
            pile.extend(dj.enfants)
        d = res.dossiers[idx]
        r = self.regle(idx)
        self._ligne(self.rel(idx), vol, "", "", self.prep.origine.get(self.prep.ancre[idx]),
                    D_REGEN, f"{X_AGREGE} : {d.regen}", None, nb, r)
        self._compter(D_REGEN, nb, vol, None, None)
        if r >= 0:
            self.bilan.couverture[r][3] += vol

    def _traiter_fichier(self, idx: int, d, rel_dossier: str, nom: str, st) -> None:
        prep, b = self.prep, self.bilan
        taille = st.st_size
        source = os.path.join(rel_dossier, nom) if rel_dossier else nom
        categorie = type_de_fichier(nom, taille)
        a = prep.ancre[idx]
        origine = prep.origine[a]
        mtime_ns = getattr(st, "st_mtime_ns", int(st.st_mtime * 1e9))
        if d.regen_niveau == SUR and not self.avec_regen:
            return  # déjà compté dans la ligne agrégée de sa tête
        fichier_systeme = nom.lower() in FICHIERS_REGEN or extension(nom) in EXT_FICHIERS_REGEN
        r = self.regle(idx)
        if fichier_systeme and d.regen is None and not self.avec_regen:
            self._ligne(source, taille, mtime_ns, categorie, origine, D_REGEN, X_SYSTEME, None, 1, r)
            self._compter(D_REGEN, 1, taille, None, None)
            if r >= 0:
                b.couverture[r][3] += taille
            return
        typ = prep.type_dossier[idx]
        if typ is None:  # fichier posé sous l'ancre ou dans un dossier de passage
            typ = TYPE_PAR_CATEGORIE.get(categorie, T_DOCUMENTS)
        if (d.regen_niveau == SUR or fichier_systeme) and self.avec_regen:
            typ = T_REGEN
        if r >= 0:
            parts = list(self.regles[r].parts) + self._rel_regle
        elif self.actives:
            parts = [NON_CLASSE, typ, origine] + self._rel_ancre
        else:
            parts = [typ, origine] + self._rel_ancre
        cible, renomme, conflit = self.cible(parts, nom, source, r)
        if conflit is not None:
            if conflit == "fichier":
                if len(b.conflits) < LISTE_MAX:
                    b.conflits.append(sur(source))
                b.raison("conflit de chemin cible (un dossier tomberait sur un fichier)")
                detail = "conflit de cible"
            else:
                if len(b.conflits_regles) < LISTE_MAX:
                    b.conflits_regles.append((sur(source), sur(self.regles[r].source),
                                              sur(self.regles[conflit].source)))
                b.raison("conflit entre deux règles (le contenu de l'une tomberait dans l'autre)")
                detail = X_CONFLIT_REGLES
            self._ligne(source, taille, mtime_ns, categorie, origine, D_NON_PLANIFIE,
                        detail, None, 1, r)
            self._compter(D_NON_PLANIFIE, 1, taille, None, None)
            return
        details = []
        if d.regen_niveau == A_CONFIRMER:
            details.append(X_A_CONFIRMER)
        if renomme:
            details.append(X_RENOMME)
            b.nb_renommes += 1
            if len(b.renommes) < LISTE_MAX:
                b.renommes.append((sur(source), sur(cible)))
        longueur = longueur16(cible)
        if longueur > LONGUEUR_ALERTE:
            b.nb_longs += 1
            if len(b.longs) < LISTE_MAX:
                b.longs.append(sur(cible))
        b.long_max = max(b.long_max, longueur)
        self._ligne(source, taille, mtime_ns, categorie, origine, D_COPIER, ", ".join(details),
                    cible, 1, r)
        if self.actives:
            self._compter(D_COPIER, 1, taille, parts[0], parts[1] if len(parts) > 1 else "")
            if r >= 0:
                b.couverture[r][1] += 1
                b.couverture[r][2] += taille
            else:
                rel_a = self._rel_ancre
                k = (origine, rel_a[0] if rel_a else "(fichiers posés à la racine)")
                t = b.non_classe.setdefault(k, [0, 0])
                t[0] += 1
                t[1] += taille
        else:
            self._compter(D_COPIER, 1, taille, typ, origine)


# --------------------------------------------------------------------------------------
# Rapport
# --------------------------------------------------------------------------------------


def statut(bilan: Bilan) -> str:
    if bilan.incomplet():
        return "INCOMPLET"
    if bilan.reserves:
        return "COMPLET AVEC RÉSERVES"
    return "COMPLET"


def identite_stable(ident: dict) -> dict:
    """La part de l'identité qui ne change pas d'un PC à l'autre ni avec la lecture seule : c'est
    elle qui va dans la ligne de contrôle, pour que deux plans du même disque restent identiques."""
    if not ident or "erreur" in ident:
        return {"erreur": (ident or {}).get("erreur", "inconnue"), "sep": os.sep}
    return {k: ident.get(k, "") for k in ("serie", "fs", "dans_volume", "sep")}


def _texte_identite(prep) -> str:
    ident = getattr(prep, "identite", None)
    if not ident:
        return ""
    if "erreur" in ident:
        return f" Disque non identifié ({ident['erreur']}) : la copie refusera ce plan."
    return (f" Disque : série {ident['serie']}, {ident['fs'] or 'système de fichiers inconnu'}"
            + (f", « {ident['nom']} »" if ident.get("nom") else "") + ".")


def rendre_rapport(prep: Preparation, bilan: Bilan, avec_regen: bool, nom_regles: str = "") -> str:
    res = prep.res
    o = io.StringIO()
    w = o.write
    st = statut(bilan)
    w(f"# Plan de rangement — {sur(res.racine)}\n\n")
    if st == "INCOMPLET":
        w("> **PLAN INCOMPLET** — il ne doit servir ni à copier ni à faire le ménage. Raisons :\n")
        for r in bilan.statut_raisons:
            w(f"> - {r}\n")
        w("\n")
    elif st == "COMPLET AVEC RÉSERVES":
        w("> **PLAN COMPLET AVEC RÉSERVES** : des dossiers illisibles ont été acceptés par le fichier "
          "d'exceptions (section 6). Leur contenu n'est pas dans le plan ; le ménage ne devra jamais "
          "y toucher.\n\n")
    else:
        w("> **PLAN COMPLET** : chaque fichier du disque a une décision.\n\n")
    w(f"*plan.py v{VERSION} (scan.py v{scan.VERSION}) — "
      f"{_dt.datetime.fromtimestamp(res.debut):%d/%m/%Y %H:%M}, "
      f"passage 1 : {int(res.fin - res.debut)} s, passage 2 : {int(bilan.duree)} s. Lecture seule : "
      "rien n'a été copié, déplacé ni supprimé." + _texte_identite(prep) + "*\n\n")
    if prep.regles:
        w(f"Règles de rangement : **{len(prep.regles)}** (fichier `{scan._md(nom_regles)}`, empreinte "
          f"`{empreinte_regles(prep.regles)}`). Les fichiers qu'aucune règle ne couvre vont dans "
          f"`{NON_CLASSE}\\` (section 8).\n\n")
        recup = [r for r in prep.regles if r.recuperer]
        if recup:
            w(f"**Récupérations** ({COL_RECUPERER} = oui) : {len(recup)} dossier(s) repris dans une "
              "corbeille et copiés vers leur destination (section 8).\n\n")

    w("## 1. Décisions\n\n| Décision | Fichiers | Volume |\n|---|---:|---:|\n")
    for dec in (D_COPIER, D_REGEN, D_NON_PLANIFIE, D_ACCEPTE):
        if dec in bilan.nb_par_decision:
            w(f"| {dec} | {nombre(bilan.nb_par_decision[dec])} | "
              f"{taille_lisible(bilan.vol_par_decision[dec])} |\n")
    w(f"| **Total** | **{nombre(bilan.total_fichiers)}** | **{taille_lisible(bilan.total_volume)}** |\n")
    w(f"\nLe scan a vu {nombre(res.nb_fichiers)} fichiers ({taille_lisible(res.volume)}). ")
    if not bilan.interrompu and bilan.total_fichiers == res.nb_fichiers and bilan.total_volume == res.volume:
        w("**Le plan les couvre exactement.**\n")
    else:
        w("**Le plan ne les couvre pas exactement** (voir le statut).\n")
    if not avec_regen:
        w("\nLe régénérable « sûr » n'est pas planifié (une ligne par dossier dans le CSV). "
          "Option `--avec-regenerable` pour le planifier dans `Régénérable\\`.\n")

    w("\n## 2. Où vont les fichiers copiés\n\n")
    par_type: dict = {}
    for (typ, ori), (nb, vol) in bilan.vol_par_type_origine.items():
        par_type.setdefault(typ, []).append((ori, nb, vol))
    if not par_type:
        w("Aucun fichier à copier.\n")
    ordre = list(PREMIERS_NIVEAUX) + [T_BUREAU, T_DOCUMENTS, T_IMAGES, T_VIDEOS, T_MUSIQUE, T_TELECH,
                                      T_PROJETS, T_LOGICIELS, T_IMAGES_DISQUE, T_DIVERS,
                                      T_A_CONFIRMER, T_REGEN, NON_CLASSE]
    for typ in sorted(par_type, key=lambda t: ordre.index(t) if t in ordre else 99):
        lignes = sorted(par_type[typ], key=lambda x: (-x[2], x[0]))
        w(f"**{typ}\\** — {taille_lisible(sum(x[2] for x in lignes))}, "
          f"{nombre(sum(x[1] for x in lignes))} fichiers\n\n"
          f"| {'Sous-dossier' if prep.regles else 'Origine'} | Fichiers | Volume |\n|---|---:|---:|\n")
        for ori, nb, vol in lignes:
            w(f"| {scan._md(ori)} | {nombre(nb)} | {taille_lisible(vol)} |\n")
        w("\n")

    w("## 3. Branches mixtes\n\nBranches rangées selon leur catégorie dominante mais qui contiennent "
      f"aussi plus de {taille_lisible(SEUIL_SECONDAIRE)} d'une autre catégorie.\n\n")
    if not prep.secondaires:
        w("Aucune.\n")
    else:
        w("| Branche | Rangée dans | Détail |\n|---|---|---|\n")
        for i, (dom, vols) in sorted(prep.secondaires.items(), key=lambda x: res.chemin(x[0]).lower()):
            detail = ", ".join(f"{c} {taille_lisible(v)}" for c, v in sorted(vols.items(), key=lambda x: -x[1]))
            w(f"| {scan._md(scan._rel(res, i))} | {prep.type_dossier[i]} | {detail} |\n")

    w("\n## 4. Fichiers renommés\n\nNoms invalides sous Windows ou collisions sans casse : la cible "
      "est assainie de façon déterministe (`~` + empreinte).\n\n")
    if not bilan.nb_renommes:
        w("Aucun.\n")
    else:
        w(f"{nombre(bilan.nb_renommes)} fichiers.\n\n| Source | Cible |\n|---|---|\n")
        for s, c in bilan.renommes:
            w(f"| {scan._md(s)} | {scan._md(c)} |\n")

    w(f"\n## 5. Chemins cibles longs (plus de {LONGUEUR_ALERTE} caractères)\n\n")
    w(f"{nombre(bilan.nb_longs)} chemins ; le plus long fait {bilan.long_max} caractères "
      "(sans la racine de la future sauvegarde).\n")
    if prep.regles:
        w(f"Repère : {LONGUEUR_ALERTE} unités relatives ≈ 240 avec une racine de sauvegarde de 40 "
          "caractères au plus ; au-delà de 260 au total, la copie devra utiliser des chemins longs.\n")
    for c in bilan.longs[:50]:
        w(f"- {scan._md(c)}\n")

    w("\n## 6. Dossiers illisibles\n\n")
    if not bilan.illisibles and not bilan.reserves:
        w("Aucun.\n")
    if bilan.illisibles:
        w("**Non planifiés** (rendent le plan incomplet) :\n\n")
        for r, cause in bilan.illisibles:
            w(f"- {scan._md(r)} — {cause}\n")
    if bilan.reserves:
        w("\n**Acceptés par le fichier d'exceptions** (contenu hors plan, **y compris les fichiers "
          "lisibles de ces dossiers** ; ménage interdit) :\n\n")
        for r, cause in bilan.reserves:
            w(f"- {scan._md(r)} — {cause}\n")
    if bilan.exceptions_inutiles:
        w("\n**Exceptions sans effet** (aucun dossier illisible de ce nom) :\n\n")
        for e in bilan.exceptions_inutiles:
            w(f"- {scan._md(e)}\n")

    w("\n## 7. Écarts entre les deux passages, conflits et liens\n\n")
    if res.nb_liens:
        w(f"Liens et jonctions non suivis (ni planifiés, ni comptés comme fichiers) : "
          f"{nombre(res.nb_liens)} — voir le rapport du scan.\n\n")
    if not bilan.nb_ecarts and not bilan.conflits and not bilan.conflits_regles:
        w("Aucun.\n")
    for r, t in bilan.ecarts:
        w(f"- {scan._md(r)} — {t}\n")
    if bilan.nb_ecarts > len(bilan.ecarts):
        w(f"\n… et {nombre(bilan.nb_ecarts - len(bilan.ecarts))} autres écarts.\n")
    for c in bilan.conflits:
        w(f"- conflit de cible : {scan._md(c)}\n")
    for src, ra, rb in bilan.conflits_regles:
        w(f"- conflit entre règles : {scan._md(src)} (règle « {scan._md(ra)} ») tomberait dans la "
          f"destination de la règle « {scan._md(rb)} »\n")
    if prep.regles:
        _section_couverture(prep, bilan, w)
    return o.getvalue()


def _section_couverture(prep: Preparation, bilan: Bilan, w) -> None:
    res = prep.res
    w("\n## 8. Couverture des règles\n\n")
    w("| Règle (dossier source) | Destination | Fichiers copiés | Volume copié | Régénérable |\n"
      "|---|---|---:|---:|---:|\n")
    for k, r in enumerate(prep.regles):
        lignes, nb, vol, regen = bilan.couverture.get(k, [0, 0, 0, 0])
        vide = " **(vide)**" if lignes == 0 else ""
        if r.recuperer:
            vide += " **(récupéré d'une corbeille)**"
        w(f"| {scan._md(r.source)}{vide} | {scan._md(r.destination)} | {nombre(nb)} | "
          f"{taille_lisible(vol)} | {taille_lisible(regen)} |\n")
    imbriquees = []
    for k, r in enumerate(prep.regles):
        p = res.dossiers[r.idx].parent
        parent = prep.regle_de[p] if p is not None else -1
        if parent >= 0:
            imbriquees.append((r, prep.regles[parent]))
    if imbriquees:
        w("\n**Règles imbriquées** (une règle sous le dossier d'une autre : elle l'emporte pour "
          "son sous-dossier) :\n\n")
        for r, parent in imbriquees:
            w(f"- {scan._md(r.source)} (dans « {scan._md(parent.source)} »)\n")
    nb_nc = sum(v[0] for v in bilan.non_classe.values())
    vol_nc = sum(v[1] for v in bilan.non_classe.values())
    w(f"\n**{NON_CLASSE}** : {nombre(nb_nc)} fichiers, {taille_lisible(vol_nc)}.\n")
    if bilan.non_classe:
        w("\n| Origine | Premier dossier sous l'ancre | Fichiers | Volume |\n|---|---|---:|---:|\n")
        for (ori, br), (nb, vol) in sorted(bilan.non_classe.items(), key=lambda x: (-x[1][1], x[0]))[:LISTE_MAX]:
            w(f"| {scan._md(ori)} | {scan._md(br)} | {nombre(nb)} | {taille_lisible(vol)} |\n")


# --------------------------------------------------------------------------------------
# Squelette de règles
# --------------------------------------------------------------------------------------


def lignes_squelette(res: scan.Resultat, profondeur: int = SQUELETTE_PROFONDEUR) -> tuple[list, int]:
    """Lignes du squelette (Source, Destination vide, volume utile, fichiers, indice) et le nombre
    de dossiers omis parce que leur nom ne peut pas s'écrire dans une règle."""
    prep = preparer(res)
    dossiers = res.dossiers
    utile = scan.volumes_utiles(res)
    unites = prep.unites
    sous_unite = [-1] * len(dossiers)   # profondeur sous l'unité (-1 : hors unité)
    sous_sur = [False] * len(dossiers)
    for i, d in enumerate(dossiers):
        if d.parent is None:
            continue
        p = d.parent
        sous_sur[i] = sous_sur[p] or dossiers[p].regen_niveau == SUR or d.regen_niveau == SUR
        if i in unites:
            sous_unite[i] = 0
        elif sous_unite[p] >= 0:
            sous_unite[i] = sous_unite[p] + 1
    utiles_nb = [0] * len(dossiers)     # fichiers hors régénérable, sous-dossiers compris
    for i in range(len(dossiers) - 1, -1, -1):
        d = dossiers[i]
        if d.regen is None:
            utiles_nb[i] += d.nb_fichiers - d.regen_fic_nb
        if d.parent is not None:
            utiles_nb[d.parent] += utiles_nb[i]
    lignes, omis = [], 0
    for i, d in enumerate(dossiers):
        if d.parent is None or sous_sur[i]:
            continue
        est_unite, est_ancre = i in unites, prep.ancre[i] == i
        dans_profondeur = 0 <= sous_unite[i] <= profondeur and utile[i] >= SQUELETTE_SEUIL
        if not (est_unite or est_ancre or prep.passage[i] or dans_profondeur):
            continue
        parts = _rel_parts(res, i, 0)
        if any(not encodable(c) or "\\" in c or "/" in c for c in parts) or parts[0].startswith("#"):
            omis += 1   # ne peut pas s'écrire comme Source (ou serait lu comme un commentaire)
            continue
        indice = []
        if est_unite:
            indice.append("unité")
        if est_ancre and prep.est_ancre_profil[i]:
            indice.append("profil")
        if prep.passage[i]:
            indice.append("dossier de passage")
        if d.regen_niveau == A_CONFIRMER:
            indice.append("à confirmer")
        if prep.type_dossier[i]:
            indice.append(f"type v1.2 : {prep.type_dossier[i]}")
        indice.append(f"origine : {prep.origine[prep.ancre[i]]}")
        lignes.append(["\\".join(parts), "", utile[i], utiles_nb[i], " ; ".join(indice)])
    lignes.sort(key=lambda l: (_norm(l[0]), l[0]))
    return lignes, omis


def ecrire_squelette(res: scan.Resultat, sortie: str, profondeur: int = SQUELETTE_PROFONDEUR) -> tuple[str, int, int]:
    if res.interrompu:
        raise ValueError("Le premier passage a été interrompu : aucun squelette n'est produit.")
    if est_dans(sortie, res.racine):
        raise ValueError("Le dossier de sortie est sur le disque analysé : refusé.")
    os.makedirs(sortie, exist_ok=True)
    lignes, omis = lignes_squelette(res, profondeur)
    horo = _dt.datetime.fromtimestamp(res.debut).strftime("%Y%m%d_%H%M%S")
    temp = _temporaire(sortie, f"regles_squelette_{horo}.csv")
    try:
        with open(temp, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f, delimiter=";")
            writer.writerow(["Source", "Destination", "Volume utile", "Fichiers utiles", "Indice"])
            writer.writerows(lignes)
        final = _publier(temp, sortie, f"regles_squelette_{horo}", ".csv")
        temp = None
    finally:
        if temp:
            try:
                os.remove(temp)
            except OSError:
                pass
    return final, len(lignes), omis


# --------------------------------------------------------------------------------------
# Écriture
# --------------------------------------------------------------------------------------


def _temporaire(dossier: str, base: str) -> str:
    n = 0
    while True:
        chemin = os.path.join(dossier, f"{base}{'' if n == 0 else f'_{n}'}.partiel")
        try:
            with open(chemin, "x"):
                return chemin
        except FileExistsError:
            n += 1


def _publier(temp: str, dossier: str, base: str, ext: str) -> str:
    """Donne au temporaire un nom libre (réservé par création exclusive) : jamais d'écrasement."""
    n = 0
    while True:
        final = os.path.join(dossier, f"{base}{'' if n == 0 else f'_{n}'}{ext}")
        try:
            with open(final, "x"):
                pass
            break
        except FileExistsError:
            n += 1
    try:
        os.replace(temp, final)
    except BaseException:
        try:
            os.remove(final)
        except OSError:
            pass
        raise
    return final


def faire_plan(res: scan.Resultat, sortie: str, avec_regen: bool = False,
               exceptions: list[str] | None = None, afficher=None,
               regles: list | None = None, nom_regles: str = "") -> tuple[str, str, Bilan]:
    """Passage 2 et écriture du plan. `res` doit venir d'un scan non interrompu."""
    if res.interrompu:
        raise ValueError("Le premier passage a été interrompu : aucun plan n'est produit.")
    if est_dans(sortie, res.racine):
        raise ValueError("Le dossier de sortie est sur le disque analysé : refusé.")
    os.makedirs(sortie, exist_ok=True)
    horo = _dt.datetime.fromtimestamp(res.debut).strftime("%Y%m%d_%H%M%S")
    prep = preparer(res)
    prep.identite = identite_volume(res.racine)
    info_regles = ""
    if regles:
        appliquer_regles(prep, regles)
        info_regles = f" ; règles : {len(regles)} (empreinte {empreinte_regles(regles)})"
    temp_csv = _temporaire(sortie, f"plan_{horo}.csv")
    temp_md = None
    try:
        with open(temp_csv, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f, delimiter=";")
            writer.writerow(ENTETE_CSV)
            plan = Planificateur(prep, writer.writerow, avec_regen, exceptions, afficher)
            bilan = plan.executer()
            # Ligne de contrôle : le statut voyage avec le fichier, même renommé.
            writer.writerow([LIGNE_FIN, "FIN", bilan.total_volume, "", "",
                             json.dumps(identite_stable(prep.identite), ensure_ascii=False,
                                        sort_keys=True), statut(bilan),
                             f"scan : {res.nb_fichiers} fichiers, {res.volume} octets ; "
                             f"scan.py {scan.VERSION} ; plan.py {VERSION}{info_regles}", "", bilan.total_fichiers, ""])
        texte = rendre_rapport(prep, bilan, avec_regen, nom_regles)
        temp_md = _temporaire(sortie, f"plan_{horo}.md")
        with open(temp_md, "w", encoding="utf-8", newline="\n") as f:
            f.write(texte)
        base = f"plan_{horo}" + ("_INCOMPLET" if bilan.incomplet() else "")
        # Le rapport d'abord, le CSV (fichier machine) en dernier : jamais de CSV sans rapport.
        md = _publier(temp_md, sortie, base, ".md")
        temp_md = None
        cs = _publier(temp_csv, sortie, base, ".csv")
        temp_csv = None
    finally:
        for t in (temp_csv, temp_md):
            if t:
                try:
                    os.remove(t)
                except OSError:
                    pass
    return md, cs, bilan


# --------------------------------------------------------------------------------------
# Interface
# --------------------------------------------------------------------------------------


def verifier_exceptions(chemin: str | None, racine: str) -> str | None:
    if not chemin:
        return None
    if not os.path.isfile(chemin):
        return f"Fichier d'exceptions introuvable : {sur(chemin)}"
    if est_dans(chemin, racine):
        return ("Le fichier d'exceptions est sur le disque analysé : refusé "
                "(rien ne doit y être ouvert). Placez-le ailleurs.")
    return None


def verifier_regles(chemin: str | None, racine: str) -> str | None:
    if not chemin:
        return None
    if not os.path.isfile(chemin):
        return f"Fichier de règles introuvable : {sur(chemin)}"
    if est_dans(chemin, racine):
        return ("Le fichier de règles est sur le disque analysé : refusé "
                "(rien ne doit y être ouvert). Placez-le ailleurs.")
    return None


def assistant_squelette(entree=input, afficher=print, profondeur: int = SQUELETTE_PROFONDEUR):
    afficher("TriSauvegardes — squelette de règles de rangement (lecture seule)\n")
    racine = entree("Disque ou dossier de sauvegardes (ex. E:\\) : ").strip()
    if not racine:
        afficher("Abandon : aucun dossier indiqué.")
        return 1
    defaut = scan._sortie_defaut()
    sortie = entree(f"Dossier des rapports [{defaut}] : ").strip().strip('"') or defaut
    return main([racine, "--sortie", sortie, "--squelette", "--profondeur", str(profondeur)])


def assistant(entree=input, afficher=print):
    afficher("TriSauvegardes — plan de rangement (lecture seule : rien n'est copié ni supprimé)\n")
    lecteurs = scan.lecteurs_disponibles()
    if lecteurs:
        afficher("Lecteurs présents : " + "  ".join(lecteurs))
    racine = entree("Disque ou dossier de sauvegardes (ex. E:\\) : ").strip()
    if not racine:
        afficher("Abandon : aucun dossier indiqué.")
        return None
    racine = scan.normaliser_racine(racine)
    defaut = scan._sortie_defaut()
    sortie = entree(f"Dossier des rapports [{defaut}] : ").strip().strip('"') or defaut
    sortie = os.path.abspath(sortie)
    avec = entree("Planifier aussi le régénérable « sûr » (node_modules, copie de Windows…) ? (o/N) : ")
    avec_regen = avec.strip().lower() in ("o", "oui", "y", "yes")
    exc = entree("Fichier d'exceptions (dossiers illisibles acceptés) [aucun] : ").strip().strip('"')
    regles = entree("Fichier de règles de rangement (CSV) [aucun] : ").strip().strip('"')
    erreur = (scan.verifier(racine, sortie) or verifier_exceptions(exc, racine)
              or verifier_regles(regles, racine))
    if erreur:
        afficher("Abandon : " + erreur)
        return None
    afficher(f"\nPlan de {sur(racine)}, rapports dans {sur(sortie)}.")
    afficher("Le disque sera lu DEUX fois (durée ≈ 2 × celle du scan). Rien n'y sera modifié.")
    if entree("Lancer ? (o/n) : ").strip().lower() not in ("o", "oui", "y", "yes"):
        afficher("Abandon.")
        return None
    return racine, sortie, avec_regen, (exc or None), (regles or None)


def main(argv=None, entree=input) -> int:
    scan._configurer_console()
    parser = argparse.ArgumentParser(
        description="Prépare, en lecture seule, le plan de rangement d'un disque de sauvegardes.")
    parser.add_argument("racine", nargs="?", help="disque ou dossier à planifier (ex. E:\\)")
    parser.add_argument("--sortie", help="dossier des rapports (par défaut : rapports\\ à côté du script)")
    parser.add_argument("--avec-regenerable", action="store_true",
                        help="planifier aussi le régénérable « sûr » dans Régénérable\\")
    parser.add_argument("--exceptions", help="fichier texte : dossiers illisibles acceptés, un par ligne")
    parser.add_argument("--regles", help="fichier CSV de règles de rangement (Source;Destination)")
    parser.add_argument("--squelette", action="store_true",
                        help="écrire seulement un squelette de règles (passage 1 seul, pas de plan)")
    parser.add_argument("--profondeur", type=int, default=SQUELETTE_PROFONDEUR,
                        help=f"squelette : profondeur sous chaque unité (défaut {SQUELETTE_PROFONDEUR})")
    parser.add_argument("--version", action="version", version=f"plan.py {VERSION}")
    args = parser.parse_args(argv)
    fichier_regles = None
    if args.racine is None:
        if args.squelette and not (args.regles or args.exceptions or args.avec_regenerable or args.sortie):
            if args.profondeur < 0:
                print("Erreur : --profondeur doit être positive ou nulle", file=sys.stderr)
                return 1
            return assistant_squelette(entree=entree, profondeur=args.profondeur)
        if (args.regles or args.exceptions or args.avec_regenerable or args.sortie or args.squelette
                or args.profondeur != SQUELETTE_PROFONDEUR):
            print("Erreur : indiquez le disque ou dossier à planifier quand vous donnez des options "
                  "(sans aucun argument, l'assistant pose les questions).", file=sys.stderr)
            return 1
        choix = assistant(entree=entree)
        if choix is None:
            return 1
        racine, sortie, avec_regen, fichier_exc, fichier_regles = choix
        journal_cmd.proteger(racine)
    else:
        racine = scan.normaliser_racine(args.racine)
        journal_cmd.proteger(racine)
        sortie = os.path.abspath(args.sortie) if args.sortie else scan._sortie_defaut()
        avec_regen, fichier_exc, fichier_regles = args.avec_regenerable, args.exceptions, args.regles
        erreur = (scan.verifier(racine, sortie) or verifier_exceptions(fichier_exc, racine)
                  or verifier_regles(fichier_regles, racine))
        if not erreur and args.squelette and (fichier_regles or fichier_exc or avec_regen):
            erreur = "--squelette ne se combine pas avec --regles, --exceptions ni --avec-regenerable"
        if not erreur and args.profondeur < 0:
            erreur = "--profondeur doit être positive ou nulle"
        if erreur:
            print("Erreur : " + erreur, file=sys.stderr)
            return 1
    actives = None
    if fichier_regles:
        try:
            actives = lire_fichier_regles(fichier_regles)
        except ErreurRegles as exc:
            print("Erreur dans le fichier de règles :", file=sys.stderr)
            for e in exc.erreurs:
                print(f"  - {e}", file=sys.stderr)
            return 1
    try:
        exceptions = lire_exceptions(fichier_exc)
    except (OSError, UnicodeDecodeError) as exc:
        print(f"Erreur : fichier d'exceptions illisible : {sur(str(exc))}", file=sys.stderr)
        return 1
    print(f"Passage 1/2 : analyse de {sur(racine)}… (Ctrl+C pour arrêter)")
    res = scan.scanner(racine, afficher=lambda t: print(t, flush=True))
    if res.interrompu:
        print("Premier passage interrompu : aucun plan n'est produit.", file=sys.stderr)
        return 130
    if args.racine is not None and args.squelette:
        try:
            chemin, n, omis = ecrire_squelette(res, sortie, args.profondeur)
        except (OSError, ValueError) as exc:
            print(f"Erreur : impossible d'écrire le squelette : {sur(str(exc))}", file=sys.stderr)
            return 1
        print(f"Squelette de règles : {sur(chemin)} ({nombre(n)} dossiers"
              + (f", {nombre(omis)} omis car leur nom ne peut pas s'écrire dans une règle" if omis else "")
              + "). Remplissez la colonne Destination, puis relancez avec --regles.")
        return 0
    regles = None
    if actives is not None:
        try:
            regles = resoudre_regles(res, actives)
        except ErreurRegles as exc:
            print("Erreur dans le fichier de règles (aucun plan n'est produit) :", file=sys.stderr)
            for e in exc.erreurs:
                print(f"  - {e}", file=sys.stderr)
            return 1
    print("Passage 2/2 : vérification et plan…")
    try:
        md, cs, bilan = faire_plan(res, sortie, avec_regen, exceptions,
                                   afficher=lambda t: print(t, flush=True), regles=regles,
                                   nom_regles=os.path.basename(fichier_regles or ""))
    except KeyboardInterrupt:
        print("Interrompu pendant l'écriture : aucun CSV de plan n'a été laissé "
              "(un rapport seul a pu être écrit).", file=sys.stderr)
        return 130
    except (OSError, ValueError) as exc:
        print(f"Erreur : impossible d'écrire le plan dans {sur(sortie)} : {sur(str(exc))}", file=sys.stderr)
        return 1
    print(f"\nPlan {statut(bilan)} : {nombre(bilan.total_fichiers)} fichiers, "
          f"{taille_lisible(bilan.total_volume)}.")
    for r in bilan.statut_raisons:
        print(f"  - {r}")
    print(f"Rapport : {sur(md)}\nPlan (fichier machine, ne pas ouvrir dans Excel) : {sur(cs)}")
    if bilan.interrompu:
        return 130
    return 2 if bilan.incomplet() else 0


if __name__ == "__main__":
    sys.exit(journal_cmd.executer("plan", main))
