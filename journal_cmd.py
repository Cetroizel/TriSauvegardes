"""TriSauvegardes — journal_cmd.py : un journal par commande, pour toujours pouvoir comprendre.

Chaque commande lancée depuis la ligne de commande (trisauvegardes.py, scan.py, plan.py, copie.py)
écrit `journaux\\AAAA-MM-JJ_HHMMSS_<commande>.log` à côté de l'outil :
- la commande, les réponses données aux assistants, la copie horodatée de l'écran (les lignes de
  PROGRESSION, marquées comme telles par les outils, n'y figurent qu'à leur dernier état, avec un
  point d'étape par minute ; toutes les autres lignes sont gardées) ;
- les incidents notés par les outils ;
- l'issue et, sur une erreur inattendue, la trace Python complète (aussi à l'écran si le journal
  est désactivé).

Lecture seule du disque analysé : le journal est DÉSACTIVÉ si son dossier se trouve sous un chemin
donné sur la ligne de commande, sous une racine déclarée par un outil (`proteger`), ou sous une
réponse d'assistant qui désigne un dossier existant. Rien n'est écrit tant que ce n'est pas tranché.
Le journal ne fait jamais échouer une commande : à la moindre erreur d'écriture, il se désactive.
Les 200 derniers journaux sont gardés (seuls les fichiers nommés comme un journal sont concernés).
"""
from __future__ import annotations

import datetime as _dt
import os
import platform
import re
import sys
import time
import traceback

DOSSIER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "journaux")
GARDER = 200
ETAPE = 60.0          # point d'étape d'une progression, en secondes
MOTIF_NOM = re.compile(r"^\d{4}-\d{2}-\d{2}_\d{6}_[A-Za-z0-9_-]+(_\d+)?\.log$")

_session = None


def _est_dans(chemin: str, racine: str) -> bool:
    """Même règle que scan.est_dans (liens résolus, casse ignorée sous Windows), sans importer scan."""
    def comparable(c):
        c = os.path.realpath(c)
        if c.startswith("\\\\?\\UNC\\"):
            c = "\\\\" + c[8:]
        elif c.startswith("\\\\?\\"):
            c = c[4:]
        return os.path.normcase(c)
    try:
        a, r = comparable(chemin), comparable(racine)
        return os.path.commonpath([a, r]) == r
    except (ValueError, OSError):
        return False


class _Flux:
    """Recopie l'écran dans le journal, sans rien changer à l'affichage."""

    def __init__(self, vrai, session):
        self._vrai = vrai
        self._session = session

    def write(self, s):
        n = self._vrai.write(s)
        try:
            self._session.texte(s)
        except Exception:       # le journal ne doit jamais faire échouer la commande
            self._session.desactiver()
        return n

    def flush(self):
        self._vrai.flush()

    def __getattr__(self, nom):
        return getattr(self._vrai, nom)


class Session:
    def __init__(self, commande: str, argv: list):
        self.debut = _dt.datetime.now()
        propre = "".join(c if c.isalnum() or c in "-_" else "_" for c in commande)[:40] or "commande"
        self.chemin = os.path.join(DOSSIER, f"{self.debut:%Y-%m-%d_%H%M%S}_{propre}.log")
        self.tampon: list = []
        self.f = None
        self.desactive = False
        self.morceau = ""
        self.attente = None          # (ligne, heure d'affichage, horloge du dernier point d'étape)
        self.mode_progression = False
        try:
            systeme = f"{platform.system()} {platform.release()}"
        except Exception:
            systeme = sys.platform
        self.ligne(f"Commande : {os.path.basename(sys.argv[0]) if sys.argv else commande} "
                   f"{' '.join(argv)}".rstrip())
        self.ligne(f"Python {sys.version.split()[0]} ({sys.executable}), {systeme}")
        for a in argv:
            self.verifier_chemin(a)

    # ---- garde « lecture seule »
    def verifier_chemin(self, texte) -> None:
        """Désactive le journal si son dossier est sous ce chemin (racine ou source possible)."""
        try:
            if not isinstance(texte, str) or not texte.strip():
                return
            c = texte.strip().strip('"')
            if re.fullmatch(r"[A-Za-z]:", c):
                c += "\\"
            if os.path.isdir(c) and _est_dans(DOSSIER, c):
                self.desactiver("le dossier des journaux est sur le disque analysé")
        except Exception:
            pass

    def desactiver(self, raison: str = "") -> None:
        if self.desactive:
            return
        self.desactive = True
        self.tampon = []
        try:
            if self.f is not None:
                self.f.close()
        except Exception:
            pass
        self.f = None
        if raison:
            try:
                print(f"(Aucun journal : {raison}.)", file=sys.stderr)
            except Exception:
                pass

    # ---- écriture
    def _sortir(self, texte: str) -> None:
        if self.desactive:
            return
        try:
            if self.f is not None:
                self.f.write(texte + "\n")
                self.f.flush()
            else:
                self.tampon.append(texte)
        except Exception:
            self.desactiver()

    def ligne(self, texte: str, horo: str | None = None) -> None:
        horo = horo or _dt.datetime.now().strftime("%H:%M:%S")
        for morceau in str(texte).split("\n"):
            self._sortir(f"{horo} {morceau}")

    def texte(self, s: str) -> None:
        self.morceau += s
        while "\n" in self.morceau:
            l, self.morceau = self.morceau.split("\n", 1)
            self._ligne_ecran(l.rstrip("\r"))

    def _ligne_ecran(self, l: str) -> None:
        maintenant = time.monotonic()
        horo = _dt.datetime.now().strftime("%H:%M:%S")
        if self.mode_progression:
            if self.attente is not None and maintenant - self.attente[2] >= ETAPE:
                self.ligne(self.attente[0] + "   [point d'étape]", self.attente[1])
                self.attente = (l, horo, maintenant)
            else:
                self.attente = (l, horo, self.attente[2] if self.attente else maintenant)
            return
        self.vider_attente()
        self.ligne(l, horo)

    def vider_attente(self) -> None:
        if self.attente is not None:
            self.ligne(self.attente[0], self.attente[1])
            self.attente = None

    # ---- fichier
    def ouvrir(self) -> None:
        if self.f is not None or self.desactive:
            return
        try:
            os.makedirs(DOSSIER, exist_ok=True)
            base = self.chemin[:-4]
            n = 0
            while True:
                chemin = base + ("" if n == 0 else f"_{n}") + ".log"
                try:
                    self.f = open(chemin, "x", encoding="utf-8", errors="backslashreplace", newline="\n")
                    self.chemin = chemin
                    break
                except FileExistsError:
                    n += 1
            for t in self.tampon:
                self.f.write(t + "\n")
            self.f.flush()
            self.tampon = []
            _nettoyer()
        except Exception:
            self.desactiver()

    def proteger(self, racine: str | None) -> None:
        if racine:
            self.verifier_chemin(racine)
        self.ouvrir()

    def fermer(self, issue: str) -> None:
        if self.morceau:
            self._ligne_ecran(self.morceau)
            self.morceau = ""
        self.vider_attente()
        duree = int((_dt.datetime.now() - self.debut).total_seconds())
        self.ligne(f"Issue : {issue} — durée {duree} s")
        self.ouvrir()
        try:
            if self.f is not None:
                self.f.close()
        except Exception:
            pass
        self.f = None


