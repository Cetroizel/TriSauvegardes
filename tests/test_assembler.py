"""Tests d'assembler.py (cycle 5b) : plusieurs plans dans une même destination."""
import csv
import os
import sys

import pytest

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(ICI))
sys.path.insert(0, ICI)
import assembler  # noqa: E402
import copie  # noqa: E402
from multi import deux_disques, env2, faire_plan, fichier  # noqa: E402,F401


def test_assemblage_nominal(env2):
    p1, p2 = deux_disques(env2)
    a = assembler.assembler([p1, p2])
    assert a.statut == "COMPLET" and not a.collisions
    assert len(a.plans) == 2
    md, cs = assembler.ecrire(a, env2.out)
    assert os.path.basename(cs).startswith("assemblage_") and "_INCOMPLET" not in cs
    info = assembler.lire_assemblage(cs)
    assert info.statut == "COMPLET" and len(info.plans) == 2
    assert {p[1] for p in info.plans} == {copie.sha256_fichier(p1), copie.sha256_fichier(p2)}
    texte = open(md, encoding="utf-8").read()
    assert "ASSEMBLAGE COMPLET" in texte and "Perso" in texte and "Travail" in texte
    # le jeu retiré n'est pas à copier
    assert sum(p.info.n_copier for p in a.plans) == 5


def test_ordre_des_plans_indifferent(env2):
    p1, p2 = deux_disques(env2)
    assert assembler.assembler([p1, p2]).sha_ensemble == assembler.assembler([p2, p1]).sha_ensemble


def test_meme_cible(env2):
    fichier(os.path.join(env2.S1, "A", "x.txt"), b"1")
    fichier(os.path.join(env2.S2, "B", "X.TXT"), b"2")
    p1 = faire_plan(env2, env2.S1, [("A", "Perso\\Commun")], "S1")
    p2 = faire_plan(env2, env2.S2, [("B", "Perso\\commun")], "S2")
    a = assembler.assembler([p1, p2])
    assert a.statut == "INCOMPLET"
    assert assembler.C_MEME_CIBLE in a.nb_collisions
    md, cs = assembler.ecrire(a, env2.out)
    assert cs.endswith("_INCOMPLET.csv")
    assert assembler.lire_assemblage(cs).statut == "INCOMPLET"


def test_meme_cible_nfd(env2):
    import unicodedata
    fichier(os.path.join(env2.S1, "A", "été.txt"), b"1")
    fichier(os.path.join(env2.S2, "B", unicodedata.normalize("NFD", "été.txt")), b"2")
    p1 = faire_plan(env2, env2.S1, [("A", "Perso\\C")], "S1")
    p2 = faire_plan(env2, env2.S2, [("B", "Perso\\C")], "S2")
    assert assembler.C_MEME_CIBLE in assembler.assembler([p1, p2]).nb_collisions


@pytest.mark.parametrize("fichier_sur", ["S1", "S2"])
def test_fichier_contre_dossier(env2, fichier_sur):
    """Les deux sens (les plans sont traités dans l'ordre de leur empreinte)."""
    un, autre = (env2.S1, env2.S2) if fichier_sur == "S1" else (env2.S2, env2.S1)
    fichier(os.path.join(un, "A", "Photos"), b"un fichier Photos")
    fichier(os.path.join(autre, "A", "Photos", "p.jpg"), b"p")
    p1 = faire_plan(env2, env2.S1, [("A", "Perso\\X")], "S1")
    p2 = faire_plan(env2, env2.S2, [("A", "Perso\\X")], "S2")
    a = assembler.assembler([p1, p2])
    assert assembler.C_FICHIER_DOSSIER in a.nb_collisions


def test_dossier_partage_sans_meme_nom(env2):
    """Deux disques qui rempliraient le même dossier : refus, même sans fichier de même nom."""
    fichier(os.path.join(env2.S1, "A", "a.txt"), b"1")
    fichier(os.path.join(env2.S2, "B", "b.txt"), b"2")
    p1 = faire_plan(env2, env2.S1, [("A", "Perso\\Docs")], "S1")
    p2 = faire_plan(env2, env2.S2, [("B", "Perso\\Docs")], "S2")
    a = assembler.assembler([p1, p2])
    assert a.nb_collisions[assembler.C_DOSSIER_PARTAGE] == 1
    assert ("Perso\\Docs" in [c[1] for c in a.collisions])


def test_destinations_voisines_acceptees(env2):
    """Même parent, sous-dossiers différents : accepté (Perso\\Vidéos\\Animés et Perso\\Vidéos\\Films)."""
    fichier(os.path.join(env2.S1, "A", "a.mkv"), b"1")
    fichier(os.path.join(env2.S2, "B", "b.mkv"), b"2")
    p1 = faire_plan(env2, env2.S1, [("A", "Perso\\Vidéos\\Films")], "S1")
    p2 = faire_plan(env2, env2.S2, [("B", "Perso\\Vidéos\\Animés")], "S2")
    assert assembler.assembler([p1, p2]).statut == "COMPLET"


def test_meme_plan_deux_fois_refuse(env2):
    p1, _ = deux_disques(env2)
    with pytest.raises(assembler.Refus, match="deux fois"):
        assembler.assembler([p1, p1])


