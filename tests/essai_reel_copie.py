#!/usr/bin/env python3
"""Essai réel de copie.py sur des COPIES (cycle 4b) — voir docs/ESSAI_REEL_copie.md.

    python tests/essai_reel_copie.py preparer DOSSIER [--gros] [--petits N]   # fabrique une source de test
    python tests/essai_reel_copie.py corrompre DESTINATION       # modifie 1 octet d'une copie

`preparer` refuse un dossier qui existe déjà (rien n'est jamais écrasé). Les fichiers de test
ne contiennent que des octets aléatoires ou du texte fixe : aucune donnée personnelle.
`corrompre` ne touche qu'à un fichier de la destination d'essai (jamais à la source), et seulement
si cette destination porte le marqueur de copie.py.
"""
from __future__ import annotations

import os
import sys
import time

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(ICI))
import copie  # noqa: E402
import scan  # noqa: E402


def _long(p: str) -> str:
    return scan.chemin_long(os.path.abspath(p))


def _fichier(chemin: str, contenu: bytes, quand: float | None = None) -> str:
    os.makedirs(_long(os.path.dirname(chemin)), exist_ok=True)
    with open(_long(chemin), "xb") as f:
        f.write(contenu)
    note = ""
    if quand is not None:
        try:
            os.utime(_long(chemin), (quand, quand))
        except (OSError, OverflowError, ValueError) as e:
            note = f" (date non posée : {e})"
    return note


def preparer(dossier: str, gros: bool, petits: int = 0) -> int:
    dossier = os.path.abspath(dossier)
    if os.path.exists(dossier):
        print(f"Refus : {dossier} existe déjà (rien n'est écrasé). Choisir un dossier neuf.")
        return 1
    s = os.path.join(dossier, "Sauvegardes", "PC test")
    notes = []
    _fichier(os.path.join(s, "Documents", "rapport.docx"), b"document de test\n" * 500)
    _fichier(os.path.join(s, "Documents", "vide.txt"), b"")
    _fichier(os.path.join(s, "Documents", "notes.partiel"), b"un vrai fichier nomme .partiel\n")
    _fichier(os.path.join(s, "Documents", "été à Noël — 日本 𝄞.txt"), "unicode\n".encode())
    for i in range(300):
        _fichier(os.path.join(s, "Documents", "lot", f"fichier_{i:03d}.txt"), os.urandom(2000 + i))
    for i in range(20):
        _fichier(os.path.join(s, "Images", "Vacances", f"IMG_{i:04d}.jpg"), os.urandom(200_000))
    # Chemin de plus de 260 caractères.
    profond = os.path.join(s, "Projets", *(["dossier_assez_long_pour_depasser"] * 9))
    notes.append("long : " + str(len(os.path.join(profond, "fin.txt"))) + " caractères"
                 + _fichier(os.path.join(profond, "fin.txt"), b"chemin long\n"))
    # Dates hors de la plage d'exFAT (1980-2107) et dates anciennes.
    notes.append("1970" + _fichier(os.path.join(s, "Dates", "an_1970.txt"), b"1970\n", 3600 * 24))
    notes.append("1979" + _fichier(os.path.join(s, "Dates", "an_1979.txt"), b"1979\n",
                                    time.mktime((1979, 6, 1, 12, 0, 0, 0, 0, -1))))
    notes.append("2110" + _fichier(os.path.join(s, "Dates", "an_2110.txt"), b"2110\n",
                                    time.mktime((2110, 1, 1, 12, 0, 0, 0, 0, -1))))
    # Nom terminé par une espace (créable seulement avec \\?\ sous Windows) : le plan l'assainit.
    if os.name == "nt":
        notes.append("espace finale" + _fichier(os.path.join(s, "Bizarres", "fin espace "), b"x\n"))
        notes.append("point final" + _fichier(os.path.join(s, "Bizarres", "fin point."), b"x\n"))
    if petits:
        # Mesure de performance (cycle 4d) : N fichiers de 2 à 20 Ko dans 50 dossiers.
        for i in range(petits):
            _fichier(os.path.join(s, "Mesure", f"d{i % 50:02d}", f"petit_{i:05d}.bin"),
                     os.urandom(2048 + (i * 7919) % 18432))
        notes.append(f"{petits} petits fichiers de 2 à 20 Ko (mesure de performance)")
    if gros:
        chemin = os.path.join(s, "Vidéos", "gros_5Go.bin")
        os.makedirs(_long(os.path.dirname(chemin)), exist_ok=True)
        with open(_long(chemin), "xb") as f:
            bloc = os.urandom(8 * 1024 * 1024)
            for _ in range(640):              # 5 Go
                f.write(bloc)
        notes.append("fichier de 5 Go")
    print(f"Source de test créée : {dossier}")
    for n in notes:
        print(f"  - {n}")
    print("Suite : voir docs/ESSAI_REEL_copie.md, étape 3.")
    return 0


def corrompre(dest: str) -> int:
    dest = os.path.abspath(dest)
    if copie.lire_marqueur(dest) is None:
        print(f"Refus : {dest} n'est pas une destination de copie.py.")
        return 1
    for racine, dossiers, fichiers in os.walk(dest):
        dossiers[:] = [d for d in dossiers if d != copie.DOSSIER_ETAT]
        for nom in sorted(fichiers):
            p = os.path.join(racine, nom)
            if os.path.getsize(p) > 100:
                st = os.stat(p)
                with open(p, "r+b") as f:
                    f.seek(50)
                    b = f.read(1)
                    f.seek(50)
                    f.write(bytes([b[0] ^ 0xFF]))
                os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns))
                print(f"Un octet modifié (taille et date inchangées) : {p}")
                return 0
    print("Aucun fichier de plus de 100 octets trouvé.")
    return 1


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) >= 2 and argv[0] == "preparer":
        petits = 0
        if "--petits" in argv:
            i = argv.index("--petits")
            try:
                petits = int(argv[i + 1])
            except (IndexError, ValueError):
                petits = -1
            if not 1 <= petits <= 100_000:
                print("--petits attend un nombre entre 1 et 100000.")
                return 1
        return preparer(argv[1], "--gros" in argv, petits)
    if len(argv) == 2 and argv[0] == "corrompre":
        return corrompre(argv[1])
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main())