def _nettoyer() -> None:
    """Garde les GARDER journaux les plus récents ; ne touche qu'aux fichiers nommés comme un journal."""
    try:
        noms = sorted(n for n in os.listdir(DOSSIER) if MOTIF_NOM.match(n))
        for n in noms[:-GARDER]:
            try:
                os.remove(os.path.join(DOSSIER, n))
            except OSError:
                pass
    except OSError:
        pass


# ---- interface pour les outils (sans effet hors d'une commande journalisée, par ex. en test)

def proteger(racine: str | None) -> None:
    """À appeler dès que la racine analysée (ou la source d'une copie) est connue."""
    try:
        if _session is not None:
            _session.proteger(racine)
    except Exception:
        pass


def consigner(texte: str) -> None:
    """Note dans le journal seulement (pas à l'écran)."""
    try:
        if _session is not None:
            _session.vider_attente()
            _session.ligne(texte)
    except Exception:
        pass


def trace(exc: BaseException) -> None:
    """Note la trace complète d'une erreur rattrapée par l'outil."""
    consigner("Trace :\n" + "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)))


def progression(afficher, texte: str) -> None:
    """Affiche une ligne de PROGRESSION : le journal n'en garde que le dernier état (+ 1/min)."""
    s = _session
    if s is not None:
        s.mode_progression = True
    try:
        afficher(texte)
    finally:
        if s is not None:
            s.mode_progression = False


def saisie(entree):
    """Enveloppe une fonction de saisie : chaque réponse est notée dans le journal, et une
    réponse qui désigne un dossier existant est vérifiée (lecture seule du disque analysé)."""
    if _session is None:
        return entree

    def lire(invite=""):
        reponse = entree(invite)
        try:
            if _session is not None:
                _session.vider_attente()
                _session.ligne(f"[saisie] {str(invite).strip()} → {reponse}")
                _session.verifier_chemin(reponse)
        except Exception:
            pass
        return reponse
    return lire


def chemin() -> str | None:
    """Chemin du journal s'il existe (ou existera à la fin de la commande)."""
    try:
        if _session is None or _session.desactive:
            return None
        return _session.chemin
    except Exception:
        return None


def executer(commande: str, fonction, argv: list | None = None) -> int:
    """Lance `fonction(entree=...)` (le main d'un outil) sous journal. Renvoie son code de sortie."""
    global _session
    if _session is not None:          # déjà journalisé (appel imbriqué)
        return fonction()
    argv = sys.argv[1:] if argv is None else argv
    s = Session(commande, argv)
    _session = s
    vrai_out, vrai_err = sys.stdout, sys.stderr
    sys.stdout, sys.stderr = _Flux(vrai_out, s), _Flux(vrai_err, s)
    code = 1
    issue = "?"
    try:
        code = fonction(entree=saisie(input))
        issue = f"terminé (code {code})"
    except KeyboardInterrupt:
        code = 130
        issue = "INTERROMPU (Ctrl+C)"
        print("Interrompu.", file=sys.stderr)
    except SystemExit as e:
        if isinstance(e.code, str):
            print(e.code, file=sys.stderr)
        code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
        issue = f"terminé (code {code})"
    except BaseException as e:   # noqa: BLE001 — tout est noté, puis rendu en code 1
        code = 1
        issue = "ERREUR INATTENDUE"
        tb = traceback.format_exc()
        s.vider_attente()
        s.ligne("ERREUR INATTENDUE :\n" + tb)
        s.ouvrir()
        if s.desactive:
            print(tb, file=sys.stderr)        # pas de journal : la trace va à l'écran
            print(f"Erreur inattendue : {type(e).__name__}: {e}", file=sys.stderr)
        else:
            print(f"Erreur inattendue : {type(e).__name__}: {e}\nDétail dans le journal : {s.chemin}",
                  file=sys.stderr)
    finally:
        sys.stdout, sys.stderr = vrai_out, vrai_err
        try:
            s.fermer(issue)
        except Exception:
            pass
        _session = None
    return code
