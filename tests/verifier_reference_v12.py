"""Preuve de provenance des références figées (à lancer à la main, pas par pytest).

    python tests/verifier_reference_v12.py DOSSIER_V12

DOSSIER_V12 contient plan.py v1.2 et scan.py v2.1 non modifiés (par exemple extraits du
dépôt : git show <commit du cycle 3>:plan.py). Le script régénère chaque référence de
tests/donnees/ avec cette version et la compare à celle du dépôt. Affiche OK ou DIFFÉRENT.
"""
import csv
import os
import re
import sys
import tempfile

ICI = os.path.dirname(os.path.abspath(__file__))


def main(dossier_v12):
    sys.path.insert(0, os.path.abspath(dossier_v12))
    sys.path.insert(1, ICI)
    import plan
    import reference
    import scan
    assert plan.VERSION == "1.2", f"plan.py n'est pas la v1.2 : {plan.VERSION}"
    cas = [("reference_v12", reference.construire, False, True),
           ("reference_v12_avec_regen", reference.construire, True, True)]
    cas += [(f"reference_v12_alea{g}", (lambda r, g=g: reference.construire_aleatoire(r, g)), False, False)
            for g in (1, 2, 3)]
    ok = True
    for nom, construire, avec, avec_md in cas:
        d = tempfile.mkdtemp()
        racine = os.path.join(d, "disque")
        os.makedirs(racine)
        construire(racine)
        res = scan.scanner(racine)
        md, cs, _ = plan.faire_plan(res, os.path.join(d, "out"), avec_regen=avec)
        with open(cs, encoding="utf-8-sig", newline="") as f:
            lignes = list(csv.reader(f, delimiter=";"))[:-1]
        for l in lignes:
            l[0] = l[0].replace(os.sep, "/")
        with open(os.path.join(ICI, "donnees", nom + ".csv"), encoding="utf-8", newline="") as f:
            identique = lignes == list(csv.reader(f, delimiter=";"))
        if avec_md:
            texte = re.sub(r"^\*plan\.py v.*$", "<EN-TETE>",
                           open(md, encoding="utf-8").read().replace(racine, "<RACINE>"), flags=re.M)
            with open(os.path.join(ICI, "donnees", nom + ".md"), encoding="utf-8") as f:
                identique = identique and texte == f.read()
        print(f"{nom} : {'OK' if identique else 'DIFFÉRENT'}")
        ok = ok and identique
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
