#!/usr/bin/env python3
"""TriSauvegardes — point d'entrée unique.

    python trisauvegardes.py               # assistant (menu des étapes)
    python trisauvegardes.py scan  …       # = python scan.py …
    python trisauvegardes.py plan  …       # = python plan.py …
    python trisauvegardes.py controler …   # = python copie.py controler …
    python trisauvegardes.py copier …      # = python copie.py copier …
    python trisauvegardes.py verifier …    # = python copie.py verifier …
    python trisauvegardes.py comparer …    # = python comparer.py …
    python trisauvegardes.py assembler …   # = python assembler.py …

Le scan, le plan et le contrôle sont en lecture seule sur le disque analysé. La copie ne lit que
la source et n'écrit que dans la destination. La comparaison ne lit aucun disque : seulement deux
inventaires écrits par le scan. L'assemblage ne lit aucun disque : seulement les plans.
"""
from __future__ import annotations

import sys

import assembler
import comparer
import copie
import journal_cmd
import plan
import scan

ETAPES = {
    "1": ("scan", "Analyser un disque (structure, régénérable, recouvrement)", scan.main),
    "2": ("plan", "Préparer le plan de rangement (rien n'est copié ni supprimé)", plan.main),
    "3": ("squelette", "Générer un squelette de règles de rangement à remplir", None),
    "4": ("controler", "Contrôler un plan avant copie (n'écrit rien)",
          lambda reste, entree=input: copie.main(["controler", *reste], entree=entree)),
    "5": ("copier", "Copier selon un plan (copie vérifiée vers un autre disque)",
          lambda reste, entree=input: copie.main(["copier", *reste], entree=entree)),
    "6": ("verifier", "Vérifier une copie, et la comparer à une autre",
          lambda reste, entree=input: copie.main(["verifier", *reste], entree=entree)),
    "7": ("comparer", "Comparer deux disques (à partir de leurs inventaires)", comparer.main),
    "8": ("assembler", "Assembler les plans de plusieurs disques (une seule destination)",
          assembler.main),
}
PAR_NOM = {nom: f for nom, _, f in ETAPES.values() if f is not None}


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
    if choix == "3":
        return plan.assistant_squelette(entree=entree)
    if choix in ("4", "5", "6"):
        return copie.assistant_etape(int(choix) - 3, entree=entree)
    return ETAPES[choix][2]([], entree=entree)


if __name__ == "__main__":
    sys.exit(journal_cmd.executer(sys.argv[1] if len(sys.argv) > 1 else "menu", main))
