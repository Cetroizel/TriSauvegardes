#!/usr/bin/env python3
"""TriSauvegardes — copie.py : copie vérifiée d'un plan de rangement (cycle 4b).

Réalise un plan COMPLET de plan.py : copie chaque ligne « copier » vers <destination>\\<Cible>,
puis prouve que chaque copie est identique à l'original.

    python copie.py                                              # assistant pas à pas
    python copie.py controler PLAN.csv SOURCE [DESTINATION] [--exceptions F]   # à blanc : n'écrit rien
    python copie.py copier    PLAN.csv SOURCE DESTINATION [--exceptions F] [--joindre F …]
    python copie.py verifier  DESTINATION [--apres-ejection] [--comparer AUTRE] [--exceptions F]

Garanties (voir docs/PLAN_copie.md et le LISEZMOI) :
- la SOURCE n'est qu'ouverte en lecture ; rien n'y est écrit, renommé ni supprimé ;
- la copie exige un volume source en lecture seule au niveau de Windows (diskpart) ;
- dans la destination, rien n'est jamais écrasé ni supprimé dans l'arbre rangé : un fichier faux
  ou inattendu est déplacé dans _TriSauvegardes\\rejets\\ ; seul le fichier temporaire à chemin
  fixe _TriSauvegardes\\en_cours\\copie.partiel est supprimé ;
- « identique à l'original » seulement après une vérification relue (après éjection du disque),
  et PROUVÉE seulement quand deux destinations copiées depuis la source concordent.
"""
from __future__ import annotations

import argparse
import csv
import datetime as _dt
import hashlib
import json
import os
import re
import shutil
import stat
import sys
import time
import unicodedata
from dataclasses import dataclass, field

import journal_cmd
import plan
import scan
from scan import chemin_long, est_dans, nombre, normaliser_racine, sur, taille_lisible

VERSION = "1.2"

DOSSIER_ETAT = "_TriSauvegardes"
MARQUEUR = "copie.json"
JOURNAL = "journal_copie.csv"
PLAN_COPIE = "plan.csv"
EN_COURS = "en_cours"
TEMPORAIRE = "copie.partiel"
REJETS = "rejets"
PIECES = "pieces"
VERROU = "verrou"
# Destination d'un assemblage (cycle 5b) : un marqueur global et un dossier d'état par plan.
MARQUEUR_ASSEMBLAGE = "assemblage.json"
ASSEMBLAGE_COPIE = "assemblage.csv"
PLANS = "plans"

BLOC = 8 * 1024 * 1024
ENTETE_JOURNAL = "# TriSauvegardes copie.py journal v1 ; plan sha256 "
COPIE, ADOPTE, ECHEC, ECART, ECARTE = 1, 2, 3, 4, 5
NOM_ETAT = {COPIE: "copie", ADOPTE: "adopte", ECHEC: "echec", ECART: "ecart", ECARTE: "ecarte"}
ETAT_DE = {v: k for k, v in NOM_ETAT.items()}
COPIES = (COPIE, ADOPTE)
MSG_DATE = "date non conservée"

DECISIONS = {"copier", "régénérable", "non planifié", "non planifié (accepté)"}
STATUTS_PLAN_OK = ("COMPLET", "COMPLET AVEC RÉSERVES")
FS_REFUSES = {"fat", "fat12", "fat16", "fat32", "vfat", "msdos"}
FS_ACCEPTES = {"ntfs", "exfat", "refs"}
# exFAT sous Windows : date de modification arrondie à la seconde paire (mesuré le 16/11/2026).
TOLERANCE_DATE_NS = {"exfat": 2_000_000_000, "fat": 2_000_000_000, "fat32": 2_000_000_000,
                     "vfat": 2_000_000_000}
SEUIL_GROS = 1024 * 1024        # chronométrage séparé des petits et des gros fichiers

ERREURS_SOURCE_MAX = 20          # erreurs de lecture d'affilée avant arrêt
PLACE_MIN = 1024 ** 3            # arrêt s'il reste moins de 1 Go sur la destination
MARGE_PLACE = 0.01               # + 1 % en plus du calcul bloc par bloc
ESSAIS_RENOMMAGE = 5
INTERVALLE_JOURNAL = 5.0
INTERVALLE_AFFICHAGE = 2.0
LISTE_MAX = 200
LONGUEUR_MAX = 32000             # chemins Windows : 32 767 unités au plus

# Remplaçables par les tests (identité des volumes, place libre, horloge, pause).
identite_volume = plan.identite_volume
disk_usage = shutil.disk_usage
horloge = time.monotonic
dormir = time.sleep


class Refus(Exception):
    """Refus avant toute écriture dans l'arbre rangé (code 1)."""


class ArretDestination(Exception):
    """Erreur côté destination : tout s'arrête (disque débranché, plein, droits…)."""


class ArretSource(Exception):
    """Trop d'erreurs de lecture d'affilée, ou disque source disparu."""


# --------------------------------------------------------------------------------------
# Lecture et validation du plan
# --------------------------------------------------------------------------------------


@dataclass
class Enreg:
    n: int            # numéro d'enregistrement : rang de la ligne de données dans le plan (1 = première)
    rel: str          # chemin source relatif (séparateur du système qui a fait le plan)
    taille: int
    mtime: int
    parts: list       # composants de la cible
    cible: str        # cible telle qu'écrite dans le plan (séparateur \)


@dataclass
class InfoPlan:
    chemin: str
    sha256: str
    statut: str
    identite: dict
    n_lignes: int = 0
    n_copier: int = 0
    volume_copier: int = 0
    total_fichiers: int = 0
    total_volume: int = 0
    non_copie: dict = field(default_factory=dict)   # (décision, détail court) -> [lignes, fichiers, octets]


def sha256_fichier(chemin: str) -> str:
    h = hashlib.sha256()
    with open(chemin, "rb") as f:
        while True:
            b = f.read(BLOC)
            if not b:
                return h.hexdigest()
            h.update(b)


def _entier(texte: str, quoi: str, ligne: int, minimum: int | None = 0) -> int:
    if not re.fullmatch(r"-?[0-9]+", texte):
        raise Refus(f"Plan : ligne {ligne}, {quoi} invalide ({texte!r}).")
    v = int(texte)
    if minimum is not None and v < minimum:
        raise Refus(f"Plan : ligne {ligne}, {quoi} négatif ({v}).")
    return v


def _source_relative(row: list, ligne: int) -> str:
    rel = row[0]
    if row[1]:
        try:
            rel = bytes.fromhex(row[1]).decode("utf-8", "surrogatepass")
        except ValueError:
            raise Refus(f"Plan : ligne {ligne}, colonne « Source exacte (hex) » illisible.") from None
        if plan.encodable(rel):
            raise Refus(f"Plan : ligne {ligne}, colonne hex remplie pour un nom encodable.")
        if sur(rel) != row[0]:
            raise Refus(f"Plan : ligne {ligne}, colonne hex incohérente avec la colonne Source.")
    if not rel or os.path.isabs(rel) or (os.name == "nt" and os.path.splitdrive(rel)[0]):
        raise Refus(f"Plan : ligne {ligne}, source vide ou absolue.")
    if any(c in ("", ".", "..") for c in rel.split(os.sep)):
        raise Refus(f"Plan : ligne {ligne}, source avec un composant vide, « . » ou « .. ».")
    return rel


def _cible(cible: str, ligne: int) -> list:
    parts = cible.split(plan.SEP_CIBLE)
    for c in parts:
        if not c or plan.assainir(c) != (c, False):
            raise Refus(f"Plan : ligne {ligne}, cible avec un nom invalide sous Windows "
                        f"({sur(c)!r}) : refusée.")
    tete = parts[0].casefold()
    if tete == DOSSIER_ETAT.casefold() or re.fullmatch(r"_trisa~[0-9]+", tete):
        raise Refus(f"Plan : ligne {ligne}, cible dans {DOSSIER_ETAT}\\ : refusée.")
    if plan.longueur16(cible) > LONGUEUR_MAX - 300:
        raise Refus(f"Plan : ligne {ligne}, cible trop longue ({len(cible)} caractères).")
    return parts


def _lecteur(chemin: str):
    f = open(chemin, encoding="utf-8-sig", newline="")
    return f, csv.reader(f, delimiter=";")


def lire_plan(chemin: str) -> InfoPlan:
    """Valide tout le plan (G4). Refus au moindre doute ; rien n'est écrit."""
    try:
        sha = sha256_fichier(chemin)
        f, lecteur = _lecteur(chemin)
    except OSError as e:
        raise Refus(f"Plan illisible : {e}") from None
    fin = None
    n = 0
    somme_fichiers = somme_volume = 0
    info = InfoPlan(chemin=chemin, sha256=sha, statut="", identite={})
    cles: set = set()
    dossiers: set = set()
    try:
        with f:
            try:
                entete = next(lecteur)
            except StopIteration:
                raise Refus("Plan vide.") from None
            if entete != plan.ENTETE_CSV:
                raise Refus("Plan : en-tête inattendu (ce n'est pas un plan de plan.py ≥ 1.3).")
            for row in lecteur:
                ligne = lecteur.line_num
                if fin is not None:
                    raise Refus(f"Plan : ligne {ligne} après la ligne de contrôle : refusé.")
                if len(row) != len(plan.ENTETE_CSV):
                    raise Refus(f"Plan : ligne {ligne}, {len(row)} champs au lieu de "
                                f"{len(plan.ENTETE_CSV)}.")
                if row[0] == plan.LIGNE_FIN and row[1] == "FIN":
                    fin = row
                    continue
                n += 1
                decision = row[6]
                if decision not in DECISIONS:
                    raise Refus(f"Plan : ligne {ligne}, décision inconnue ({decision!r}).")
                taille = _entier(row[2], "taille", ligne)
                fichiers = _entier(row[9], "nombre de fichiers", ligne)
                somme_fichiers += fichiers
                somme_volume += taille
                if decision == "copier":
                    if fichiers != 1:
                        raise Refus(f"Plan : ligne {ligne}, une ligne « copier » vaut 1 fichier.")
                    _entier(row[3], "date", ligne, minimum=None)
                    _source_relative(row, ligne)
                    if not row[8]:
                        raise Refus(f"Plan : ligne {ligne}, ligne « copier » sans cible.")
                    parts = _cible(row[8], ligne)
                    k = plan.cle(row[8])
                    if k in cles:
                        raise Refus(f"Plan : ligne {ligne}, cible en double : {sur(row[8])}.")
                    cles.add(k)
                    for i in range(1, len(parts)):
                        dossiers.add(plan.cle(plan.SEP_CIBLE.join(parts[:i])))
                    info.n_copier += 1
                    info.volume_copier += taille
                else:
                    if row[8]:
                        raise Refus(f"Plan : ligne {ligne}, cible remplie pour « {decision} ».")
                    detail = row[7].split(" :")[0] if row[7] else ""
                    v = info.non_copie.setdefault((decision, detail), [0, 0, 0])
                    v[0] += 1
                    v[1] += fichiers
                    v[2] += taille
    except (UnicodeDecodeError, csv.Error) as e:
        raise Refus(f"Plan illisible (encodage ou CSV) : {e}") from None
    if fin is None:
        raise Refus("Plan sans ligne de contrôle « # FIN DU PLAN » : tronqué, refusé.")
    if cles & dossiers:
        raise Refus("Plan : une cible est aussi le dossier d'une autre cible : refusé.")
    info.statut = fin[6]
    if info.statut not in STATUTS_PLAN_OK:
        raise Refus(f"Plan {info.statut or 'sans statut'} : seul un plan COMPLET (ou COMPLET AVEC "
                    "RÉSERVES) peut être copié.")
    try:
        info.total_volume = int(fin[2])
        info.total_fichiers = int(fin[9])
    except ValueError:
        raise Refus("Plan : totaux de la ligne de contrôle illisibles.") from None
    if info.total_volume != somme_volume or info.total_fichiers != somme_fichiers:
        raise Refus("Plan : les totaux de la ligne de contrôle ne correspondent pas aux lignes.")
    try:
        ident = json.loads(fin[5]) if fin[5] else {}
    except ValueError:
        ident = {}
    if not isinstance(ident, dict) or not ident.get("serie") or "erreur" in ident:
        raise Refus("Plan sans identité du disque (plan.py antérieur à 1.4, ou disque non identifié "
                    "au moment du plan) : refaire le plan avec plan.py 1.4 ou plus récent.")
    info.identite = ident
    info.n_lignes = n
    return info


def iterer_copier(chemin: str):
    """Les lignes « copier » d'un plan déjà validé par lire_plan (même empreinte)."""
    f, lecteur = _lecteur(chemin)
    with f:
        next(lecteur)
        n = 0
        for row in lecteur:
            if row[0] == plan.LIGNE_FIN and row[1] == "FIN":
                return
            n += 1
            if row[6] == "copier":
                ligne = lecteur.line_num
                yield Enreg(n, _source_relative(row, ligne), int(row[2]), int(row[3]),
                            row[8].split(plan.SEP_CIBLE), row[8])


def iterer_non_copie(chemin: str):
    """Les lignes d'un plan validé qui ne sont pas à copier (pour non_copie_*.csv)."""
    f, lecteur = _lecteur(chemin)
    with f:
        next(lecteur)
        for row in lecteur:
            if row[0] == plan.LIGNE_FIN and row[1] == "FIN":
                return
            if row[6] != "copier":
                yield row


# --------------------------------------------------------------------------------------
# Journal (ajout seul ; la dernière ligne d'un enregistrement fait foi)
# --------------------------------------------------------------------------------------


