"""Outil d'essai réel (à lancer à la main, pas par pytest) : refait un fichier de règles pour
une racine plus profonde, en retirant un préfixe de la colonne Source.

    python tests/retirer_prefixe_regles.py regles_D.csv Sauvegardes regles_D_Sauvegardes.csv

Exemple : les règles écrites pour D:\\ (« Sauvegardes\\PC Mission\\… ») deviennent des règles pour
D:\\Sauvegardes\\ (« PC Mission\\… »). Refuse toute ligne active dont la source ne commence pas par le
préfixe, et n'écrase jamais un fichier existant. Le reste (destinations, remarques, lignes
vides, en-tête, encodage UTF-8 avec BOM) est recopié tel quel.
"""
import csv
import io
import sys


def retirer(source: str, prefixe: str, cible: str) -> int:
    prefixe = prefixe.strip("\\/") + "\\"
    with open(source, "rb") as f:
        texte = f.read().decode("utf-8-sig")
    lignes = list(csv.reader(io.StringIO(texte, newline=""), delimiter=";"))
    if not lignes:
        print("Fichier de règles vide.", file=sys.stderr)
        return 1
    entete = [c.strip() for c in lignes[0]]
    if entete.count("Source") != 1:
        print("En-tête sans colonne « Source » unique.", file=sys.stderr)
        return 1
    i = entete.index("Source")
    erreurs, n = [], 0
    for num, ligne in enumerate(lignes[1:], 2):
        if not any(c.strip() for c in ligne):
            continue
        src = ligne[i].strip() if i < len(ligne) else ""
        if src.replace("/", "\\").lower().startswith(prefixe.lower()):
            ligne[i] = src.replace("/", "\\")[len(prefixe):]
            n += 1
        else:
            erreurs.append(f"ligne {num} : la source ne commence pas par « {prefixe} » : {src}")
    if erreurs:
        print("Refusé, rien n'est écrit :\n  " + "\n  ".join(erreurs), file=sys.stderr)
        return 1
    try:
        with open(cible, "x", encoding="utf-8-sig", newline="") as f:
            csv.writer(f, delimiter=";", lineterminator="\r\n").writerows(lignes)
    except FileExistsError:
        print(f"{cible} existe déjà : rien n'est écrasé.", file=sys.stderr)
        return 1
    print(f"{n} règles écrites dans {cible} (préfixe « {prefixe} » retiré).")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 4:
        print(__doc__)
        sys.exit(1)
    sys.exit(retirer(*sys.argv[1:]))