def test_meme_disque_refuse(env2):
    p1, _ = deux_disques(env2)
    fichier(os.path.join(env2.S1, "autre.txt"), b"z")
    p1b = faire_plan(env2, env2.S1, [("PC Travail", "Travail\\B")], "S1b")
    with pytest.raises(assembler.Refus, match="même disque"):
        assembler.assembler([p1, p1b])


def test_un_seul_plan_refuse(env2):
    p1, _ = deux_disques(env2)
    with pytest.raises(assembler.Refus, match="au moins deux"):
        assembler.assembler([p1])


def test_plan_incomplet_ou_tronque_refuse(env2):
    p1, p2 = deux_disques(env2)
    lignes = open(p2, encoding="utf-8-sig").read().splitlines()
    tronque = os.path.join(str(env2.tmp), "tronque.csv")
    with open(tronque, "w", encoding="utf-8-sig") as f:
        f.write("\n".join(lignes[:-1]) + "\n")
    with pytest.raises(assembler.Refus, match="tronqué"):
        assembler.assembler([p1, tronque])


def test_lire_assemblage_refus(env2):
    p1, p2 = deux_disques(env2)
    md, cs = assembler.ecrire(assembler.assembler([p1, p2]), env2.out)
    rows = list(csv.reader(open(cs, encoding="utf-8-sig", newline=""), delimiter=";"))

    def ecrire(rs, nom):
        ch = os.path.join(str(env2.tmp), nom)
        with open(ch, "w", encoding="utf-8-sig", newline="") as f:
            csv.writer(f, delimiter=";").writerows(rs)
        return ch
    with pytest.raises(assembler.Refus, match="tronqué"):
        assembler.lire_assemblage(ecrire(rows[:-1], "a1.csv"))
    faux = [r[:] for r in rows]
    faux[1][1] = "0" * 64
    with pytest.raises(assembler.Refus, match="empreinte de l'ensemble"):
        assembler.lire_assemblage(ecrire(faux, "a2.csv"))
    faux = [r[:] for r in rows]
    faux[1][4] = str(int(faux[1][4]) + 1)
    with pytest.raises(assembler.Refus, match="totaux"):
        assembler.lire_assemblage(ecrire(faux, "a3.csv"))
    with pytest.raises(assembler.Refus, match="en-tête"):
        assembler.lire_assemblage(p1)


def test_aucun_disque_source_lu(env2, monkeypatch):
    p1, p2 = deux_disques(env2)
    import builtins
    vrai = builtins.open

    def garde(f, *a, **k):
        for s in (env2.S1, env2.S2):
            assert not os.path.abspath(str(f)).startswith(s + os.sep), f"ouverture interdite : {f}"
        return vrai(f, *a, **k)
    monkeypatch.setattr(builtins, "open", garde)
    monkeypatch.setattr(os, "scandir", lambda *a, **k: (_ for _ in ()).throw(AssertionError("scandir")))
    assembler.assembler([p1, p2])


def test_main(env2, capsys):
    p1, p2 = deux_disques(env2)
    assert assembler.main([p1, p2, "--sortie", env2.out]) == 0
    assert "ASSEMBLAGE COMPLET" in capsys.readouterr().out
    fichier(os.path.join(env2.S1, "X", "a.txt"), b"1")
    fichier(os.path.join(env2.S2, "Y", "a.txt"), b"2")
    q1 = faire_plan(env2, env2.S1, [("X", "Perso\\Z")], "S1c")
    q2 = faire_plan(env2, env2.S2, [("Y", "Perso\\Z")], "S2c")
    assert assembler.main([q1, q2, "--sortie", env2.out]) == 2
    assert assembler.main([q1, "--sortie", env2.out]) == 1


def test_menu_et_commande(env2, monkeypatch):
    import trisauvegardes
    p1, p2 = deux_disques(env2)
    assert trisauvegardes.ETAPES["8"][0] == "assembler"
    assert trisauvegardes.main(["assembler", p1, p2, "--sortie", env2.out]) == 0
    monkeypatch.setattr(assembler.scan, "_sortie_defaut", lambda: env2.out)
    reponses = iter(["8", p1, p2, "", ""])
    assert trisauvegardes.main([], entree=lambda q: next(reponses)) == 0
    reponses = iter(["8", p1, ""])
    assert trisauvegardes.main([], entree=lambda q: next(reponses)) == 1


def test_destination_de_regle_commune_sans_fichier_direct(env2):
    """Relecture hostile n° 1 : A -> Perso\\Docs et B -> Perso\\Docs, fichiers dans des sous-dossiers."""
    fichier(os.path.join(env2.S1, "A", "x", "a.txt"), b"1")
    fichier(os.path.join(env2.S2, "B", "y", "b.txt"), b"2")
    p1 = faire_plan(env2, env2.S1, [("A", "Perso\\Docs")], "S1")
    p2 = faire_plan(env2, env2.S2, [("B", "Perso\\Docs")], "S2")
    a = assembler.assembler([p1, p2])
    assert a.statut == "INCOMPLET" and assembler.C_DANS_REGLE in a.nb_collisions


