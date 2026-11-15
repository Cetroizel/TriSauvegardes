#!/usr/bin/env python3
"""TriSauvegardes — point d'entrée unique.

    python trisauvegardes.py            # assistant : choisir l'étape
    python trisauvegardes.py scan  …    # = python scan.py …
    python trisauvegardes.py plan  …    # = python plan.py …

Toutes les étapes disponibles sont en lecture seule sur le disque analysé.
"""
from __future__ import annotations

import sys

import plan
import scan

ETAPES = {
    "1": ("scan", "Analyser un disque (structure, régénérable, recouvrement)", scan.main),
    "2": ("plan", "Préparer le plan de rangement (rien n'est copié ni supprimé)", plan.main),
}
PAR_NOM = {nom: f for nom, _, f in ETAPES.values()}


def main(argv=None, entree=input) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv:
        commande, reste = argv[0], argv[1:]
        if commande in ("-h", "--help"):
            print(__doc__)
            return 0
        if commande not in PAR_NOM:
            print(f"Commande inconnue : {commande}. Commandes : {', '.join(PAR_NOM)}.", file=sys.stderr)
            return 1
        return PAR_NOM[commande](reste)
    print("TriSauvegardes — que voulez-vous faire ?")
    for cle, (_, libelle, _) in ETAPES.items():
        print(f"  {cle}. {libelle}")
    print("  q. Quitter")
    choix = entree("Votre choix : ").strip().lower()
    if choix in ("q", ""):
        return 0
    if choix not in ETAPES:
        print("Choix inconnu.")
        return 1
    return ETAPES[choix][2]([], entree=entree)


if __name__ == "__main__":
    sys.exit(main())
