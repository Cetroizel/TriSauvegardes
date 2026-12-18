"""Outil d'essai réel (à lancer à la main, pas par pytest) : compare, ligne par ligne, les
cibles d'un nouveau plan à celles d'un plan de référence.

    python tests/comparer_plans_reference.py PLAN_REFERENCE.csv NOUVEAU_PLAN.csv [--prefixe-reference Sauvegardes]

`--prefixe-reference` retire ce préfixe des sources de la référence (plan fait sur D:\\ alors que
le nouveau est fait sur D:\\Sauvegardes\\) ; les lignes de la référence hors de ce préfixe
(fichiers à la racine de D:, System Volume Information…) sont comptées à part et ignorées.
Pour chaque source, on compare la décision et la cible, puis la colonne Détail. Affiche les totaux
et le nombre de différences par règle du nouveau plan ; écrit le détail dans
NOUVEAU_PLAN_differences.csv (jamais écrasé). Ne lit aucun disque : seulement les deux plans.

Mémoire : une empreinte de 8 octets par source (environ 100 octets par ligne en Python, soit
moins de 1 Go par plan de 7 millions de lignes) ; le détail des différences est relu ensuite.
"""
import argparse
import csv
import hashlib
import os
import sys

FIN = "# FIN DU PLAN"


def _h(*morceaux) -> int:
    return int.from_bytes(hashlib.blake2b("\0".join(morceaux).encode("utf-8", "surrogatepass"),
                                          digest_size=8).digest(), "big")


def _lignes(chemin, prefixe):
    """(source sans préfixe, ou None si hors du préfixe, ou FIN ; ligne)."""
    with open(chemin, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f, delimiter=";"):
            if r["Source"] == FIN:
                yield FIN, r
                continue
            src = r["Source"].replace("/", "\\")
            if prefixe:
                if not src.lower().startswith(prefixe.lower()):
                    yield None, r
                    continue
                src = src[len(prefixe):]
            yield src, r


def lire(chemin, prefixe=""):
    prefixe = (prefixe.strip("\\/") + "\\") if prefixe else ""
    lignes, fin = {}, None
    hors = [0, 0]           # lignes, fichiers hors du préfixe
    for src, r in _lignes(chemin, prefixe):
        if src == FIN:
            fin = r
        elif src is None:
            hors[0] += 1
            hors[1] += int(r["Fichiers"] or 0)
        else:
            k = _h(src)
            if k in lignes:
                raise SystemExit(f"Source en double dans {chemin} : {src}")
            lignes[k] = (_h(r["Décision"], r["Cible"]), _h(r["Détail"]))
    if fin is None:
        raise SystemExit(f"Plan sans ligne de contrôle (tronqué ?) : {chemin}")
    return lignes, fin, hors, prefixe


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("reference")
    p.add_argument("nouveau")
    p.add_argument("--prefixe-reference", default="")
    a = p.parse_args(argv)
    ref, fin_ref, hors, prefixe = lire(a.reference, a.prefixe_reference)
    nouv, fin_nouv, _, _ = lire(a.nouveau)
    print(f"Référence : {len(ref)} lignes, statut {fin_ref['Décision']}, {fin_ref['Fichiers']} fichiers")
    if prefixe:
        print(f"            dont hors du préfixe, ignorées : {hors[0]} lignes, {hors[1]} fichiers")
    print(f"Nouveau   : {len(nouv)} lignes, statut {fin_nouv['Décision']}, {fin_nouv['Fichiers']} fichiers")
    genre = {}
    for k in ref.keys() | nouv.keys():
        r, n = ref.get(k), nouv.get(k)
        if r is None:
            genre[k] = "seulement dans le nouveau"
        elif n is None:
            genre[k] = "seulement dans la référence"
        elif r[0] != n[0]:
            genre[k] = "décision ou cible"
        elif r[1] != n[1]:
            genre[k] = "détail seul"
    communes = len(ref.keys() & nouv.keys())
    del ref, nouv
    # 2e lecture : le détail des seules lignes qui diffèrent
    vals = {}
    for cote, chemin, pre in (("ref", a.reference, prefixe), ("nouv", a.nouveau, "")):
        for src, r in _lignes(chemin, pre):
            if src is None or src == FIN:
                continue
            k = _h(src)
            if k in genre:
                vals.setdefault(k, {"src": src})[cote] = (r["Décision"], r["Cible"], r.get("Règle", ""),
                                                          r["Détail"])
    diffs, par_regle = [], {}
    vide = ("", "", "", "")
    for k, g in genre.items():
        v = vals[k]
        r, n = v.get("ref", vide), v.get("nouv", vide)
        diffs.append((g, v["src"], r[0], r[1], n[0], n[1], n[2], r[3], n[3]))
        if g != "détail seul":
            cle = "(supprimées)" if g == "seulement dans la référence" else (n[2] or "(sans règle)")
            par_regle[cle] = par_regle.get(cle, 0) + 1
    diffs.sort(key=lambda d: (d[0], d[1]))
    cible_ou_decision = sum(1 for d in diffs if d[0] == "décision ou cible")
    detail_seul = sum(1 for d in diffs if d[0] == "détail seul")
    print(f"\nLignes communes de même décision et même cible : {communes - cible_ou_decision}")
    print(f"Différences de décision ou de cible : {len(diffs) - detail_seul}")
    for regle, k in sorted(par_regle.items(), key=lambda x: -x[1]):
        print(f"  {k:>9}  {regle}")
    print(f"Différences de la seule colonne Détail : {detail_seul}")
    base = os.path.splitext(a.nouveau)[0] + "_differences"
    k = 0
    while True:
        cible = f"{base}{'' if k == 0 else f'_{k}'}.csv"
        try:
            with open(cible, "x", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f, delimiter=";")
                w.writerow(["Genre", "Source", "Décision (réf.)", "Cible (réf.)", "Décision (nouveau)",
                            "Cible (nouveau)", "Règle (nouveau)", "Détail (réf.)", "Détail (nouveau)"])
                w.writerows(diffs)
            break
        except FileExistsError:
            k += 1
    print(f"Détail : {cible}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
