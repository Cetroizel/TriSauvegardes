"""Tests des deux outils de l'essai réel du cycle 5a (retirer_prefixe_regles, comparer_plans_reference)."""
import csv
import os
import sys

import pytest

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(ICI))
sys.path.insert(0, ICI)
import comparer_plans_reference as cpr  # noqa: E402
import essai_reel_copie  # noqa: E402
import plan  # noqa: E402
import retirer_prefixe_regles as rpr  # noqa: E402
import scan  # noqa: E402
from test_scan import fichier  # noqa: E402

REGLES = ("Source;Destination;Remarque\r\n"
          "Sauvegardes\\PC A\\Docs;Perso\\Docs;une remarque\r\n"
          "\r\n"
          "Sauvegardes/PC B;Travail\\B;\r\n")


def test_retirer_prefixe_nominal(tmp_path):
    src, cible = tmp_path / "r.csv", tmp_path / "r2.csv"
    src.write_bytes(("\ufeff" + REGLES).encode("utf-8"))
    assert rpr.retirer(str(src), "Sauvegardes", str(cible)) == 0
    regles = plan.lire_fichier_regles(str(cible))
    assert [(s, d) for _, s, d, _ in regles] == [("PC A\\Docs", "Perso\\Docs"), ("PC B", "Travail\\B")]
    assert cible.read_bytes().startswith(b"\xef\xbb\xbf")
    assert "une remarque" in cible.read_text(encoding="utf-8-sig")


def test_retirer_prefixe_refus(tmp_path, capsys):
    src, cible = tmp_path / "r.csv", tmp_path / "r2.csv"
    src.write_text(REGLES + "Autre\\X;Perso\\X;\r\n", encoding="utf-8-sig", newline="")
    assert rpr.retirer(str(src), "Sauvegardes", str(cible)) == 1
    assert not cible.exists() and "ligne 5" in capsys.readouterr().err
    src.write_text(REGLES, encoding="utf-8-sig", newline="")
    cible.write_text("existant")
    assert rpr.retirer(str(src), "Sauvegardes", str(cible)) == 1
    assert cible.read_text() == "existant"


def test_comparer_plans_reference(tmp_path, capsys):
    d = tmp_path / "D"
    for n in ("a.txt", "b.txt", "c.txt"):
        fichier(d / "Sauvegardes" / "PC A" / "Docs" / n, 5)
    fichier(d / "Sauvegardes" / "PC B" / "Vidéos" / "v.mp4", 50)
    fichier(d / "Sauvegardes" / "PC B" / "x.doc", 5)
    fichier(d / "racine.txt", 5)            # hors de Sauvegardes\ : ignoré par la comparaison
    out = str(tmp_path / "out")
    regles_d = tmp_path / "regles_D.csv"
    regles_d.write_text("Source;Destination\r\nSauvegardes\\PC A;Perso\\A\r\nSauvegardes\\PC B;Perso\\B\r\n",
                        encoding="utf-8-sig", newline="")
    res = scan.scanner(str(d))
    r = plan.resoudre_regles(res, plan.lire_fichier_regles(str(regles_d)))
    _, ref, _ = plan.faire_plan(res, out, regles=r)
    regles_s = tmp_path / "regles_S.csv"
    assert rpr.retirer(str(regles_d), "Sauvegardes", str(regles_s)) == 0
    # même plan sur la racine plus profonde, avec une règle de plus pour PC B
    with open(regles_s, "a", encoding="utf-8", newline="") as f:
        f.write("PC B\\Vidéos;Perso\\Vidéos\r\n")
    res2 = scan.scanner(str(d / "Sauvegardes"))
    r2 = plan.resoudre_regles(res2, plan.lire_fichier_regles(str(regles_s)))
    _, nouveau, _ = plan.faire_plan(res2, str(tmp_path / "out2"), regles=r2)
    assert cpr.main([ref, nouveau, "--prefixe-reference", "Sauvegardes"]) == 0
    sortie = capsys.readouterr().out
    assert "Différences de décision ou de cible : 1" in sortie
    assert "hors du préfixe, ignorées : 1 lignes, 1 fichiers" in sortie
    diff = os.path.splitext(nouveau)[0] + "_differences.csv"
    with open(diff, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f, delimiter=";"))
    assert len(rows) == 2 and rows[1][1] == "PC B\\Vidéos\\v.mp4" and rows[1][0] == "décision ou cible"
    # sans retirer le préfixe : tout diffère
    assert cpr.main([ref, nouveau]) == 0
    assert "Différences de décision ou de cible : 0" not in capsys.readouterr().out


def test_comparer_plans_refuse_un_plan_tronque(tmp_path):
    p = tmp_path / "p.csv"
    p.write_text(";".join(plan.ENTETE_CSV) + "\r\n", encoding="utf-8-sig", newline="")
    with pytest.raises(SystemExit, match="tronqué"):
        cpr.lire(str(p))


def test_preparer_petits_fichiers(tmp_path, capsys):
    """Source de mesure du cycle 4d : N petits fichiers de 2 à 20 Ko, répartis dans 50 dossiers."""
    d = tmp_path / "src"
    assert essai_reel_copie.main(["preparer", str(d), "--petits", "120"]) == 0
    petits = list((d / "Sauvegardes" / "PC test" / "Mesure").rglob("petit_*.bin"))
    assert len(petits) == 120
    assert all(2048 <= p.stat().st_size <= 2048 + 18432 for p in petits)
    assert len({p.parent for p in petits}) == 50
    for mauvais in (["--petits"], ["--petits", "0"], ["--petits", "x"], ["--petits", "100001"]):
        assert essai_reel_copie.main(["preparer", str(tmp_path / "autre"), *mauvais]) == 1
    assert not (tmp_path / "autre").exists()
    assert essai_reel_copie.main(["preparer", str(d), "--petits", "5"]) == 1     # jamais d'écrasement