class Journal:
    def __init__(self, chemin: str, plan_sha: str, n_lignes: int):
        self.chemin = chemin
        self.plan_sha = plan_sha
        self.etats = bytearray(n_lignes + 1)
        self.empreintes = bytearray(32 * (n_lignes + 1))
        self.date_ko = bytearray(n_lignes + 1)
        self.n_lignes = n_lignes
        self.queue_abimee = False
        self.longueur_valide = 0
        self.f = None
        self._dernier_vidage = 0.0

    # ---- lecture
    def charger(self) -> None:
        if not os.path.exists(self.chemin):
            return
        with open(self.chemin, "rb") as f:
            data = f.read()
        propre = data.rstrip(b"\x00")
        if len(propre) != len(data):
            self.queue_abimee = True
        lignes = propre.split(b"\n")
        queue = lignes.pop()          # morceau après le dernier saut de ligne (vide si fichier sain)
        if queue:
            self.queue_abimee = True
        if not lignes:
            attendu = (ENTETE_JOURNAL + self.plan_sha).encode("utf-8")
            if queue and not attendu.startswith(queue):
                raise Refus(f"Journal {self.chemin} sans en-tête lisible : refusé.")
            # En-tête coupé par un arrêt brutal pendant sa première écriture : rien d'autre dedans.
            self.longueur_valide = 0
            return
        entete = lignes[0].decode("utf-8", "replace").rstrip("\r")
        if entete != ENTETE_JOURNAL + self.plan_sha:
            raise Refus(f"Journal {self.chemin} : il appartient à un autre plan : refusé.")
        self.longueur_valide = len(lignes[0]) + 1
        derniere = len(lignes) - 1
        for i in range(1, len(lignes)):
            try:
                self._appliquer(lignes[i].decode("utf-8"))
                self.longueur_valide += len(lignes[i]) + 1
            except (ValueError, UnicodeDecodeError):
                if i == derniere:
                    self.queue_abimee = True      # dernière ligne coupée par un arrêt brutal
                else:
                    raise Refus(f"Journal {self.chemin} : ligne {i + 1} invalide au milieu du "
                                "journal : refusé (ne pas le modifier à la main).") from None

    def _appliquer(self, texte: str) -> None:
        champs = texte.rstrip("\r").split(";", 6)
        if len(champs) != 7:
            raise ValueError("champs")
        etat = ETAT_DE[champs[0]] if champs[0] in ETAT_DE else None
        if etat is None:
            raise ValueError("état")
        n = int(champs[1])
        if not 1 <= n <= self.n_lignes:
            raise ValueError("numéro")
        if etat in COPIES:
            int(champs[2])
            int(champs[3])
            emp = bytes.fromhex(champs[5])
            if len(emp) != 32:
                raise ValueError("empreinte")
            self.empreintes[32 * n:32 * n + 32] = emp
            self.date_ko[n] = 1 if champs[6] == MSG_DATE else 0
        self.etats[n] = etat

    # ---- écriture
    def ouvrir(self) -> None:
        if self.queue_abimee and os.path.exists(self.chemin):
            # Queue abîmée par un arrêt brutal : on en garde une copie, puis on la retire pour que
            # les lignes suivantes ne s'écrivent pas derrière des octets invalides.
            base = os.path.splitext(self.chemin)[0]
            _copier_exclusif(self.chemin, os.path.dirname(self.chemin),
                             os.path.basename(base) + "_abime_" + _horodatage(), ".csv")
            os.truncate(self.chemin, self.longueur_valide)
        nouveau = not os.path.exists(self.chemin) or os.path.getsize(self.chemin) == 0
        besoin_saut = False
        if not nouveau:
            with open(self.chemin, "rb") as f:
                f.seek(-1, os.SEEK_END)
                besoin_saut = f.read(1) != b"\n"
        self.f = open(self.chemin, "a", encoding="utf-8", newline="\n")
        if nouveau:
            self.f.write(ENTETE_JOURNAL + self.plan_sha + "\n")
        elif besoin_saut:
            self.f.write("\n")
        self.vider(force=True)

    def ecrire(self, etat: int, n: int, taille="", mtime="", naissance="", emp: bytes = b"",
               msg: str = "") -> None:
        msg = msg.replace(";", ",").replace("\n", " ").replace("\r", " ")
        self.f.write(f"{NOM_ETAT[etat]};{n};{taille};{mtime};{naissance};{emp.hex()};{msg}\n")
        self.etats[n] = etat
        if etat in COPIES:
            self.empreintes[32 * n:32 * n + 32] = emp
            self.date_ko[n] = 1 if msg == MSG_DATE else 0
        self.vider()

    def vider(self, force: bool = False) -> None:
        if self.f is None:
            return
        maintenant = horloge()
        if force or maintenant - self._dernier_vidage >= INTERVALLE_JOURNAL:
            self.f.flush()
            if force:
                os.fsync(self.f.fileno())
            self._dernier_vidage = maintenant

    def fermer(self) -> None:
        if self.f is not None:
            try:
                self.vider(force=True)
            finally:
                self.f.close()
                self.f = None

    def etat(self, n: int) -> int:
        return self.etats[n]

    def empreinte(self, n: int) -> bytes:
        return bytes(self.empreintes[32 * n:32 * n + 32])


# --------------------------------------------------------------------------------------
# Marqueur, verrou, outils de chemin
# --------------------------------------------------------------------------------------


def dossier_etat(dest: str) -> str:
    return os.path.join(dest, DOSSIER_ETAT)


def etat_plan(dest: str, plan_sha: str) -> str:
    """Dossier d'état d'un plan dans une destination d'assemblage."""
    return os.path.join(dossier_etat(dest), PLANS, plan_sha[:16])


def lire_marqueur(dest: str, etat: str | None = None, nom: str = MARQUEUR) -> dict | None:
    chemin = os.path.join(etat or dossier_etat(dest), nom)
    if not os.path.exists(chemin):
        return None
    try:
        with open(chemin, encoding="utf-8") as f:
            m = json.load(f)
    except (OSError, ValueError) as e:
        # Coupure pendant le remplacement : le temporaire, écrit et vidé sur disque avant, fait foi.
        try:
            with open(chemin + ".tmp", encoding="utf-8") as f:
                m = json.load(f)
        except (OSError, ValueError):
            raise Refus(f"Marqueur {chemin} illisible : {e}") from None
    cle_attendue = "plan_sha256" if nom == MARQUEUR else "sha_ensemble"
    if not isinstance(m, dict) or cle_attendue not in m:
        raise Refus(f"Marqueur {chemin} invalide.")
    return m


def lire_marqueur_assemblage(dest: str) -> dict | None:
    return lire_marqueur(dest, nom=MARQUEUR_ASSEMBLAGE)