@pytest.mark.parametrize("sens", [0, 1])
def test_destination_imbriquee_dans_celle_de_l_autre_disque(env2, sens):
    fichier(os.path.join(env2.S1, "A", "a.txt"), b"1")
    fichier(os.path.join(env2.S2, "B", "b.txt"), b"2")
    d1, d2 = ("Perso\\X", "Perso\\X\\Sous") if sens == 0 else ("Perso\\X\\Sous", "Perso\\X")
    p1 = faire_plan(env2, env2.S1, [("A", d1)], "S1")
    p2 = faire_plan(env2, env2.S2, [("B", d2)], "S2")
    a = assembler.assembler([p1, p2])
    assert assembler.C_DANS_REGLE in a.nb_collisions


def test_meme_disque_racines_differentes(env2):
    fichier(os.path.join(env2.S1, "Sauvegardes", "A", "a.txt"), b"1")
    p1 = faire_plan(env2, env2.S1, [("Sauvegardes\\A", "Perso\\A")], "S1")
    p1b = faire_plan(env2, os.path.join(env2.S1, "Sauvegardes"), [("A", "Perso\\B")], "S1b")
    with pytest.raises(assembler.Refus, match="même disque"):
        assembler.assembler([p1, p1b])


def test_statut_falsifie_refuse(env2):
    fichier(os.path.join(env2.S1, "A", "x.txt"), b"1")
    fichier(os.path.join(env2.S2, "B", "x.txt"), b"2")
    p1 = faire_plan(env2, env2.S1, [("A", "Perso\\Commun")], "S1")
    p2 = faire_plan(env2, env2.S2, [("B", "Perso\\Commun")], "S2")
    md, cs = assembler.ecrire(assembler.assembler([p1, p2]), env2.out)
    texte = open(cs, encoding="utf-8-sig").read().replace(";INCOMPLET;", ";COMPLET;")
    faux = os.path.join(str(env2.tmp), "faux.csv")
    with open(faux, "w", encoding="utf-8-sig", newline="") as f:
        f.write(texte)
    with pytest.raises(assembler.Refus, match="incohérent"):
        assembler.lire_assemblage(faux)


def test_sha_non_hexadecimal_refuse(env2):
    p1, p2 = deux_disques(env2)
    md, cs = assembler.ecrire(assembler.assembler([p1, p2]), env2.out)
    rows = list(csv.reader(open(cs, encoding="utf-8-sig", newline=""), delimiter=";"))
    rows[1][1] = "..\\" + "a" * 60
    faux = os.path.join(str(env2.tmp), "faux.csv")
    with open(faux, "w", encoding="utf-8-sig", newline="") as f:
        csv.writer(f, delimiter=";").writerows(rows)
    with pytest.raises(assembler.Refus, match="illisible"):
        assembler.lire_assemblage(faux)


# ================================================================ relecture hostile n° 2

def test_nom_non_encodable_sous_une_regle(env2):
    """Constat 2 : un nom de fichier non encodable (octets invalides) sous une règle ne fait pas
    échouer le calcul des destinations."""
    if os.name == "nt":
        pytest.skip("noms en octets invalides : Linux seulement")
    fichier(os.path.join(env2.S1, "A", "sous\udcff", "x.txt"), b"1")
    fichier(os.path.join(env2.S2, "B", "y.txt"), b"2")
    p1 = faire_plan(env2, env2.S1, [("A", "Perso\\A")], "S1")
    p2 = faire_plan(env2, env2.S2, [("B", "Perso\\B")], "S2")
    assert assembler.assembler([p1, p2]).statut == "COMPLET"


def test_meme_origine_non_classee_sur_deux_disques(env2):
    """Constat 4 : hors règle, deux disques qui remplissent la même origine dans « Non classé »
    sont une collision (le ménage d'un disque toucherait l'autre)."""
    for s, nom in ((env2.S1, "a.txt"), (env2.S2, "b.txt")):
        fichier(os.path.join(s, "Vieux PC", "Documents", nom), b"1")
        fichier(os.path.join(s, "Rangé", "r.txt"), b"r")
    p1 = faire_plan(env2, env2.S1, [("Rangé", "Perso\\R1")], "S1")
    p2 = faire_plan(env2, env2.S2, [("Rangé", "Perso\\R2")], "S2")
    a = assembler.assembler([p1, p2])
    assert a.statut == "INCOMPLET"


def test_origines_differentes_non_classees_acceptees(env2):
    """Pendant du précédent : deux origines différentes dans « Non classé » ne se gênent pas."""
    for s, origine in ((env2.S1, "Vieux PC A"), (env2.S2, "Vieux PC B")):
        fichier(os.path.join(s, origine, "Documents", "a.txt"), b"1")
        fichier(os.path.join(s, "Rangé", "r.txt"), b"r")
    p1 = faire_plan(env2, env2.S1, [("Rangé", "Perso\\R1")], "S1")
    p2 = faire_plan(env2, env2.S2, [("Rangé", "Perso\\R2")], "S2")
    assert assembler.assembler([p1, p2]).statut == "COMPLET"