def ecrire_marqueur(dest: str, m: dict, etat: str | None = None, nom: str = MARQUEUR) -> None:
    final = os.path.join(etat or dossier_etat(dest), nom)
    temp = final + ".tmp"
    with open(temp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(m, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.flush()
        os.fsync(f.fileno())
    os.replace(temp, final)     # fichier d'état de l'outil (hors de l'arbre rangé)


class Verrou:
    """Verrou du système : libéré tout seul à la mort du processus."""

    def __init__(self, chemin: str):
        self.f = open(chemin, "a+b")
        try:
            if os.name == "nt":
                import msvcrt
                self.f.seek(0)
                msvcrt.locking(self.f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.f.close()
            raise Refus("Une autre copie ou vérification utilise déjà cette destination.") from None

    @classmethod
    def prendre(cls, chemin: str) -> "Verrou":
        try:
            return cls(chemin)
        except Refus:
            raise
        except OSError as e:
            raise Refus(f"Verrou impossible ({chemin}) : {e}") from None

    def liberer(self) -> None:
        try:
            if os.name == "nt":
                import msvcrt
                self.f.seek(0)
                msvcrt.locking(self.f.fileno(), msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
        try:
            self.f.close()
        except OSError:
            pass        # disque débranché : le système libère le verrou de toute façon


def chemin_source(source: str, rel: str) -> str:
    return chemin_long(os.path.join(source, rel))


def chemin_cible(dest: str, parts: list) -> str:
    return chemin_long(os.path.join(dest, *parts))


def renommer_sans_ecraser(temp: str, final: str) -> None:
    """FileExistsError si `final` existe déjà : jamais d'écrasement, sur aucun système."""
    for essai in range(ESSAIS_RENOMMAGE):
        try:
            if os.name == "nt":
                os.rename(temp, final)          # Windows : échoue si la cible existe
            else:
                os.link(temp, final)            # POSIX : échoue si la cible existe
                os.unlink(temp)
            return
        except FileExistsError:
            raise
        except PermissionError:
            if essai == ESSAIS_RENOMMAGE - 1:
                raise
            dormir(0.5 * (essai + 1))           # antivirus ou indexeur qui tient le fichier


def vers_rejets(chemin: str, dossier_rejets: str, n: int, horo: str) -> str:
    """Déplace (jamais ne supprime ni n'écrase) un fichier de l'arbre rangé dans rejets\\."""
    k = 0
    while True:
        k += 1
        cible = chemin_long(os.path.join(dossier_rejets, f"{n}_{horo}_{k}"))
        try:
            renommer_sans_ecraser(chemin, cible)
            return cible
        except FileExistsError:
            continue


def taille_bloc(dest: str) -> int:
    try:
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes
            point = identite_volume(dest).get("point") or os.path.splitdrive(dest)[0] + "\\"
            spc, bps, libres, total = (wintypes.DWORD(), wintypes.DWORD(), wintypes.DWORD(),
                                       wintypes.DWORD())
            if ctypes.windll.kernel32.GetDiskFreeSpaceW(ctypes.c_wchar_p(point), ctypes.byref(spc),
                                                         ctypes.byref(bps), ctypes.byref(libres),
                                                         ctypes.byref(total)):
                return max(spc.value * bps.value, 512)
            return 4096
        return max(os.statvfs(dest).f_frsize, 512)
    except (OSError, AttributeError, ValueError):
        return 4096


class AntiVeille:
    def __enter__(self):
        if os.name == "nt":
            try:
                import ctypes
                ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
            except (OSError, AttributeError):
                pass
        return self

    def __exit__(self, *exc):
        if os.name == "nt":
            try:
                import ctypes
                ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)
            except (OSError, AttributeError):
                pass
        return False


def compter_flux(chemin: str) -> list | None:
    """Flux NTFS secondaires (ADS) d'un fichier : [(nom, taille)], sans ouvrir le contenu.
    None hors Windows ou en cas d'échec."""
    if os.name != "nt":
        return None
    try:
        import ctypes
        from ctypes import wintypes

        class Donnees(ctypes.Structure):
            _fields_ = [("StreamSize", ctypes.c_longlong), ("cStreamName", ctypes.c_wchar * 296)]

        k32 = ctypes.windll.kernel32
        k32.FindFirstStreamW.restype = wintypes.HANDLE
        k32.FindFirstStreamW.argtypes = [wintypes.LPCWSTR, ctypes.c_int, ctypes.c_void_p,
                                         wintypes.DWORD]
        k32.FindNextStreamW.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
        k32.FindClose.argtypes = [wintypes.HANDLE]
        d = Donnees()
        h = k32.FindFirstStreamW(chemin, 0, ctypes.byref(d), 0)
        if h is None or h == wintypes.HANDLE(-1).value:
            return None
        flux = []
        try:
            while True:
                if d.cStreamName != "::$DATA":
                    flux.append((d.cStreamName, d.StreamSize))
                if not k32.FindNextStreamW(h, ctypes.byref(d)):
                    break
        finally:
            k32.FindClose(h)
        return flux
    except (OSError, AttributeError, ValueError):
        return None


def tolerance_date(fs: str) -> int:
    return TOLERANCE_DATE_NS.get((fs or "").lower(), 0)


def _naissance(st) -> str:
    v = getattr(st, "st_birthtime_ns", None)
    if v is None:
        b = getattr(st, "st_birthtime", None)
        v = int(b * 1e9) if b is not None else None
    return "" if v is None else str(v)


# --------------------------------------------------------------------------------------
# Source et destination
# --------------------------------------------------------------------------------------


def verifier_source(source: str, info: InfoPlan) -> tuple[str, dict]:
    source = normaliser_racine(source)
    if not os.path.isdir(source):
        raise Refus(f"Source introuvable ou pas un dossier : {source}")
    ident = identite_volume(source)
    if "erreur" in ident:
        raise Refus(f"Disque source non identifié : {ident['erreur']}")
    p = info.identite
    if p.get("sep") != os.sep:
        raise Refus("Le plan a été fait sous un autre système (séparateur de chemins différent) : "
                    "refaire le plan sur ce PC.")
    if ident["serie"] != p["serie"] or ident.get("fs", "") != p.get("fs", ""):
        raise Refus(f"Ce n'est pas le disque du plan : série {p['serie']} ({p.get('fs') or '?'}) "
                    f"attendue, série {ident['serie']} ({ident.get('fs') or '?'}) trouvée.")
    if os.path.normcase(ident["dans_volume"]) != os.path.normcase(p.get("dans_volume", "")):
        raise Refus(f"Ce n'est pas la racine du plan : le plan porte sur « {sur(p.get('dans_volume', ''))} » "
                    f"du disque, la source donnée est « {sur(ident['dans_volume'])} ».")
    return source, ident


def source_conforme(chemin: str, e: Enreg):
    """(conforme, stat direct, via_scandir). Compare taille et date au plan ; en cas d'écart de
    date seulement, compare aussi la valeur vue par scandir dans le dossier parent (celle qu'a lue
    plan.py). OSError propagée."""
    st = os.stat(chemin, follow_symlinks=False)
    if not stat.S_ISREG(st.st_mode):
        return False, st, False
    if st.st_size == e.taille and st.st_mtime_ns == e.mtime:
        return True, st, False
    if st.st_size == e.taille:
        parent, nom = os.path.split(chemin)
        try:
            with os.scandir(parent) as it:
                for d in it:
                    if d.name == nom:
                        sd = d.stat(follow_symlinks=False)
                        if sd.st_size == e.taille and sd.st_mtime_ns == e.mtime:
                            return True, st, True
                        break
        except OSError:
            pass
    return False, st, False


def _fs_refuse(fs: str) -> bool:
    """Destination acceptée : NTFS, exFAT ou ReFS sous Windows ; tout sauf FAT ailleurs (tests)."""
    fs = (fs or "").lower()
    if os.name == "nt":
        return fs not in FS_ACCEPTES
    return fs in FS_REFUSES


# --------------------------------------------------------------------------------------
# Rapports
# --------------------------------------------------------------------------------------


def _horodatage() -> str:
    return _dt.datetime.now().strftime("%Y%m%d_%H%M%S")


def _ecrire_exclusif(dossier: str, base: str, ext: str, texte: str) -> str:
    """Écrit un fichier sous un nom libre (création exclusive) : jamais d'écrasement."""
    os.makedirs(dossier, exist_ok=True)
    n = 0
    while True:
        chemin = os.path.join(dossier, f"{base}{'' if n == 0 else f'_{n}'}{ext}")
        try:
            with open(chemin, "x", encoding="utf-8", newline="\n") as f:
                f.write(texte)
            return chemin
        except FileExistsError:
            n += 1


def _copier_exclusif(src: str, dossier: str, base: str, ext: str) -> str:
    os.makedirs(dossier, exist_ok=True)
    n = 0
    while True:
        chemin = os.path.join(dossier, f"{base}{'' if n == 0 else f'_{n}'}{ext}")
        try:
            with open(src, "rb") as fi, open(chemin, "xb") as fo:
                shutil.copyfileobj(fi, fo, BLOC)
            return chemin
        except FileExistsError:
            n += 1


def _md(t: str) -> str:
    return scan._md(t)


def _bloc_volume(titre: str, ident: dict) -> str:
    if not ident:
        return ""
    return (f"- {titre} : `{_md(ident.get('racine', ''))}` — série {ident.get('serie', '?')}, "
            f"{ident.get('fs') or 'système de fichiers inconnu'}"
            + (f", « {_md(ident['nom'])} »" if ident.get("nom") else "")
            + (", **lecture seule**" if ident.get("lecture_seule") else "") + "\n")


def _section_non_copie(info: InfoPlan) -> str:
    lignes = ["## Ce qui n'a PAS été copié, par décision du plan\n\n"]
    if not info.non_copie:
        lignes.append("Rien : toutes les lignes du plan sont à copier.\n\n")
    else:
        lignes.append("| Décision | Détail | Lignes | Fichiers | Volume |\n|---|---|---:|---:|---:|\n")
        for (dec, det), (nl, nf, vol) in sorted(info.non_copie.items()):
            lignes.append(f"| {dec} | {_md(det) or '—'} | {nombre(nl)} | {nombre(nf)} | "
                          f"{taille_lisible(vol)} |\n")
        lignes.append("\nLe détail ligne par ligne est dans `non_copie_*.csv`. Les liens et "
                      "jonctions, absents du plan, sont comptés dans la section 7 du rapport du plan. "
                      "Les dossiers vides ne sont pas recréés (inventaire : `dossiers_*.csv` du scan).\n\n")
    return "".join(lignes)


def _liste(titre: str, elements: list, total: int | None = None) -> str:
    if not elements and not total:
        return ""
    total = len(elements) if total is None else total
    s = [f"## {titre} ({nombre(total)})\n\n"]
    for x in elements[:LISTE_MAX]:
        s.append(f"- {x}\n")
    if total > LISTE_MAX:
        s.append(f"- … et {nombre(total - LISTE_MAX)} autres (voir les fichiers CSV)\n")
    s.append("\n")
    return "".join(s)


def ecrire_non_copie(info: InfoPlan, sortie: str, horo: str, en_plus: list) -> str:
    """CSV : les lignes du plan non copiées par décision, puis les fichiers non copiés pour une
    autre raison (échec, écart, exception)."""
    os.makedirs(sortie, exist_ok=True)
    n = 0
    while True:
        chemin = os.path.join(sortie, f"non_copie_{horo}{'' if n == 0 else f'_{n}'}.csv")
        try:
            f = open(chemin, "x", encoding="utf-8-sig", newline="")
            break
        except FileExistsError:
            n += 1
    with f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["Source", "Source exacte (hex)", "Décision", "Raison", "Fichiers", "Taille"])
        for row in iterer_non_copie(info.chemin):
            w.writerow([row[0], row[1], row[6], row[7], row[9], row[2]])
        for e, raison in en_plus:
            hexa = "" if plan.encodable(e.rel) else e.rel.encode("utf-8", "surrogatepass").hex()
            w.writerow([sur(e.rel), hexa, "copier", raison, 1, e.taille])
    return chemin


# --------------------------------------------------------------------------------------
# Exceptions (fichiers que l'on renonce à copier, nommément)
# --------------------------------------------------------------------------------------


def lire_exceptions(chemin: str | None) -> dict:
    """Chemins sources relatifs que l'on renonce à copier, nommément (comparaison exacte, aux
    séparateurs et à la forme Unicode près, mais pas à la casse)."""
    if not chemin:
        return {}
    try:
        lignes = plan.lire_exceptions(chemin)
    except (OSError, UnicodeDecodeError) as e:
        raise Refus(f"Fichier d'exceptions illisible : {e}") from None
    return {_cle_rel(l): l for l in lignes}


def _cle_rel(rel: str) -> str:
    return unicodedata.normalize("NFC", rel.replace("\\", "/").strip("/"))


# --------------------------------------------------------------------------------------
# Contrôle à blanc
# --------------------------------------------------------------------------------------


@dataclass
class Controle:
    verifies: int = 0
    volume: int = 0
    par_scandir: int = 0
    absents: list = field(default_factory=list)
    ecarts: list = field(default_factory=list)
    illisibles: list = field(default_factory=list)
    flux: dict = field(default_factory=dict)        # nom -> [nombre, octets]
    flux_fichiers: int = 0
    flux_echecs: int = 0
    duree: float = 0.0


def controler_sources(source: str, info: InfoPlan, afficher, avec_flux: bool = True) -> Controle:
    c = Controle()
    debut = derniere = horloge()
    for e in iterer_copier(info.chemin):
        p = chemin_source(source, e.rel)
        try:
            ok, st, via = source_conforme(p, e)
        except FileNotFoundError:
            c.absents.append(e)
            continue
        except OSError as ex:
            c.illisibles.append((e, str(ex)))
            continue
        if not ok:
            c.ecarts.append((e, st))
            continue
        c.verifies += 1
        c.volume += e.taille
        c.par_scandir += via
        if avec_flux and os.name == "nt":
            flux = compter_flux(p)
            if flux is None:
                c.flux_echecs += 1
            elif flux:
                c.flux_fichiers += 1
                for nom, taille in flux:
                    v = c.flux.setdefault(nom, [0, 0])
                    v[0] += 1
                    v[1] += taille
        if afficher and horloge() - derniere >= INTERVALLE_AFFICHAGE:
            derniere = horloge()
            journal_cmd.progression(afficher, f"  contrôle : {nombre(c.verifies)} / "
                                              f"{nombre(info.n_copier)} fichiers")
    c.duree = horloge() - debut
    return c


def _texte_controle(c: Controle, info: InfoPlan) -> str:
    s = [f"- Fichiers à copier : {nombre(info.n_copier)} ({taille_lisible(info.volume_copier)})\n",
         f"- Conformes au plan : {nombre(c.verifies)} ({taille_lisible(c.volume)})"
         + (f", dont {nombre(c.par_scandir)} par la valeur du dossier" if c.par_scandir else "") + "\n",
         f"- Absents : {nombre(len(c.absents))} ; changés depuis le plan : {nombre(len(c.ecarts))} ; "
         f"illisibles : {nombre(len(c.illisibles))}\n"]
    if os.name == "nt":
        s.append(f"- Flux NTFS secondaires (ADS) : {nombre(c.flux_fichiers)} fichiers en portent"
                 + (f" ; {nombre(c.flux_echecs)} fichiers non examinés" if c.flux_echecs else "") + "\n")
    s.append(f"- Durée du contrôle : {int(c.duree)} s\n\n")
    if c.flux:
        s.append("| Flux secondaire (non copié) | Fichiers | Volume |\n|---|---:|---:|\n")
        for nom, (nb, vol) in sorted(c.flux.items(), key=lambda x: -x[1][0])[:50]:
            s.append(f"| `{_md(nom)}` | {nombre(nb)} | {taille_lisible(vol)} |\n")
        s.append("\n")
    s.append(_liste("Absents", [f"`{_md(e.rel)}`" for e in c.absents]))
    s.append(_liste("Changés depuis le plan",
                    [f"`{_md(e.rel)}` — plan : {e.taille} o, {e.mtime} ns ; disque : {st.st_size} o, "
                     f"{st.st_mtime_ns} ns" for e, st in c.ecarts]))
    s.append(_liste("Illisibles", [f"`{_md(e.rel)}` — {_md(m)}" for e, m in c.illisibles]))
    return "".join(s)


def bloquants(c: Controle, excs: dict) -> list:
    """Absents, changés ou illisibles au contrôle à blanc, hors exceptions nommées."""
    tous = [e for e in c.absents] + [e for e, _ in c.ecarts] + [e for e, _ in c.illisibles]
    return [e for e in tous if _cle_rel(e.rel) not in excs]


def controler(plan_csv: str, source: str, destination: str | None, sortie: str,
              exceptions: str | None = None, afficher=print, assemblage: str | None = None) -> int:
    journal_cmd.proteger(normaliser_racine(source))
    info = lire_plan(plan_csv)
    ia = None
    if assemblage:
        ia = lire_assemblage(assemblage)
        _controler_assemblage(ia, info)
    source, ident_src = verifier_source(source, info)
    if est_dans(sortie, source):
        raise Refus("Le dossier des rapports est sur le disque source : refusé.")
    excs = lire_exceptions(exceptions)
    afficher(f"Plan valide ({info.statut}) : {nombre(info.n_copier)} fichiers à copier, "
             f"{taille_lisible(info.volume_copier)}. Contrôle de chaque fichier source (rien n'est écrit)…")
    c = controler_sources(source, info, afficher)
    place = ""
    if destination:
        destination = normaliser_racine(destination)
        cible = destination if os.path.exists(destination) else os.path.dirname(destination)
        if not os.path.isdir(cible):
            raise Refus(f"Destination envisagée introuvable : {cible} (disque débranché ou lettre "
                        "différente ?). Vérifier avec Get-Volume.")
        ident_dest = identite_volume(cible)
        bloc = taille_bloc(cible)
        besoin = sum(-(-e.taille // bloc) * bloc for e in iterer_copier(info.chemin))
        autres = ""
        if ia is not None:   # place de TOUS les plans de l'assemblage, lus sur le PC
            for chemin, sha, _i, n, v in ia.plans:
                if sha == info.sha256:
                    continue
                if not os.path.isfile(chemin) or sha256_fichier(chemin) != sha:
                    raise Refus(f"Plan de l'assemblage introuvable ou changé : {chemin}. Il faut "
                                "tous les plans pour calculer la place.")
                b_autre = sum(-(-e.taille // bloc) * bloc for e in iterer_copier(chemin))
                besoin += b_autre
                autres += (f"- Autre plan de l'assemblage : `{_md(os.path.basename(chemin))}`, "
                           f"{nombre(n)} fichiers, {taille_lisible(b_autre)} sur ce disque\n")
        usage = disk_usage(cible)
        il_faut = int(besoin * (1 + MARGE_PLACE)) + PLACE_MIN
        place = (f"\n## Destination envisagée\n\n{_bloc_volume('Destination', ident_dest)}"
                 + (f"- **Assemblage** `{ia.sha_ensemble[:16]}…` : place comptée pour les "
                    f"{len(ia.plans)} plans\n" + autres if ia is not None else "")
                 + f"- Taille du disque : {taille_lisible(usage.total)} ; blocs de {nombre(bloc)} o\n"
                 f"- Il faut {taille_lisible(il_faut)} (marge comprise), il y a {taille_lisible(usage.free)} "
                 f"de libre : **{'ça passe' if usage.free >= il_faut else 'PLACE INSUFFISANTE'}**.\n"
                 + ("- **Système de fichiers refusé** (NTFS ou exFAT attendu).\n"
                    if _fs_refuse(ident_dest.get('fs', '')) else ""))
    bl = bloquants(c, excs)
    ok = not bl
    texte = (f"# Contrôle à blanc avant copie\n\n"
             f"> **{'CONFORME' if ok else 'ÉCARTS : LA COPIE SERA REFUSÉE'}**"
             + ("" if ok else f" — {nombre(len(bl))} fichiers absents, changés ou illisibles depuis le "
                "plan. Refaire le plan, ou les accepter nommément par un fichier d'exceptions "
                "(ils ne seront pas copiés et le ménage n'y touchera jamais).")
             + f"\n\n*copie.py v{VERSION} — {_dt.datetime.now():%d/%m/%Y %H:%M}. Rien n'a été écrit "
             "sur la source ni sur la destination.*\n\n"
             f"- Plan : `{_md(info.chemin)}` — {info.statut}, sha256 `{info.sha256[:16]}…`\n"
             + _bloc_volume("Source", ident_src)
             + ("" if ident_src.get("lecture_seule") else
                "- **La source n'est pas en lecture seule** : la copie l'exigera (voir LISEZMOI, "
                "« Mettre la source en lecture seule »).\n")
             + (f"- Exceptions : {nombre(len(excs))}\n" if excs else "")
             + "\n## Résultat\n\n" + _texte_controle(c, info) + place + "\n" + _section_non_copie(info))
    chemin = _ecrire_exclusif(sortie, f"controle_{_horodatage()}", ".md", texte)
    afficher(("Conforme" if ok else "ÉCARTS") + f". Rapport : {chemin}")
    return 0 if ok else 2


# --------------------------------------------------------------------------------------
# Copie
# --------------------------------------------------------------------------------------


@dataclass
class Bilan:
    deja: int = 0
    copies: int = 0
    adoptes: int = 0
    ecartes: int = 0
    disparus: int = 0
    octets: int = 0
    dates_ko: list = field(default_factory=list)     # Enreg copiés sans leur date d'origine
    echecs: list = field(default_factory=list)       # (Enreg, raison)
    ecarts: list = field(default_factory=list)       # (Enreg, raison)
    exceptions: list = field(default_factory=list)   # Enreg
    arret: str = ""
    interrompu: bool = False
    duree: float = 0.0


class Noms:
    """Noms EXACTS présents dans les derniers dossiers vus de la destination (cache borné).

    Un nom peut « répondre » sans être le bon (nom court 8.3, table de casse du disque) : avant
    d'adopter, de déclarer « déjà copié » ou de mettre à l'écart, on exige le nom exact."""

    def __init__(self):
        self.cache: dict = {}

    def contient(self, dossier: str, nom: str) -> bool:
        s = self.cache.get(dossier)
        if s is None:
            if len(self.cache) > 64:
                self.cache.clear()
            try:
                with os.scandir(dossier) as it:
                    s = {d.name for d in it}
            except FileNotFoundError:
                s = set()
            except OSError as ex:
                raise ArretDestination(f"lecture du dossier {dossier} : {ex}") from None
            self.cache[dossier] = s
        return nom in s

    def ajouter(self, dossier: str, nom: str) -> None:
        if dossier in self.cache:
            self.cache[dossier].add(nom)

    def retirer(self, dossier: str, nom: str) -> None:
        if dossier in self.cache:
            self.cache[dossier].discard(nom)


class Copieur:
    def __init__(self, source: str, dest: str, ident_src: dict, ident_dest: dict, info: InfoPlan,
                 journal: Journal, exceptions: dict, afficher, etat: str | None = None,
                 multi: bool = False):
        self.source = source
        self.dest = dest
        self.ident_src = ident_src
        self.info = info
        self.journal = journal
        self.exceptions = exceptions
        self.exceptions_utilisees: set = set()
        self.n_exceptions: set = set()
        self.afficher = afficher
        self.etat = etat or dossier_etat(dest)
        self.multi = multi               # destination d'assemblage : jamais toucher un fichier inconnu
        self.temp = chemin_long(os.path.join(self.etat, EN_COURS, TEMPORAIRE))
        self.rejets = os.path.join(self.etat, REJETS)
        self.horo = _horodatage()
        self.tol = tolerance_date(ident_dest.get("fs", ""))
        self.noms = Noms()
        self.erreurs_source = 0
        self._erreur_ici = False
        self._copies_tentees = 0
        self.b = Bilan()
        self.suivi = None                  # (début, octets à copier, fichiers à copier)
        self.chrono_petits: dict = {}      # étape -> secondes cumulées, fichiers < 1 Mo
        self.chrono_gros: dict = {}        # idem, fichiers de 1 Mo et plus
        self.chrono = self.chrono_petits
        self.n_petits = self.n_gros = 0
        self.dossiers_faits: set = set()   # dossiers de destination déjà créés par cette exécution
        self.temp_present = True           # inconnu au départ : supprimé au premier fichier
        self.fait = 0
        self.derniere_affichage = 0.0

    # ---- outils
    def _supprimer_temp(self) -> None:
        """Supprime le temporaire à chemin fixe (seule suppression de l'outil). Réessaie si
        l'antivirus le tient encore."""
        for essai in range(ESSAIS_RENOMMAGE):
            try:
                os.remove(self.temp)
                return
            except FileNotFoundError:
                return
            except PermissionError as e:
                if essai == ESSAIS_RENOMMAGE - 1:
                    raise ArretDestination(f"impossible de supprimer le fichier temporaire : {e}") from None
                dormir(0.5 * (essai + 1))
            except OSError as e:
                raise ArretDestination(f"impossible de supprimer le fichier temporaire : {e}") from None

    def _supprimer_temp_silencieux(self) -> None:
        try:
            os.remove(self.temp)
        except OSError:
            pass

    def mettre_a_lecart(self, chemin: str, n: int) -> None:
        """Déplace (jamais ne supprime) un fichier de l'arbre rangé dans rejets\\."""
        try:
            vers_rejets(chemin, self.rejets, n, self.horo)
        except OSError as e:
            raise ArretDestination(f"impossible de mettre à l'écart {chemin} : {e}") from None
        parent, nom = os.path.split(chemin)
        self.noms.retirer(parent, nom)
        self.b.ecartes += 1
        journal_cmd.consigner(f"mis à l'écart dans rejets : {sur(chemin)}")

    def _erreur_source(self, e: Enreg, ex: Exception) -> None:
        journal_cmd.consigner(f"échec de lecture : {sur(e.rel)} — {ex}")
        self._erreur_ici = True
        self.journal.ecrire(ECHEC, e.n, msg=f"source : {ex}")
        self.b.echecs.append((e, f"lecture de la source : {ex}"))
        self.erreurs_source += 1
        ident = identite_volume(self.source)
        if ident.get("serie") != self.ident_src.get("serie"):
            raise ArretSource("le disque source ne répond plus (débranché ?)")
        if self.erreurs_source >= ERREURS_SOURCE_MAX:
            raise ArretSource(f"{ERREURS_SOURCE_MAX} erreurs de lecture d'affilée")

    def _echec_collision(self, e: Enreg, raison: str) -> None:
        journal_cmd.consigner(f"collision : {sur(e.cible)} — {raison}")
        self.journal.ecrire(ECHEC, e.n, msg=f"collision : {raison}")
        self.b.echecs.append((e, f"collision : {raison}"))

    def _hacher(self, chemin: str) -> tuple[bytes, int]:
        h = hashlib.blake2b(digest_size=32)
        n = 0
        with open(chemin, "rb") as f:
            while True:
                b = f.read(BLOC)
                if not b:
                    return h.digest(), n
                h.update(b)
                n += len(b)

    # ---- un fichier
    def traiter(self, e: Enreg) -> None:
        """Le compteur d'erreurs de lecture d'affilée repart à zéro dès qu'une ligne se termine
        sans erreur de lecture (déjà copiée, copiée, écart, collision, exception)."""
        self._erreur_ici = False
        self._traiter(e)
        if not self._erreur_ici:
            self.erreurs_source = 0

    def _traiter(self, e: Enreg) -> None:
        etat = self.journal.etat(e.n)
        if self.exceptions and etat not in COPIES:
            k = _cle_rel(e.rel)
            if k in self.exceptions:
                self.exceptions_utilisees.add(k)
                self.n_exceptions.add(e.n)
                self.b.exceptions.append(e)
                dst = chemin_cible(self.dest, e.parts)
                parent, nom = os.path.split(dst)
                if os.path.isfile(dst) and not os.path.islink(dst) and self.noms.contient(parent, nom):
                    if self.multi:   # assemblage : un fichier inconnu n'est jamais déplacé
                        journal_cmd.consigner(f"exception : fichier présent laissé en place : {sur(dst)}")
                        self.b.exceptions_presentes = getattr(self.b, "exceptions_presentes", 0) + 1
                    else:
                        self.mettre_a_lecart(dst, e.n)      # copie non prouvée : hors de l'arbre rangé
                return
        src = chemin_source(self.source, e.rel)
        dst = chemin_cible(self.dest, e.parts)
        parent, nom = os.path.split(dst)
        if etat in COPIES:
            try:
                st = os.lstat(dst)
            except FileNotFoundError:
                st = None
            except OSError as ex:
                raise ArretDestination(f"destination illisible : {ex}") from None
            if st is not None and not self.noms.contient(parent, nom):
                self._echec_collision(e, "un autre fichier répond à ce nom (nom court ou casse)")
                return
            if st is None:
                self.b.disparus += 1          # noté copié, mais absent : on recopie
            elif stat.S_ISREG(st.st_mode) and st.st_size == e.taille:
                self.b.deja += 1
                return
            elif not stat.S_ISREG(st.st_mode):
                self._echec_collision(e, "un dossier ou un lien occupe la place de la copie")
                return
            else:
                self.mettre_a_lecart(dst, e.n)
        elif os.path.lexists(dst):
            if not self.noms.contient(parent, nom):
                self._echec_collision(e, "un autre fichier répond à ce nom (nom court ou casse)")
                return
            if not os.path.isfile(dst) or os.path.islink(dst):
                self._echec_collision(e, "un dossier ou un lien occupe la place de la copie")
                return
            if self._adopter(e, src, dst):
                return
        self._copier(e, src, dst)

    def _adopter(self, e: Enreg, src: str, dst: str) -> bool:
        """Cible présente (nom exact) mais non journalisée (arrêt entre renommage et journal) :
        adoptée si son contenu est celui de la source, sinon mise à l'écart."""
        try:
            ok, st, _ = source_conforme(src, e)
            if not ok:
                self.journal.ecrire(ECART, e.n, msg="source changée depuis le plan")
                self.b.ecarts.append((e, "source changée depuis le plan"))
                return True
            emp_src, n_src = self._hacher(src)
        except OSError as ex:
            self._erreur_source(e, ex)
            return True
        try:
            emp_dst, n_dst = self._hacher(dst)
            mt = os.stat(dst).st_mtime_ns
        except OSError as ex:
            raise ArretDestination(f"lecture de {dst} : {ex}") from None
        if emp_src == emp_dst and n_src == n_dst == e.taille:
            msg = "" if abs(mt - e.mtime) <= self.tol else MSG_DATE
            self.journal.ecrire(ADOPTE, e.n, e.taille, e.mtime, _naissance(st), emp_src, msg)
            if msg:
                self.b.dates_ko.append(e)
            self.b.adoptes += 1
            return True
        if self.multi:
            # Destination d'assemblage : un fichier au contenu différent peut venir d'un autre plan.
            # Jamais déplacé : échec « collision », à regarder (l'assemblage aurait dû l'empêcher).
            self._echec_collision(e, "un fichier au contenu différent occupe déjà la cible "
                                     "(autre plan de l'assemblage ?)")
            return True
        self.mettre_a_lecart(dst, e.n)
        return False

    def _verifier_place(self, taille: int) -> None:
        self._copies_tentees += 1
        if self._copies_tentees % 200 == 1 or taille > PLACE_MIN:
            try:
                libre = disk_usage(self.dest).free
            except OSError as ex:
                raise ArretDestination(f"place libre illisible : {ex}") from None
            if libre < PLACE_MIN + taille:
                raise ArretDestination("il reste moins de 1 Go sur la destination")

    def _top(self, etape: str, t0: float) -> float:
        t = time.perf_counter()
        self.chrono[etape] = self.chrono.get(etape, 0.0) + (t - t0)
        return t

    def _copier(self, e: Enreg, src: str, dst: str) -> None:
        self.chrono = self.chrono_petits if e.taille < SEUIL_GROS else self.chrono_gros
        t = time.perf_counter()
        self._verifier_place(e.taille)
        if plan.longueur16(dst) > LONGUEUR_MAX:
            self._echec_collision(e, "chemin de destination trop long")
            return
        t = self._top("place", t)
        try:
            ok, st, _ = source_conforme(src, e)
        except OSError as ex:
            self._erreur_source(e, ex)
            return
        t = self._top("contrôle de la source", t)
        if not ok:
            self.journal.ecrire(ECART, e.n, msg="source changée depuis le plan")
            self.b.ecarts.append((e, "source changée depuis le plan"))
            return
        try:
            fi = open(src, "rb")          # la source d'abord : pas de dossier vide créé pour rien
            t = self._top("ouverture de la source", t)
        except OSError as ex:
            self._erreur_source(e, ex)
            return
        h = hashlib.blake2b(digest_size=32)
        lu = 0
        erreur_source = None
        try:
            with fi:
                parent = os.path.dirname(dst)
                try:
                    if parent not in self.dossiers_faits:
                        os.makedirs(parent, exist_ok=True)
                        self.dossiers_faits.add(parent)
                except (FileExistsError, NotADirectoryError):
                    self._echec_collision(e, "un fichier occupe la place d'un dossier de la cible")
                    return
                except FileNotFoundError as ex:
                    if os.path.isdir(self.dest):        # Windows : fichier à la place d'un dossier
                        self._echec_collision(e, "un fichier occupe la place d'un dossier de la cible")
                        return
                    raise ArretDestination(f"création de {parent} : {ex}") from None
                except OSError as ex:
                    raise ArretDestination(f"création de {parent} : {ex}") from None
                t = self._top("dossiers", t)
                if self.temp_present:
                    self._supprimer_temp()
                    self.temp_present = False
                try:
                    try:
                        fo = open(self.temp, "xb")
                    except FileExistsError:      # temporaire inattendu : supprimé, puis un essai
                        self._supprimer_temp()
                        fo = open(self.temp, "xb")
                except OSError as ex:
                    raise ArretDestination(f"création du fichier temporaire : {ex}") from None
                self.temp_present = True
                t = self._top("création du temporaire", t)
                t_lu = t_ecrit = 0.0
                try:
                    with fo:
                        while True:
                            t1 = time.perf_counter()
                            try:
                                bloc = fi.read(BLOC)
                            except OSError as ex:
                                erreur_source = ex
                                break
                            t2 = time.perf_counter()
                            t_lu += t2 - t1
                            if not bloc:
                                break
                            h.update(bloc)
                            lu += len(bloc)
                            t3 = time.perf_counter()
                            fo.write(bloc)
                            t_ecrit += time.perf_counter() - t3
                            if self.suivi and horloge() - self.derniere_affichage >= INTERVALLE_AFFICHAGE:
                                self.derniere_affichage = horloge()
                                _progression(self.afficher, self.b, self.fait, self.info, self.suivi[0],
                                             self.suivi[1], self.suivi[2], lu)
                except OSError as ex:
                    raise ArretDestination(f"écriture : {ex}") from None
                self.chrono["lecture"] = self.chrono.get("lecture", 0.0) + t_lu
                self.chrono["écriture"] = self.chrono.get("écriture", 0.0) + t_ecrit
                t = self._top("lecture, empreinte, écriture et fermeture", t)
        except BaseException:
            self._supprimer_temp_silencieux()
            self.temp_present = False
            raise
        if erreur_source is not None:
            self._supprimer_temp()
            self.temp_present = False
            self._erreur_source(e, erreur_source)
            return
        try:
            st2 = os.stat(src, follow_symlinks=False)
            change = st2.st_size != st.st_size or st2.st_mtime_ns != st.st_mtime_ns
        except OSError:
            change = True
        t = self._top("recontrôle de la source", t)
        if change or lu != e.taille:
            self._supprimer_temp()
            self.temp_present = False
            self.journal.ecrire(ECART, e.n, msg="source modifiée pendant la copie")
            self.b.ecarts.append((e, "source modifiée pendant la copie"))
            return
        msg = ""
        try:
            os.utime(self.temp, ns=(e.mtime, e.mtime))
            # Le système de fichiers peut borner une date sans erreur (exFAT, FAT : 1980-2107) :
            # la date posée est toujours relue (vérification, pas prédiction).
            if abs(os.stat(self.temp).st_mtime_ns - e.mtime) > self.tol:
                msg = MSG_DATE
        except (OSError, OverflowError, ValueError):
            msg = MSG_DATE
        t = self._top("date", t)
        try:
            try:
                renommer_sans_ecraser(self.temp, dst)
            except (FileNotFoundError, NotADirectoryError):
                # Dossier de destination disparu depuis sa création (cache des dossiers) :
                # recréé, puis un seul nouvel essai. Temporaire disparu : arrêt (plus bas).
                parent = os.path.dirname(dst)
                if not os.path.isfile(self.temp):
                    raise
                try:
                    os.makedirs(parent, exist_ok=True)
                except (FileExistsError, NotADirectoryError):
                    self._supprimer_temp()
                    self.temp_present = False
                    self._echec_collision(e, "un fichier occupe la place d'un dossier de la cible")
                    return
                renommer_sans_ecraser(self.temp, dst)   # le dossier reste en cache
        except FileExistsError:
            self._supprimer_temp()
            self.temp_present = False
            self._echec_collision(e, "le nom est déjà pris dans la destination (casse ou nom court)")
            return
        except OSError as ex:
            self._supprimer_temp_silencieux()
            self.temp_present = False
            raise ArretDestination(f"renommage vers {dst} : {ex}") from None
        self.temp_present = False
        t = self._top("renommage", t)
        parent, nom = os.path.split(dst)
        self.noms.ajouter(parent, nom)
        self.journal.ecrire(COPIE, e.n, e.taille, e.mtime, _naissance(st), h.digest(), msg)
        self._top("journal", t)
        if msg:
            self.b.dates_ko.append(e)
        self.b.copies += 1
        self.b.octets += e.taille
        if e.taille < SEUIL_GROS:
            self.n_petits += 1
        else:
            self.n_gros += 1


ELEMENTS_ETAT_VIERGE = {EN_COURS, REJETS, VERROU, MARQUEUR + ".tmp", PLAN_COPIE + ".partiel"}


def _etat_vierge(etat: str) -> bool:
    """Vrai si _TriSauvegardes\\ ne contient que des éléments posés par un démarrage interrompu
    avant l'écriture du marqueur (dossiers de travail vides, verrou, temporaires de l'outil)."""
    try:
        for d in os.scandir(etat):
            if d.name not in ELEMENTS_ETAT_VIERGE:
                return False
            if d.name in (EN_COURS, REJETS):
                if not d.is_dir(follow_symlinks=False):
                    return False
                if [x for x in os.listdir(d.path) if x != TEMPORAIRE]:
                    return False
    except OSError:
        return False
    return True


def _preparer_destination(dest: str, source: str, info: InfoPlan,
                          ia=None) -> tuple[dict | None, dict, str, dict | None]:
    """Contrôles de la destination, sans rien écrire. Renvoie (marqueur du plan existant ou None,
    identité, dossier d'état du plan, marqueur d'assemblage existant ou None). `ia` : assemblage
    (InfoAssemblage) pour une destination qui réunit plusieurs plans (cycle 5b)."""
    if est_dans(dest, source) or est_dans(source, dest):
        raise Refus("La destination et la source se contiennent : refusé.")
    if os.path.lexists(dest) and not os.path.isdir(dest):
        raise Refus(f"La destination existe et n'est pas un dossier : {dest}")
    marqueur = m_ass = None
    etat = dossier_etat(dest) if ia is None else etat_plan(dest, info.sha256)
    if os.path.isdir(dest):
        m_ass = lire_marqueur_assemblage(dest) if os.path.isdir(dossier_etat(dest)) else None
        m_racine = lire_marqueur(dest) if os.path.isdir(dossier_etat(dest)) else None
        if ia is None and m_ass is not None:
            raise Refus("Cette destination réunit plusieurs plans (assemblage) : relancer avec "
                        "--assemblage et le fichier d'assemblage.")
        if ia is not None and m_racine is not None:
            raise Refus("Cette destination a été remplie avec un seul plan, sans assemblage : refusé. "
                        "Choisir un dossier neuf.")
        if ia is None:
            marqueur = m_racine
            if marqueur is not None:
                if marqueur.get("plan_sha256") != info.sha256:
                    raise Refus("Cette destination a été remplie avec un AUTRE plan : refusé. "
                                "Choisir un dossier neuf.")
            else:
                contenu = os.listdir(dest)
                autres = [x for x in contenu if x != DOSSIER_ETAT]
                if autres or (contenu and not _etat_vierge(dossier_etat(dest))):
                    raise Refus("La destination n'est pas vide et ne vient pas de ce plan : refusé. "
                                "Choisir un dossier neuf (ou vide).")
        elif m_ass is not None:
            if m_ass.get("sha_ensemble") != ia.sha_ensemble:
                raise Refus("Cette destination a été commencée avec un AUTRE assemblage : refusé. "
                            "Choisir un dossier neuf.")
            if os.path.isdir(etat):
                marqueur = lire_marqueur(dest, etat=etat)
                if marqueur is None and not _etat_vierge(etat):
                    raise Refus(f"Le dossier d'état de ce plan ({etat}) existe sans marqueur : refusé.")
                if marqueur is not None and marqueur.get("plan_sha256") != info.sha256:
                    raise Refus("Le dossier d'état de ce plan appartient à un AUTRE plan : refusé.")
        else:
            contenu = os.listdir(dest)
            autres = [x for x in contenu if x != DOSSIER_ETAT]
            if autres or (contenu and not _etat_vierge_assemblage(dossier_etat(dest))):
                raise Refus("La destination n'est pas vide et ne vient pas de cet assemblage : refusé. "
                            "Choisir un dossier neuf (ou vide).")
    parent = dest if os.path.isdir(dest) else os.path.dirname(dest)
    if not os.path.isdir(parent):
        raise Refus(f"Le dossier parent de la destination n'existe pas : {parent}")
    ident = identite_volume(parent)
    if "erreur" in ident:
        raise Refus(f"Disque de destination non identifié : {ident['erreur']}")
    for m in (marqueur, m_ass):
        if m is not None and ident["serie"] != m.get("destination", {}).get("serie"):
            raise Refus("Ce dossier a été commencé sur un AUTRE disque, puis copié ici : ce n'est pas "
                        "une reprise. Choisir un dossier neuf (la 2ᵉ copie se fait depuis la source).")
    return marqueur, ident, etat, m_ass


def _etat_vierge_assemblage(etat: str) -> bool:
    """Comme _etat_vierge, pour la racine d'état d'un assemblage : en plus, le dossier plans\
    (dont chaque sous-dossier est lui-même vierge) et la copie partielle de l'assemblage."""
    try:
        for d in os.scandir(etat):
            if d.name == PLANS and d.is_dir(follow_symlinks=False):
                if not all(x.is_dir(follow_symlinks=False) and _etat_vierge(x.path)
                           for x in os.scandir(d.path)):
                    return False
            elif d.name in (MARQUEUR_ASSEMBLAGE + ".tmp", ASSEMBLAGE_COPIE + ".partiel"):
                continue
            elif d.name not in ELEMENTS_ETAT_VIERGE:
                return False
            elif d.name in (EN_COURS, REJETS):
                if not d.is_dir(follow_symlinks=False) or [x for x in os.listdir(d.path)
                                                            if x != TEMPORAIRE]:
                    return False
    except OSError:
        return False
    return True


def lire_assemblage(chemin: str):
    import assembler      # import tardif : assembler.py importe copie.py
    try:
        return assembler.lire_assemblage(chemin)
    except assembler.Refus as e:
        raise Refus(str(e)) from None


def _recontroler_collisions(dest: str, info: InfoPlan, ia) -> None:
    """Double protection, sous le verrou : refait le contrôle d'assembler.py entre ce plan et les
    plans de l'assemblage déjà commencés dans la destination. Leur plan est pris dans leur copie
    locale, sinon au chemin noté dans l'assemblage, toujours à la même empreinte ; sinon refus."""
    import assembler
    racine = os.path.join(dossier_etat(dest), PLANS)
    connus = {p[1][:16]: p for p in ia.plans}
    presents = sorted(os.listdir(racine)) if os.path.isdir(racine) else []
    inconnus = [d for d in presents if d not in connus]
    if inconnus:
        raise Refus(f"Dossier d'état inconnu de l'assemblage dans {racine} : {', '.join(inconnus)} : refusé.")
    a_controler = []
    for d in presents:
        chemin_pc, sha = connus[d][0], connus[d][1]
        etat = os.path.join(racine, d)
        if sha == info.sha256 or lire_marqueur(dest, etat=etat) is None:
            continue          # ce plan, ou un plan dont le démarrage n'a rien écrit
        local = os.path.join(etat, PLAN_COPIE)
        if os.path.isfile(local) and sha256_fichier(local) == sha:
            a_controler.append(local)
        elif os.path.isfile(chemin_pc) and sha256_fichier(chemin_pc) == sha:
            a_controler.append(chemin_pc)
        else:
            raise Refus(f"Plan déjà commencé ({sha[:16]}…) introuvable : ni sa copie dans la destination "
                        f"ni {chemin_pc} n'ont la bonne empreinte. Contrôle des collisions impossible : "
                        "refusé.")
    if a_controler:
        try:
            a = assembler.assembler([info.chemin] + a_controler)
        except assembler.Refus as e:
            raise Refus(f"Contrôle des collisions avec les plans déjà copiés : {e}") from None
        if a.statut != "COMPLET":
            raise Refus("Ce plan se recouvre avec un plan déjà copié dans cette destination "
                        f"({sum(a.nb_collisions.values())} collisions) : refusé. L'assemblage a "
                        "peut-être été modifié à la main.")


def _controler_assemblage(ia, info: InfoPlan) -> None:
    if ia.statut != "COMPLET":
        raise Refus("Assemblage INCOMPLET (des plans se recouvrent) : refusé. Corriger les règles, "
                    "refaire les plans et l'assemblage.")
    shas = [p[1] for p in ia.plans]
    if info.sha256 not in shas:
        raise Refus("Ce plan ne fait pas partie de l'assemblage (son empreinte n'y figure pas) : "
                    "refusé. Refaire l'assemblage avec ce plan.")
    ident = next(p[2] for p in ia.plans if p[1] == info.sha256)
    if ident != info.identite:
        raise Refus("L'assemblage ne note pas le même disque que le plan : refusé.")


def _volume_lisible(ident: dict, chemin: str) -> str:
    try:
        total = taille_lisible(disk_usage(chemin).total)
    except OSError:
        total = "?"
    nom = f"« {ident['nom']} », " if ident.get("nom") else ""
    return f"{nom}{total}, {ident.get('fs') or '?'}, série {ident.get('serie')}"


def copier(plan_csv: str, source: str, dest: str, sortie: str, exceptions: str | None = None,
           joindre: list | None = None, accepter_source_inscriptible: bool = False,
           afficher=print, entree=input, confirmer: bool = True, assemblage: str | None = None) -> int:
    journal_cmd.proteger(normaliser_racine(source))
    info = lire_plan(plan_csv)
    ia = None
    if assemblage:
        ia = lire_assemblage(assemblage)
        _controler_assemblage(ia, info)
    source, ident_src = verifier_source(source, info)
    dest = normaliser_racine(dest)
    if est_dans(sortie, source):
        raise Refus("Le dossier des rapports est sur le disque source : refusé.")
    for j in joindre or []:
        if not os.path.isfile(j):
            raise Refus(f"Fichier à joindre introuvable : {j}")
    if not ident_src.get("lecture_seule") and not accepter_source_inscriptible:
        raise Refus("Le disque source n'est pas en lecture seule. Le passer en lecture seule avec "
                    "diskpart (voir LISEZMOI, « Mettre la source en lecture seule »), le débrancher et "
                    "le rebrancher, puis relancer. Sans cela, Windows ou l'antivirus pourraient y "
                    "écrire ou y supprimer des fichiers pendant la copie.")
    marqueur, ident_dest, etat_p, m_ass = _preparer_destination(dest, source, info, ia)
    if ia is not None and est_dans(assemblage, source):
        raise Refus("Le fichier d'assemblage est sur le disque source : refusé.")
    if ident_dest["serie"] == ident_src["serie"]:
        raise Refus("La destination est sur le même volume que la source : refusé.")
    if _fs_refuse(ident_dest.get("fs", "")):
        raise Refus(f"Système de fichiers de la destination refusé ({ident_dest.get('fs')}) : "
                    "utiliser un disque NTFS ou exFAT.")
    if marqueur is not None:
        plan_local = os.path.join(etat_p, PLAN_COPIE)
        if os.path.isfile(plan_local) and sha256_fichier(plan_local) != info.sha256:
            raise Refus(f"La copie du plan dans {DOSSIER_ETAT}\\ a changé : refusé.")
        if marqueur.get("source", {}).get("serie") != ident_src["serie"]:
            raise Refus("Cette destination a été commencée depuis un autre disque source : refusé.")
    if exceptions:
        excs = lire_exceptions(exceptions)
    else:   # en reprise, les exceptions déjà acceptées restent valables
        excs = {_cle_rel(x): x for x in (marqueur or {}).get("exceptions", [])}

    afficher(f"Plan valide ({info.statut}). Contrôle à blanc de {nombre(info.n_copier)} fichiers "
             "source avant toute écriture…")
    ctl = controler_sources(source, info, afficher, avec_flux=False)
    bl = bloquants(ctl, excs)
    if bl:
        texte = ("# Copie refusée : la source a changé depuis le plan\n\n"
                 f"*copie.py v{VERSION} — {_dt.datetime.now():%d/%m/%Y %H:%M}. Rien n'a été écrit.*\n\n"
                 + _texte_controle(ctl, info))
        chemin = _ecrire_exclusif(sortie, f"copie_{_horodatage()}_REFUS", ".md", texte)
        raise Refus(f"{len(bl)} fichiers absents, changés ou illisibles depuis le plan : rien n'a été "
                    f"écrit. Refaire le plan, ou les accepter par --exceptions. Détail : {chemin}")

    journal_chemin = os.path.join(etat_p, JOURNAL)
    apercu = Journal(journal_chemin, info.sha256, info.n_lignes)
    apercu.charger()                       # lecture seule, pour le récapitulatif
    bloc = taille_bloc(dest if os.path.isdir(dest) else os.path.dirname(dest))
    reste = [0, 0]
    deja = 0
    for e in iterer_copier(info.chemin):
        if apercu.etat(e.n) in COPIES:
            deja += 1
        elif _cle_rel(e.rel) not in excs:
            reste[0] += 1
            reste[1] += -(-e.taille // bloc) * bloc
    parent = dest if os.path.isdir(dest) else os.path.dirname(dest)
    libre = disk_usage(parent).free
    besoin = int(reste[1] * (1 + MARGE_PLACE)) + (PLACE_MIN if reste[0] else 0)
    afficher("")
    afficher("Récapitulatif :")
    afficher(f"  Plan        : {info.chemin} ({info.statut})")
    if ia is not None:
        afficher(f"  Assemblage  : {ia.chemin} ({len(ia.plans)} plans ; "
                 + ("destination déjà commencée" if m_ass else "nouvelle destination") + ")")
    afficher(f"  Source      : {source} — {_volume_lisible(ident_src, source)}"
             + (", lecture seule" if ident_src.get("lecture_seule") else ", INSCRIPTIBLE (accepté pour essai)"))
    afficher(f"  Destination : {dest} — {_volume_lisible(ident_dest, parent)}")
    afficher("                " + (f"REPRISE : {nombre(deja)} fichiers déjà copiés" if marqueur else
                                   "NOUVEAU dossier : il sera créé"))
    afficher(f"  À copier    : {nombre(reste[0])} fichier{'s' if reste[0] > 1 else ''} sur {nombre(info.n_copier)}"
             + (f" ; {nombre(len(excs))} exceptions acceptées (non copiées)" if excs else ""))
    afficher(f"  Place       : {taille_lisible(besoin)} nécessaires (blocs de {nombre(bloc)} o, marge "
             f"comprise), {taille_lisible(libre)} libres")
    if besoin > libre:
        raise Refus("Place insuffisante sur la destination : rien n'a été écrit.")
    if confirmer:
        if entree("Tapez COPIER pour lancer la copie : ").strip() != "COPIER":
            afficher("Abandon : rien n'a été écrit.")
            return 1

    # --- à partir d'ici, on écrit (dans la destination seulement)
    racine_etat = dossier_etat(dest)
    etat = etat_p
    os.makedirs(os.path.join(etat, EN_COURS), exist_ok=True)
    os.makedirs(os.path.join(etat, REJETS), exist_ok=True)
    verrou = Verrou.prendre(os.path.join(racine_etat, VERROU))
    debut = horloge()
    copieur = None
    journal = Journal(journal_chemin, info.sha256, info.n_lignes)
    try:
        if ia is not None and m_ass is None:
            autres = [x for x in os.listdir(dest) if x != DOSSIER_ETAT]
            if autres or not _etat_vierge_assemblage(racine_etat) or lire_marqueur_assemblage(dest):
                raise Refus("La destination s'est remplie entre-temps : refusé.")
            m_ass = {"version": 2, "outil": f"copie.py {VERSION}", "sha_ensemble": ia.sha_ensemble,
                     "assemblage_sha256": ia.sha256, "plans": [p[1] for p in ia.plans],
                     "destination": ident_dest,
                     "cree": _dt.datetime.now().isoformat(timespec="seconds"),
                     "derniere_verification": None, "derniere_comparaison": None}
            ecrire_marqueur(dest, m_ass, nom=MARQUEUR_ASSEMBLAGE)
        if ia is not None:
            _recontroler_collisions(dest, info, ia)     # sous le verrou
            ass_local = os.path.join(racine_etat, ASSEMBLAGE_COPIE)
            if not os.path.isfile(ass_local):
                partiel = ass_local + ".partiel"
                try:
                    os.remove(partiel)
                except FileNotFoundError:
                    pass
                with open(ia.chemin, "rb") as fi, open(partiel, "xb") as fo:
                    shutil.copyfileobj(fi, fo, BLOC)
                renommer_sans_ecraser(partiel, ass_local)
            if lire_assemblage(ass_local).sha_ensemble != ia.sha_ensemble:
                raise ArretDestination("la copie de l'assemblage dans la destination est fausse")
            m_ass["derniere_verification"] = None   # toute copie invalide la vérification d'ensemble
            m_ass["derniere_comparaison"] = None
            ecrire_marqueur(dest, m_ass, nom=MARQUEUR_ASSEMBLAGE)
        if marqueur is None:
            autres = [x for x in os.listdir(dest) if x != DOSSIER_ETAT]
            if (ia is None and (autres or not _etat_vierge(etat))) or \
                    (ia is not None and (not _etat_vierge(etat) or lire_marqueur(dest, etat=etat))):
                raise Refus("La destination s'est remplie entre-temps : refusé.")
            marqueur = {"version": 1, "outil": f"copie.py {VERSION}", "plan_sha256": info.sha256,
                        "plan_statut": info.statut, "plan_identite": info.identite,
                        "source": ident_src, "destination": ident_dest,
                        "cree": _dt.datetime.now().isoformat(timespec="seconds"),
                        "derniere_verification": None}
            if ia is not None:
                marqueur["assemblage"] = ia.sha_ensemble
            ecrire_marqueur(dest, marqueur, etat=etat)   # tout de suite : une reprise la reconnaîtra
        plan_local = os.path.join(etat, PLAN_COPIE)
        if not os.path.isfile(plan_local):
            partiel = plan_local + ".partiel"
            try:
                os.remove(partiel)
            except FileNotFoundError:
                pass
            with open(info.chemin, "rb") as fi, open(partiel, "xb") as fo:
                shutil.copyfileobj(fi, fo, BLOC)
            if sha256_fichier(partiel) != info.sha256:
                raise ArretDestination("la copie du plan dans la destination est fausse")
            renommer_sans_ecraser(partiel, plan_local)
            md_plan = os.path.splitext(info.chemin)[0] + ".md"
            if os.path.isfile(md_plan):
                _copier_exclusif(md_plan, etat, "plan", ".md")
        if sha256_fichier(plan_local) != info.sha256:
            raise ArretDestination("la copie du plan dans la destination a changé")
        marqueur["derniere_verification"] = None    # toute copie invalide la vérification précédente
        marqueur["derniere_comparaison"] = None
        marqueur["derniere_copie"] = _dt.datetime.now().isoformat(timespec="seconds")
        marqueur["exceptions"] = sorted(excs.values())
        if accepter_source_inscriptible and not ident_src.get("lecture_seule"):
            marqueur["source_inscriptible_acceptee"] = True
        ecrire_marqueur(dest, marqueur, etat=etat)
        for j in joindre or []:
            pieces = os.path.join(racine_etat, PIECES)
            sha_j = sha256_fichier(j)
            deja = os.path.isdir(pieces) and any(
                sha256_fichier(os.path.join(pieces, x)) == sha_j for x in os.listdir(pieces)
                if os.path.isfile(os.path.join(pieces, x)))
            if not deja:
                base, ext = os.path.splitext(os.path.basename(j))
                _copier_exclusif(j, pieces, base, ext)
        info_local = InfoPlan(**{**info.__dict__, "chemin": plan_local})
        journal.charger()                  # relu sous verrou : c'est lui qui fait foi
        journal.ouvrir()
        copieur = Copieur(source, dest, ident_src, ident_dest, info_local, journal, excs, afficher,
                          etat=etat, multi=ia is not None)
        copieur._supprimer_temp()
        copieur.temp_present = False
        fait = 0
        copieur.suivi = (debut, reste[1], reste[0])
        copieur.derniere_affichage = horloge()
        with AntiVeille():
            for e in iterer_copier(plan_local):
                copieur.fait = fait
                copieur.traiter(e)
                fait += 1
                if horloge() - copieur.derniere_affichage >= INTERVALLE_AFFICHAGE:
                    copieur.derniere_affichage = horloge()
                    _progression(afficher, copieur.b, fait, info, debut, reste[1], reste[0])
    except (ArretDestination, ArretSource, OSError) as ex:
        cote = "source" if isinstance(ex, ArretSource) else "destination"
        journal_cmd.consigner(f"arrêt ({cote}) : {ex}")
        journal_cmd.trace(ex)
        if copieur is None:
            raise Refus(f"Arrêt avant la première copie ({cote}) : {ex}") from None
        copieur.b.arret = f"{cote} : {ex}"
    except KeyboardInterrupt:
        if copieur is None:
            raise
        copieur.b.interrompu = True
    finally:
        try:
            if copieur:
                copieur._supprimer_temp_silencieux()
            try:
                journal.fermer()
            except OSError as ex:
                if copieur and not copieur.b.arret:
                    copieur.b.arret = f"destination : journal non vidé ({ex})"
        finally:
            verrou.liberer()
    copieur.b.duree = horloge() - debut
    # Le rapport relit le plan : celui du PC (même empreinte), pas la copie sur une destination
    # qui a pu être débranchée.
    info_rapport = info
    try:
        if sha256_fichier(info.chemin) != info.sha256:
            info_rapport = copieur.info
    except OSError:
        info_rapport = copieur.info
    return _rapport_copie(info_rapport, copieur, ident_src, ident_dest, dest, sortie, afficher, excs)


def _progression(afficher, b: Bilan, fait: int, info: InfoPlan, debut: float, a_copier: int,
                 a_traiter: int = 0, en_cours: int = 0) -> None:
    """Progression : fichiers et octets ; temps restant estimé sur les DEUX (beaucoup de petits
    fichiers coûtent cher même s'ils pèsent peu)."""
    ecoule = max(horloge() - debut, 1e-6)
    octets = b.octets + en_cours
    debit = octets / ecoule
    a_traiter = a_traiter or info.n_copier
    faits = b.copies + b.adoptes
    reste = ""
    if a_copier > 0 and a_traiter > 0 and ecoule > 10:
        p = 0.5 * min(octets / a_copier, 1) + 0.5 * min(faits / a_traiter, 1)
        if 0.01 < p < 1:
            s = int(ecoule * (1 - p) / p)
            reste = f", reste environ {s // 3600} h {s % 3600 // 60:02d} min"
    encours = f" (fichier en cours : {taille_lisible(en_cours)})" if en_cours else ""
    journal_cmd.progression(afficher, f"  {nombre(fait)} / {nombre(info.n_copier)} fichiers — "
                            f"{taille_lisible(octets)} copiés cette fois{encours} "
                            f"({nombre(int(faits / ecoule))} fichiers/s, {taille_lisible(int(debit))}/s{reste})")


def _tableau_chrono(titre: str, chrono: dict, n: int) -> str:
    if not chrono or not n:
        return ""
    total = sum(v for k, v in chrono.items() if k not in ("lecture", "écriture"))
    lignes = [f"### {titre}\n\n",
              f"{nombre(n)} fichiers, {total:.1f} s au total, soit {1000 * total / n:.1f} ms par fichier "
              f"({n / total if total else 0:.0f} fichiers/s).\n\n",
              "| Étape | Total | Par fichier | Part |\n|---|---:|---:|---:|\n"]
    for k, v in sorted(chrono.items(), key=lambda x: -x[1]):
        part = f"{100 * v / total:.0f} %" if total and k not in ("lecture", "écriture") else "(inclus)"
        lignes.append(f"| {k} | {v:.1f} s | {1000 * v / n:.2f} ms | {part} |\n")
    lignes.append("\n")
    journal_cmd.consigner(f"Temps par étape, {titre.lower()} ({n} fichiers) : " + " ; ".join(
        f"{k} {1000 * v / n:.2f} ms" for k, v in sorted(chrono.items(), key=lambda x: -x[1])))
    return "".join(lignes)


def _section_chrono(copieur: Copieur) -> str:
    """Temps passé par étape (mesure de performance), aussi noté dans le journal."""
    texte = (_tableau_chrono("Petits fichiers (moins de 1 Mo)", copieur.chrono_petits, copieur.n_petits)
             + _tableau_chrono("Gros fichiers (1 Mo et plus)", copieur.chrono_gros, copieur.n_gros))
    return "## Temps par étape (fichiers copiés cette fois)\n\n" + texte if texte else ""


def _rapport_copie(info, copieur: Copieur, ident_src, ident_dest, dest, sortie, afficher, excs) -> int:
    b = copieur.b
    j = copieur.journal
    pas_traites = 0
    echoues = []                     # états échec, écart ou écarté (non recopié)
    for e in iterer_copier(info.chemin):
        st = j.etat(e.n)
        if st in COPIES or e.n in copieur.n_exceptions:
            continue
        if st == 0:
            pas_traites += 1
        else:
            echoues.append(e)
    termine = not echoues and pas_traites == 0 and not b.arret and not b.interrompu
    sans_effet = [v for k, v in excs.items() if k not in copieur.exceptions_utilisees]
    commande = f'python trisauvegardes.py verifier "{dest}" --apres-ejection'
    if b.interrompu:
        titre = "INTERROMPUE (Ctrl+C) — relancer la même commande pour reprendre"
    elif b.arret:
        titre = f"ARRÊTÉE — {b.arret}. Relancer la même commande une fois le problème réglé"
    elif termine:
        titre = ("COPIE TERMINÉE — À VÉRIFIER : éjecter le disque de destination, le rebrancher, "
                 f"puis lancer : {commande}")
    else:
        titre = (f"INCOMPLÈTE — {nombre(len(echoues))} fichiers en échec ou en écart"
                 + (f", {nombre(pas_traites)} pas encore traités" if pas_traites else "")
                 + " ; relancer pour réessayer, ou les accepter nommément par --exceptions")
    horo = copieur.horo
    en_plus = [(e, "échec ou écart (voir journal)") for e in echoues]
    en_plus += [(e, "exception acceptée (ménage interdit)") for e in b.exceptions]
    nc = ecrire_non_copie(info, sortie, horo, en_plus)
    try:
        copie_journal = _copier_exclusif(j.chemin, sortie, f"journal_copie_{horo}", ".csv")
    except OSError as ex:
        copie_journal = f"(copie impossible : {ex})"
    texte = (f"# Copie selon le plan\n\n> **{titre}**\n\n"
             f"*copie.py v{VERSION} — {_dt.datetime.now():%d/%m/%Y %H:%M}, durée {int(b.duree)} s"
             + (f", {taille_lisible(int(b.octets / b.duree))}/s" if b.duree > 0 and b.octets else "")
             + ". La source n'a été qu'ouverte en lecture.*\n\n"
             f"- Plan : `{_md(info.chemin)}` — {info.statut}, sha256 `{info.sha256[:16]}…`\n"
             + _bloc_volume("Volume source", ident_src) + _bloc_volume("Volume de destination", ident_dest)
             + f"- Dossier de destination : `{_md(dest)}`\n\n## Bilan\n\n"
             f"- Fichiers du plan à copier : {nombre(info.n_copier)} ({taille_lisible(info.volume_copier)})\n"
             f"- Déjà copiés (reprise) : {nombre(b.deja)}\n"
             f"- Copiés cette fois : {nombre(b.copies)} ({taille_lisible(b.octets)})\n"
             f"- Adoptés sous preuve (copie présente mais non journalisée) : {nombre(b.adoptes)}\n"
             f"- Mis à l'écart dans `{DOSSIER_ETAT}\\{REJETS}\\` (jamais supprimés) : {nombre(b.ecartes)}\n"
             f"- Notés copiés mais absents, recopie tentée : {nombre(b.disparus)}\n"
             f"- Copiés sans leur date d'origine (la vraie date reste dans le plan) : {nombre(len(b.dates_ko))}\n"
             f"- Exceptions acceptées (non copiées, ménage interdit) : {nombre(len(b.exceptions))}\n"
             f"- **En échec ou en écart : {nombre(len(echoues))}**"
             + (f" ; pas encore traités : {nombre(pas_traites)}" if pas_traites else "") + "\n"
             + ("- Fin de journal abîmée (arrêt brutal précédent) : copiée à part puis retirée ; la "
                "reprise l'a couverte.\n" if j.queue_abimee else "")
             + f"\nCopie du journal sur ce PC : `{_md(copie_journal)}`. Liste de ce qui n'est pas copié : "
             f"`{_md(nc)}`.\n\n"
             + _liste("Échecs de cette exécution", [f"`{_md(e.rel)}` — {_md(r)}" for e, r in b.echecs])
             + _liste("Écarts de cette exécution (source changée)", [f"`{_md(e.rel)}` — {_md(r)}" for e, r in b.ecarts])
             + _liste("Ménage interdit (non copiés : échecs, écarts, exceptions)",
                      [f"`{_md(e.rel)}`" for e in echoues + b.exceptions])
             + _liste("Copiés sans leur date d'origine", [f"`{_md(e.rel)}`" for e in b.dates_ko])
             + _liste("Exceptions sans effet", [f"`{_md(x)}`" for x in sans_effet])
             + _section_chrono(copieur)
             + _section_non_copie(info))
    chemin = _ecrire_exclusif(sortie, f"copie_{horo}", ".md", texte)
    afficher("")
    afficher(titre)
    afficher(f"Rapport : {chemin}")
    if b.interrompu:
        return 130
    return 2


# --------------------------------------------------------------------------------------
# Vérification
# --------------------------------------------------------------------------------------


def _parcourir_fichiers(racine: str, exclure_premier: str):
    """Tous les fichiers sous `racine` (chemins relatifs, séparateur \\), sauf le dossier d'état."""
    pile = [("", chemin_long(racine))]
    while pile:
        rel, chemin = pile.pop()
        with os.scandir(chemin) as it:
            for d in it:
                r = d.name if not rel else rel + plan.SEP_CIBLE + d.name
                if not rel and d.name.casefold() == exclure_premier.casefold():
                    continue
                if d.is_dir(follow_symlinks=False):
                    pile.append((r, os.path.join(chemin, d.name)))
                else:
                    yield r


def verifier(dest: str, sortie: str, apres_ejection: bool = False, comparer: str | None = None,
             exceptions: str | None = None, afficher=print) -> int:
    dest = normaliser_racine(dest)
    journal_cmd.proteger(None)
    if os.path.isdir(dossier_etat(dest)) and lire_marqueur_assemblage(dest) is not None:
        return _verifier_assemblage(dest, sortie, apres_ejection, comparer, exceptions, afficher)
    marqueur = lire_marqueur(dest)
    if marqueur is None:
        raise Refus(f"{dest} n'est pas une destination de copie.py (pas de marqueur).")
    ident_dest = identite_volume(dest)
    if ident_dest.get("serie") != marqueur.get("destination", {}).get("serie"):
        raise Refus("Ce dossier a été copié depuis un autre disque (numéro de série différent de celui "
                    "de sa création) : ce n'est pas une copie faite par copie.py ici.")
    etat = dossier_etat(dest)
    plan_local = os.path.join(etat, PLAN_COPIE)
    if not os.path.isfile(plan_local) or sha256_fichier(plan_local) != marqueur["plan_sha256"]:
        raise Refus(f"La copie du plan dans {DOSSIER_ETAT}\\ manque ou a changé : refusé.")
    info = lire_plan(plan_local)
    if exceptions:
        excs = lire_exceptions(exceptions)
    else:
        excs = {_cle_rel(x): x for x in marqueur.get("exceptions", [])}
    # Tolérance de date : celle du système de fichiers noté à la création (pas celui détecté ce jour).
    tol = tolerance_date(marqueur.get("destination", {}).get("fs", ""))
    verrou = Verrou.prendre(os.path.join(etat, VERROU))
    try:
        marqueur["derniere_verification"] = {"statut": "EN COURS",
                                             "date": _dt.datetime.now().isoformat(timespec="seconds")}
        marqueur["derniere_comparaison"] = None
        ecrire_marqueur(dest, marqueur)
        return _verifier_sous_verrou(dest, etat, plan_local, marqueur, info, excs, ident_dest, tol,
                                     apres_ejection, comparer, sortie, afficher)
    finally:
        verrou.liberer()


TENU = object()   # verrou de l'autre destination déjà pris par l'appelant
ORDRE_GRAVITE = ["INTERROMPUE", "ARRÊTÉE", "INCOMPLÈTE", "VÉRIFIÉE (CACHE POSSIBLE)",
                 "COMPLET AVEC RÉSERVES", "COMPLET"]


def _verifier_assemblage(dest, sortie, apres_ejection, comparer, exceptions, afficher) -> int:
    """Destination d'un assemblage (cycle 5b) : chaque plan est vérifié comme une destination
    simple, dans son dossier d'état ; les fichiers en trop sont cherchés une fois, avec les cibles
    de tous les plans. COMPLET seulement si TOUS les plans sont copiés et vérifiés."""
    if exceptions:
        raise Refus("Destination d'assemblage : les exceptions sont celles notées à la copie de "
                    "chaque plan ; --exceptions n'est pas accepté ici.")
    m_ass = lire_marqueur_assemblage(dest)
    ident_dest = identite_volume(dest)
    if ident_dest.get("serie") != m_ass.get("destination", {}).get("serie"):
        raise Refus("Ce dossier a été copié depuis un autre disque (numéro de série différent de celui "
                    "de sa création) : ce n'est pas une copie faite par copie.py ici.")
    racine_etat = dossier_etat(dest)
    ass_local = os.path.join(racine_etat, ASSEMBLAGE_COPIE)
    if not os.path.isfile(ass_local):
        raise Refus(f"La copie de l'assemblage dans {DOSSIER_ETAT}\\ manque : refusé.")
    ia = lire_assemblage(ass_local)
    if (ia.sha_ensemble != m_ass["sha_ensemble"] or [p[1] for p in ia.plans] != m_ass.get("plans")
            or ia.sha256 != m_ass.get("assemblage_sha256") or ia.statut != "COMPLET"):
        raise Refus(f"La copie de l'assemblage dans {DOSSIER_ETAT}\\ a changé : refusé.")
    m_autre = autre_etat_racine = None
    if comparer:
        comparer = normaliser_racine(comparer)
        m_autre = (lire_marqueur_assemblage(comparer) if os.path.isdir(dossier_etat(comparer))
                   else None)
        autre_etat_racine = dossier_etat(comparer)
    tol = tolerance_date(m_ass.get("destination", {}).get("fs", ""))
    verrou = Verrou.prendre(os.path.join(racine_etat, VERROU))
    verrou_autre = None
    if comparer and m_autre is not None:
        try:   # tenu pendant TOUTE la comparaison : l'autre destination ne change pas entre deux plans
            verrou_autre = Verrou.prendre(os.path.join(autre_etat_racine, VERROU))
        except BaseException:
            verrou.liberer()
            raise
    statuts, finals, codes = {}, {}, {}
    en_trop, trop_incomplet = [], ""
    horo = _horodatage()
    interrompu = False
    arret = ""
    try:
        m_ass["derniere_verification"] = {"statut": "EN COURS",
                                          "date": _dt.datetime.now().isoformat(timespec="seconds")}
        m_ass["derniere_comparaison"] = None
        ecrire_marqueur(dest, m_ass, nom=MARQUEUR_ASSEMBLAGE)
        cles: set = set()
        for k, (chemin, sha, _ident, n, _v) in enumerate(ia.plans, start=1):
            etat = etat_plan(dest, sha)
            marqueur = lire_marqueur(dest, etat=etat) if os.path.isdir(etat) else None
            afficher(f"Plan {k}/{len(ia.plans)} (`{sha[:16]}…`, {os.path.basename(chemin)}) :")
            if marqueur is None:
                statuts[sha] = finals[sha] = "NON COPIÉ"
                afficher("  NON COPIÉ")
                continue
            if marqueur.get("plan_sha256") != sha or marqueur.get("assemblage") != ia.sha_ensemble:
                raise Refus(f"Le dossier d'état {etat} ne correspond pas à ce plan ou à cet "
                            "assemblage : refusé.")
            plan_local = os.path.join(etat, PLAN_COPIE)
            if not os.path.isfile(plan_local) or sha256_fichier(plan_local) != sha:
                raise Refus(f"La copie du plan {sha[:16]}… dans {DOSSIER_ETAT}\\ manque ou a changé : "
                            "refusé.")
            info = lire_plan(plan_local)
            for e in iterer_copier(plan_local):
                cles.add(plan.cle(e.cible))
            excs = {_cle_rel(x): x for x in marqueur.get("exceptions", [])}
            marqueur["derniere_verification"] = {"statut": "EN COURS",
                                                 "date": _dt.datetime.now().isoformat(timespec="seconds")}
            marqueur["derniere_comparaison"] = None
            ecrire_marqueur(dest, marqueur, etat=etat)
            c_etat = os.path.join(autre_etat_racine, PLANS, sha[:16]) if comparer else None
            c_verrou = TENU if comparer else None
            avec_comparaison = comparer if (m_autre is not None
                                            and m_autre.get("sha_ensemble") == ia.sha_ensemble) else None
            code = _verifier_sous_verrou(dest, etat, plan_local, marqueur, info, excs, ident_dest, tol,
                                         apres_ejection, avec_comparaison, sortie, afficher,
                                         en_trop_par_appelant=True, comparer_etat=c_etat,
                                         comparer_verrou=c_verrou)
            codes[sha] = code
            try:
                m = lire_marqueur(dest, etat=etat)
            except (Refus, OSError):
                m = None
            if m is None:            # destination débranchée en route
                statuts[sha] = finals[sha] = "ARRÊTÉE"
                arret = "la destination ne répond plus"
                break
            statuts[sha] = (m.get("derniere_verification") or {}).get("statut", "?")
            finals[sha] = (m.get("derniere_comparaison") or {}).get("statut", statuts[sha])
            if code == 130:
                interrompu = True
                break
            if statuts[sha] == "ARRÊTÉE":
                arret = "un plan s'est arrêté (destination ou journal)"
                break
        if not interrompu and not arret:
            try:
                for r in _parcourir_fichiers(dest, DOSSIER_ETAT):
                    if plan.cle(r) not in cles:
                        en_trop.append(r)
            except OSError as ex:
                trop_incomplet = f"liste des fichiers en trop incomplète : {ex}"
    except KeyboardInterrupt:
        interrompu = True
    finally:
        try:
            statut = _statut_ensemble(statuts, ia, interrompu)
            if arret and not interrompu:
                statut = "ARRÊTÉE"
            final = statut
            raisons = []
            if comparer and not interrompu:
                if m_autre is None:
                    raisons.append("l'autre dossier n'est pas une destination d'assemblage")
                elif m_autre.get("sha_ensemble") != ia.sha_ensemble:
                    raisons.append("l'autre destination vient d'un autre assemblage")
                if not statut.startswith("COMPLET"):
                    raisons.append("cette destination n'est pas COMPLÈTE")
                if any(not str(finals.get(p[1], "")).startswith("PROUVÉE") for p in ia.plans):
                    raisons.append("au moins un plan n'est pas PROUVÉ")
                if raisons:
                    final = "NON PROUVÉE"
                else:
                    final = ("PROUVÉE AVEC RÉSERVES" if any("RÉSERVES" in finals[p[1]] for p in ia.plans)
                             else "PROUVÉE")
            m_ass["derniere_verification"] = {
                "date": _dt.datetime.now().isoformat(timespec="seconds"), "statut": statut,
                "apres_ejection": apres_ejection, "plans": statuts, "en_trop": len(en_trop)}
            if comparer and not interrompu:
                m_ass["derniere_comparaison"] = {"date": m_ass["derniere_verification"]["date"],
                                                 "statut": final, "autre": os.path.abspath(comparer)}
            try:
                ecrire_marqueur(dest, m_ass, nom=MARQUEUR_ASSEMBLAGE)
            except OSError as ex:     # destination débranchée : le rapport sur le PC est écrit quand même
                arret = arret or f"marqueur d'ensemble non écrit : {ex}"
                statut = final = "ARRÊTÉE"
        finally:
            verrou.liberer()
            if verrou_autre is not None:
                verrou_autre.liberer()
    if en_trop:
        try:
            _ecrire_exclusif(racine_etat, f"verification_ensemble_{horo}", ".csv",
                             "Type;Chemin;Détail\n" + "".join(
                                 f"en trop;{sur(r)};présent mais absent des plans (non supprimé)\n"
                                 for r in en_trop))
        except OSError:
            pass
    lignes = "".join(f"| `{sha[:16]}…` | {_md(os.path.basename(ch))} | {statuts.get(sha, '—')} | "
                     f"{finals.get(sha, '—') if comparer else '—'} |\n" for ch, sha, *_ in ia.plans)
    texte = (f"# Vérification d'une destination d'assemblage\n\n> **{final}**"
             + (f" — {_md(arret)}" if arret else "") + "\n\n"
             f"*copie.py v{VERSION} — {_dt.datetime.now():%d/%m/%Y %H:%M}.*\n\n"
             f"- Destination : `{_md(dest)}`\n" + _bloc_volume("Volume", ident_dest)
             + f"- Assemblage : `{ia.sha_ensemble[:16]}…`, {len(ia.plans)} plans\n"
             f"- Disque éjecté puis rebranché avant la vérification : **{'oui' if apres_ejection else 'NON'}**\n\n"
             "## Plans\n\n| Plan | Fichier | Vérification | Comparaison |\n|---|---|---|---|\n" + lignes
             + "\nChaque plan a son propre rapport `verification_*.md` (copies fausses, absentes…).\n\n"
             + (f"## Comparaison avec `{_md(comparer)}`\n\n" + ("".join(f"- {r}\n" for r in raisons)
                                                              or "Tous les plans sont PROUVÉS.\n") + "\n"
                if comparer and not interrompu else "")
             + f"## Fichiers en trop\n\n{nombre(len(en_trop))} (absents de tous les plans, non supprimés)"
             + (f" — {trop_incomplet}" if trop_incomplet else "") + "\n\n"
             + _liste("En trop", [f"`{_md(r)}`" for r in en_trop]))
    chemin = _ecrire_exclusif(sortie, f"verification_ensemble_{horo}", ".md", texte)
    afficher(f"ENSEMBLE : {final}")
    afficher(f"Rapport d'ensemble : {chemin}")
    if interrompu:
        return 130
    if comparer:
        return 0 if final.startswith("PROUVÉE") else 2
    return 0 if statut.startswith("COMPLET") else 2


def _statut_ensemble(statuts: dict, ia, interrompu: bool) -> str:
    if interrompu:
        return "INTERROMPUE"
    pire = len(ORDRE_GRAVITE) - 1
    for p in ia.plans:
        st = statuts.get(p[1])
        if st is None or st == "NON COPIÉ":
            pire = min(pire, ORDRE_GRAVITE.index("INCOMPLÈTE"))
        else:
            pire = min(pire, ORDRE_GRAVITE.index(st) if st in ORDRE_GRAVITE else 0)
    return ORDRE_GRAVITE[pire]


def _verifier_sous_verrou(dest, etat, plan_local, marqueur, info, excs, ident_dest, tol,
                          apres_ejection, comparer, sortie, afficher, en_trop_par_appelant=False,
                          comparer_etat=None, comparer_verrou=None) -> int:
    """Vérifie un plan. `en_trop_par_appelant` : destination d'assemblage, les fichiers en trop
    sont cherchés une seule fois par l'appelant (avec les cibles de tous les plans)."""
    journal = Journal(os.path.join(etat, JOURNAL), info.sha256, info.n_lignes)
    horo = _horodatage()
    ok = 0
    octets = 0
    faux, absentes, manquants, exc_ut, dates = [], [], [], [], []
    en_trop = []
    cles = set()
    noms = Noms()
    debut = derniere = horloge()
    interrompu = False
    arret = ""
    trop_incomplet = ""
    serie = marqueur.get("destination", {}).get("serie")

    def volume_present() -> bool:
        return identite_volume(dest).get("serie") == serie and os.path.isdir(dest)

    dates_avant = 0
    try:
        os.makedirs(os.path.join(etat, REJETS), exist_ok=True)
        journal.charger()
        journal.ouvrir()
        with AntiVeille():
            for e in iterer_copier(plan_local):
                if not en_trop_par_appelant:
                    cles.add(plan.cle(e.cible))
                if journal.etat(e.n) not in COPIES:
                    if _cle_rel(e.rel) in excs:
                        exc_ut.append(e)
                    else:
                        manquants.append(e)
                    continue
                dst = chemin_cible(dest, e.parts)
                parent, nom = os.path.split(dst)
                probleme = ""
                date_seule = False
                dossier_illisible = False
                try:
                    try:
                        present = noms.contient(parent, nom)
                    except ArretDestination as ex:
                        dossier_illisible = True
                        raise PermissionError(str(ex)) from None   # traité plus bas
                    if not present:
                        raise FileNotFoundError(nom)
                    st = os.lstat(dst)
                    if not stat.S_ISREG(st.st_mode):
                        probleme = "pas un fichier"
                    else:
                        h = hashlib.blake2b(digest_size=32)
                        n = 0
                        with open(dst, "rb") as f:
                            while True:
                                b = f.read(BLOC)
                                if not b:
                                    break
                                h.update(b)
                                n += len(b)
                        if n != e.taille:
                            probleme = f"taille {n} au lieu de {e.taille}"
                        elif h.digest() != journal.empreinte(e.n):
                            probleme = "contenu différent de l'original (empreinte)"
                        elif not journal.date_ko[e.n] and abs(st.st_mtime_ns - e.mtime) > tol:
                            date_seule = True
                except FileNotFoundError:
                    if not volume_present():
                        raise ArretDestination("le disque ou le dossier de destination ne répond plus") from None
                    probleme = "absente"
                except OSError as ex:
                    if not volume_present():
                        raise ArretDestination(f"le disque ne répond plus ({ex})") from None
                    probleme = f"illisible : {ex}"
                if date_seule:
                    # Contenu prouvé identique : seule la date diffère. On le note, sans écarter.
                    journal.ecrire(journal.etat(e.n), e.n, e.taille, e.mtime, "",
                                   journal.empreinte(e.n), MSG_DATE)
                    dates.append(e)
                    ok += 1
                    octets += e.taille
                elif probleme == "absente":
                    journal.ecrire(ECARTE, e.n, msg="vérification : absente")
                    absentes.append(e)
                elif probleme == "pas un fichier":
                    journal.ecrire(ECARTE, e.n, msg="vérification : pas un fichier")
                    faux.append((e, probleme))
                elif dossier_illisible:
                    faux.append((e, probleme))          # dossier illisible : rien ne peut être déplacé
                elif probleme:
                    try:
                        vers_rejets(dst, os.path.join(etat, REJETS), e.n, horo)
                        noms.retirer(parent, nom)
                    except OSError as ex:
                        raise ArretDestination(f"mise à l'écart de {dst} : {ex}") from None
                    journal.ecrire(ECARTE, e.n, msg=f"vérification : {probleme}")
                    faux.append((e, probleme))
                else:
                    ok += 1
                    octets += e.taille
                    dates_avant += journal.date_ko[e.n]
                if horloge() - derniere >= INTERVALLE_AFFICHAGE:
                    derniere = horloge()
                    journal_cmd.progression(afficher, f"  vérifiés : {nombre(ok + len(faux))} / "
                                            f"{nombre(info.n_copier)} — {taille_lisible(octets)}")
            if not en_trop_par_appelant:
                try:
                    for r in _parcourir_fichiers(dest, DOSSIER_ETAT):
                        if plan.cle(r) not in cles:
                            en_trop.append(r)
                except OSError as ex:
                    trop_incomplet = f"liste des fichiers en trop incomplète : {ex}"
    except KeyboardInterrupt:
        interrompu = True
    except ArretDestination as ex:
        arret = str(ex)
    except OSError as ex:
        arret = f"destination : {ex}"
    finally:
        try:
            journal.fermer()
        except OSError as ex:
            arret = arret or f"journal non vidé : {ex}"
    duree = horloge() - debut
    complet = not interrompu and not arret and not faux and not absentes and not manquants
    if interrompu:
        statut = "INTERROMPUE"
    elif arret:
        statut = "ARRÊTÉE"
    elif not complet:
        statut = "INCOMPLÈTE"
    elif not apres_ejection:
        statut = "VÉRIFIÉE (CACHE POSSIBLE)"
    else:
        statut = "COMPLET AVEC RÉSERVES" if exc_ut or info.statut != "COMPLET" else "COMPLET"
    journal_octets = None
    try:
        journal_octets = os.path.getsize(journal.chemin)
    except OSError:
        pass
    verif = {"date": _dt.datetime.now().isoformat(timespec="seconds"), "statut": statut,
             "ok": ok, "faux": len(faux), "absentes": len(absentes), "manquants": len(manquants),
             "exceptions": len(exc_ut), "dates_non_conservees": len(dates), "en_trop": len(en_trop),
             "apres_ejection": apres_ejection, "journal_octets": journal_octets}
    marqueur["derniere_verification"] = verif

    try:
        ecrire_marqueur(dest, marqueur, etat=etat)   # la vérification est acquise, quoi qu'il arrive
    except OSError as ex:
        arret = arret or f"marqueur non écrit : {ex}"
    texte_comparaison = ""
    statut_final = statut
    comparaison_interrompue = False
    if comparer and not interrompu and not arret:
        try:
            r, texte_comparaison, statut_final = _comparer(dest, marqueur, info, journal, comparer,
                                                          statut, afficher, etat=etat,
                                                          etat_autre=comparer_etat,
                                                          verrou_autre=comparer_verrou)
        except KeyboardInterrupt:
            comparaison_interrompue = True
            statut_final = "COMPARAISON INTERROMPUE"
            texte_comparaison = "\n## Comparaison\n\n**Interrompue** : relancer la vérification avec --comparer.\n"
        except (Refus, ArretDestination, OSError) as ex:
            statut_final = "NON PROUVÉE"
            texte_comparaison = f"\n## Comparaison\n\n**NON PROUVÉE** : {_md(str(ex))}\n"
        if not comparaison_interrompue:
            marqueur["derniere_comparaison"] = {"date": verif["date"], "statut": statut_final,
                                                "autre": os.path.abspath(comparer)}
            try:
                ecrire_marqueur(dest, marqueur, etat=etat)
            except OSError as ex:
                arret = arret or f"marqueur non écrit : {ex}"
    if faux or absentes or manquants or en_trop or dates:
        lignes = ["Type;Chemin;Détail"]
        lignes += [f"faux;{sur(e.cible)};{p}" for e, p in faux]
        lignes += [f"absente;{sur(e.cible)};recopiée au prochain « copier »" for e in absentes]
        lignes += [f"manquant;{sur(e.cible)};non copié" for e in manquants]
        lignes += [f"date;{sur(e.cible)};contenu identique, date d'origine non conservée" for e in dates]
        lignes += [f"en trop;{sur(r)};présent mais absent du plan (non supprimé)" for r in en_trop]
        try:
            _ecrire_exclusif(etat, f"verification_{horo}", ".csv", "\n".join(lignes) + "\n")
        except OSError:
            pass
    texte = (f"# Vérification de la copie\n\n> **{statut_final}**"
             + (f" — {arret}" if arret else "") + "\n\n"
             f"*copie.py v{VERSION} — {_dt.datetime.now():%d/%m/%Y %H:%M}, durée {int(duree)} s.*\n\n"
             f"- Destination : `{_md(dest)}`\n" + _bloc_volume("Volume", ident_dest)
             + (f"- Plan de l'assemblage `{marqueur.get('assemblage', '')[:16]}…` : les fichiers en "
                "trop sont cherchés dans le rapport d'ensemble\n" if en_trop_par_appelant else "")
             + f"- Plan : sha256 `{info.sha256[:16]}…`, {info.statut}\n"
             f"- Disque éjecté puis rebranché avant la vérification : **{'oui' if apres_ejection else 'NON'}**"
             + ("" if apres_ejection else " (le PC a pu relire sa mémoire et non le disque)") + "\n\n"
             f"## Bilan\n\n- Copies identiques à l'original : {nombre(ok)} ({taille_lisible(octets)})\n"
             f"- dont contenu identique mais date d'origine non conservée : {nombre(len(dates) + dates_avant)}"
             f" (dont {nombre(len(dates))} relevées cette fois)\n"
             f"- Copies fausses ou illisibles, mises à l'écart dans `{DOSSIER_ETAT}\\{REJETS}\\` : "
             f"{nombre(len(faux))}\n"
             f"- Copies absentes : {nombre(len(absentes))}\n"
             f"- Non copiés : {nombre(len(manquants))} ; exceptions acceptées (ménage interdit) : "
             f"{nombre(len(exc_ut))}\n"
             f"- Fichiers en trop (absents du plan, non supprimés) : {nombre(len(en_trop))}"
             + (f" — {trop_incomplet}" if trop_incomplet else "") + "\n\n"
             + ("Les fichiers faux ou absents seront recopiés depuis la source au prochain « copier ». "
                f"Le contenu de `{DOSSIER_ETAT}\\{REJETS}\\` n'est fait que de copies : les originaux "
                "sont sur la source.\n\n" if faux or absentes else "")
             + _liste("Copies fausses ou illisibles", [f"`{_md(e.cible)}` — {_md(p)}" for e, p in faux])
             + _liste("Copies absentes", [f"`{_md(e.cible)}`" for e in absentes])
             + _liste("Non copiés", [f"`{_md(e.cible)}`" for e in manquants])
             + _liste("Exceptions (ménage interdit)", [f"`{_md(e.rel)}`" for e in exc_ut])
             + _liste("Date d'origine non conservée", [f"`{_md(e.cible)}`" for e in dates])
             + _liste("En trop", [f"`{_md(r)}`" for r in en_trop])
             + texte_comparaison)
    chemin = _ecrire_exclusif(sortie, f"verification_{horo}", ".md", texte)
    afficher(statut_final)
    afficher(f"Rapport : {chemin}")
    if interrompu or comparaison_interrompue:
        return 130
    if arret:
        return 2
    if comparer:
        return 0 if statut_final.startswith("PROUVÉE") else 2
    return 0 if statut.startswith("COMPLET") else 2


def _comparer(dest, marqueur, info, journal, autre, statut, afficher, etat=None, etat_autre=None,
              verrou_autre=None) -> tuple[bool, str, str]:
    """PROUVÉE : deux destinations copiées chacune depuis la source, vérifiées après éjection,
    même empreinte pour chaque fichier, et l'autre destination encore là (nom exact, taille, date)."""
    autre = normaliser_racine(autre)
    raisons = []
    etat = etat or dossier_etat(dest)
    etat_autre = etat_autre or dossier_etat(autre)
    m2 = lire_marqueur(autre, etat=etat_autre) if os.path.isdir(etat_autre) else None
    if m2 is None:
        t = f"\n## Comparaison\n\n**NON PROUVÉE** : `{_md(autre)}` n'est pas une destination de copie.py.\n"
        return False, t, "NON PROUVÉE"
    discordants, disparues = [], []
    v2 = {}
    try:
        verrou2 = (None if verrou_autre is TENU
                   else Verrou.prendre(verrou_autre or os.path.join(etat_autre, VERROU)))
    except Refus as ex:
        t = f"\n## Comparaison\n\n**NON PROUVÉE** : {_md(str(ex))}\n"
        return False, t, "NON PROUVÉE"
    try:
        ident2 = identite_volume(autre)
        if m2.get("plan_sha256") != info.sha256:
            raisons.append("l'autre destination vient d'un autre plan")
        if ident2.get("serie") != m2.get("destination", {}).get("serie"):
            raisons.append("l'autre dossier a été copié depuis un autre disque (ce n'est pas une copie "
                           "faite par copie.py depuis la source)")
        if m2.get("destination", {}).get("serie") == marqueur.get("destination", {}).get("serie"):
            raisons.append("les deux destinations sont sur le même disque")
        if m2.get("source", {}).get("serie") != marqueur.get("source", {}).get("serie"):
            raisons.append("les deux destinations ne viennent pas du même disque source")
        v2 = m2.get("derniere_verification") or {}
        j2_chemin = os.path.join(etat_autre, JOURNAL)
        if not str(v2.get("statut", "")).startswith("COMPLET"):
            raisons.append("l'autre destination n'a pas de vérification COMPLÈTE après éjection")
        elif not os.path.exists(j2_chemin) or v2.get("journal_octets") != os.path.getsize(j2_chemin):
            raisons.append("l'autre destination a été modifiée depuis sa vérification")
        if not statut.startswith("COMPLET"):
            raisons.append("cette destination n'est pas vérifiée COMPLÈTE après éjection")
        if not raisons:
            j2 = Journal(j2_chemin, info.sha256, info.n_lignes)
            j2.charger()
            tol2 = tolerance_date(m2.get("destination", {}).get("fs", ""))
            noms = Noms()
            afficher("  comparaison : contrôle de la présence de chaque fichier de l'autre destination…")
            for e in iterer_copier(os.path.join(etat, PLAN_COPIE)):
                a, b = journal.etat(e.n), j2.etat(e.n)
                if (a in COPIES) != (b in COPIES):
                    discordants.append(e)
                    continue
                if a not in COPIES:
                    continue
                if journal.empreinte(e.n) != j2.empreinte(e.n):
                    discordants.append(e)
                    continue
                d2 = chemin_cible(autre, e.parts)
                parent, nom = os.path.split(d2)
                try:
                    st = os.lstat(d2) if noms.contient(parent, nom) else None
                except (OSError, ArretDestination):
                    st = None
                if (st is None or not stat.S_ISREG(st.st_mode) or st.st_size != e.taille
                        or (not j2.date_ko[e.n] and abs(st.st_mtime_ns - e.mtime) > tol2)):
                    disparues.append(e)
            if discordants:
                raisons.append(f"{len(discordants)} fichiers n'ont pas la même empreinte ou ne sont "
                               "copiés que d'un côté")
            if disparues:
                raisons.append(f"{len(disparues)} fichiers de l'autre destination ont disparu ou changé "
                               "depuis sa vérification")
    finally:
        if verrou2 is not None:
            verrou2.liberer()
    reserves = (not raisons) and ("RÉSERVES" in statut or "RÉSERVES" in str(v2.get("statut", ""))
                                  or bool(marqueur.get("exceptions")) or bool(m2.get("exceptions")))
    final = ("PROUVÉE AVEC RÉSERVES" if reserves else "PROUVÉE") if not raisons else "NON PROUVÉE"
    texte = (f"\n## Comparaison avec `{_md(autre)}`\n\n"
             + (f"**{final}** : les deux destinations, copiées chacune depuis la source et vérifiées "
                "après éjection, ont la même empreinte pour chaque fichier, et l'autre est toujours "
                "en place." + (" Des fichiers n'ont pas été copiés (exceptions) : le ménage ne doit "
                               "pas y toucher." if reserves else "") + "\n"
                if not raisons else "**NON PROUVÉE** :\n\n" + "".join(f"- {r}\n" for r in raisons))
             + _liste("Discordances", [f"`{_md(e.cible)}`" for e in discordants])
             + _liste("Disparues ou changées dans l'autre destination", [f"`{_md(e.cible)}`" for e in disparues]))
    return not raisons, texte, final


# --------------------------------------------------------------------------------------
# Interface
# --------------------------------------------------------------------------------------


def _ou_journal() -> None:
    c = journal_cmd.chemin()
    if c:
        print(f"Détail dans le journal : {c}", file=sys.stderr)


def _sortie_defaut() -> str:
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "rapports")


def _python_accepte() -> str | None:
    if sys.platform in ("cygwin", "msys") or (os.name == "nt" and os.sep != "\\"):
        return ("Ce Python (MSYS ou Cygwin) n'a pas le comportement de Windows pour les fichiers : "
                "lancer le Python Windows (python.org), depuis PowerShell de préférence.")
    return None


def assistant(entree=input, afficher=print) -> int:
    if entree is input and not sys.stdin.isatty():
        afficher("Attention : ce terminal ne transmet peut-être pas bien les accents (bash MSYS2). "
                 "Préférer PowerShell, et relire les chemins dans le récapitulatif avant de confirmer.")
    afficher("Copie vérifiée — que voulez-vous faire ?")
    afficher("  1. Contrôler un plan avant copie (n'écrit rien)")
    afficher("  2. Copier selon un plan")
    afficher("  3. Vérifier une copie (et la comparer à une autre)")
    choix = entree("Votre choix : ").strip()
    if choix not in ("1", "2", "3"):
        afficher("Choix inconnu.")
        return 1
    return assistant_etape(int(choix), entree=entree, afficher=afficher)


def assistant_etape(etape: int, entree=input, afficher=print) -> int:
    """1 = contrôler, 2 = copier, 3 = vérifier : pose les questions puis lance la commande."""
    choix = str(etape)
    if choix == "1":
        argv = ["controler", entree("Plan (fichier CSV) : ").strip().strip('"'),
                entree("Disque source (ex. D:\\) : ").strip().strip('"')]
        d = entree("Destination envisagée (pour le calcul de place) [aucune] : ").strip().strip('"')
        if d:
            argv.append(d)
            a = entree("Fichier d'assemblage (plusieurs disques, une destination) [aucun] : "
                       ).strip().strip('"')
            if a:
                argv += ["--assemblage", a]
    elif choix == "2":
        argv = ["copier", entree("Plan (fichier CSV) : ").strip().strip('"'),
                entree("Disque source (ex. D:\\) : ").strip().strip('"'),
                entree("Dossier de destination (ex. G:\\Sauvegarde rangée) : ").strip().strip('"')]
        a = entree("Fichier d'assemblage (plusieurs disques, une destination) [aucun] : "
                   ).strip().strip('"')
        if a:
            argv += ["--assemblage", a]
        x = entree("Fichier d'exceptions [aucun] : ").strip().strip('"')
        if x:
            argv += ["--exceptions", x]
        j = entree("Fichier dossiers_*.csv du scan à joindre (inventaire des dossiers) [aucun] : "
                   ).strip().strip('"')
        if j:
            argv += ["--joindre", j]
    elif choix == "3":
        argv = ["verifier", entree("Dossier de destination à vérifier : ").strip().strip('"')]
        if entree("Le disque a-t-il été éjecté puis rebranché depuis la dernière copie ? (o/n) : "
                  ).strip().lower() == "o":
            argv.append("--apres-ejection")
        c = entree("Comparer à une autre destination déjà vérifiée [non] : ").strip().strip('"')
        if c:
            argv += ["--comparer", c]
    else:
        afficher("Choix inconnu.")
        return 1
    return main(argv, entree=entree)


def main(argv=None, entree=input) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    probleme = _python_accepte()
    if probleme:
        print(probleme, file=sys.stderr)
        return 1
    scan._configurer_console()
    if not argv:
        try:
            return assistant(entree=entree)
        except EOFError:
            print("Saisie interrompue : rien n'a été fait.", file=sys.stderr)
            return 1
    p = argparse.ArgumentParser(prog="copie.py", description="Copie vérifiée d'un plan de rangement.")
    p.add_argument("--version", action="version", version=f"copie.py {VERSION}")
    sp = p.add_subparsers(dest="commande", required=True)
    pc = sp.add_parser("controler", help="contrôle à blanc (n'écrit rien sauf le rapport)")
    pc.add_argument("plan")
    pc.add_argument("source")
    pc.add_argument("destination", nargs="?")
    pc.add_argument("--sortie", default=_sortie_defaut())
    pc.add_argument("--exceptions")
    pc.add_argument("--assemblage", help="assemblage (assembler.py) : place comptée pour tous ses plans")
    pk = sp.add_parser("copier", help="copie vers la destination")
    pk.add_argument("plan")
    pk.add_argument("source")
    pk.add_argument("destination")
    pk.add_argument("--sortie", default=_sortie_defaut())
    pk.add_argument("--exceptions")
    pk.add_argument("--joindre", nargs="*", default=[])
    pk.add_argument("--assemblage", help="assemblage (assembler.py) : plusieurs plans, une destination")
    pk.add_argument("--accepter-source-inscriptible", action="store_true",
                    help="essais seulement : accepte une source qui n'est pas en lecture seule")
    pv = sp.add_parser("verifier", help="relit chaque copie et la compare à l'original")
    pv.add_argument("destination")
    pv.add_argument("--sortie", default=_sortie_defaut())
    pv.add_argument("--apres-ejection", action="store_true")
    pv.add_argument("--comparer")
    pv.add_argument("--exceptions")
    try:
        a = p.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code == 0 else 1
    try:
        if a.commande == "controler":
            return controler(a.plan, a.source, a.destination, os.path.abspath(a.sortie),
                             exceptions=a.exceptions, assemblage=a.assemblage)
        if a.commande == "copier":
            return copier(a.plan, a.source, a.destination, os.path.abspath(a.sortie),
                          exceptions=a.exceptions, joindre=a.joindre,
                          accepter_source_inscriptible=a.accepter_source_inscriptible, entree=entree,
                          assemblage=a.assemblage)
        return verifier(a.destination, os.path.abspath(a.sortie), apres_ejection=a.apres_ejection,
                        comparer=a.comparer, exceptions=a.exceptions)
    except Refus as e:
        print(f"Refus : {e}", file=sys.stderr)
        _ou_journal()
        return 1
    except KeyboardInterrupt:
        print("Interrompu. Relancer la même commande pour reprendre.", file=sys.stderr)
        return 130
    except OSError as e:
        import traceback
        ou = traceback.extract_tb(e.__traceback__)
        lieu = next((f"{os.path.basename(f.filename)}, ligne {f.lineno}" for f in reversed(ou)
                     if os.path.basename(f.filename) in ("copie.py", "plan.py", "scan.py")), "?")
        print(f"Erreur : {e} ({lieu})", file=sys.stderr)
        journal_cmd.trace(e)
        _ou_journal()
        return 1


if __name__ == "__main__":
    sys.exit(journal_cmd.executer("copie_" + (sys.argv[1] if len(sys.argv) > 1 else "assistant"), main))
