"""Tests de comparer.py 1.0 (cycle 5a) : comparaison des inventaires de deux disques."""
import builtins
import csv
import glob
import gzip
import io
import json
import os
import sys
import unicodedata

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import comparer  # noqa: E402
import scan  # noqa: E402
import trisauvegardes  # noqa: E402
from test_scan import fichier  # noqa: E402


def inventorier(racine, sortie):
    avant = set(glob.glob(os.path.join(sortie, "fichiers_*.csv.gz")))
    assert scan.main([str(racine), "--sortie", sortie]) == 0
    (nouveau,) = set(glob.glob(os.path.join(sortie, "fichiers_*.csv.gz"))) - avant
    return nouveau


def reecrire(chemin, transformer, nouveau=None):
    with gzip.open(chemin, "rt", encoding="utf-8", newline="") as f:
        rows = list(csv.reader(f, delimiter=";"))
    rows = transformer(rows)
    cible = nouveau or chemin
    with gzip.open(cible, "wt", encoding="utf-8", newline="") as f:
        csv.writer(f, delimiter=";").writerows(rows)
    return cible


@pytest.fixture
def deux(tmp_path, monkeypatch):
    """A = « MyBook », B = « disque de 1 To ». Tailles choisies pour des totaux lisibles."""
    monkeypatch.setattr(comparer, "SEUIL_UNITE", 1)
    a, b = tmp_path / "A", tmp_path / "B"
    sortie = str(tmp_path / "rapports")
    # A
    fichier(a / "Trié" / "Documents" / "Lettre.docx", 100)          # aussi sur B (casse différente)
    fichier(a / "Trié" / "Documents" / "copie" / "Lettre.docx", 100) # doublon interne de A
    fichier(a / "Trié" / "Vidéos" / "film.mkv", 1000)               # seulement sur A
    fichier(a / "Trié" / "Jeux" / "SteamLibrary" / "jeu.pak", 500)  # jeu retiré : sûr depuis scan 2.4, hors base
    fichier(a / "Trié" / "Documents" / unicodedata.normalize("NFD", "été.txt"), 20)  # sur B en NFC
    fichier(a / "Trié" / "Documents" / "vide.txt", 0)               # ignoré
    fichier(a / "Projet" / "node_modules" / "x.js", 77)             # régénérable sûr : hors base
    fichier(a / "Projet" / "pom.xml", 5)
    # B
    fichier(b / "PC IUT" / "lettre.DOCX", 100)
    fichier(b / "PC IUT" / "été.txt", 20)
    fichier(b / "PC IUT" / "film.mkv", 999)                         # même nom, autre taille
    fichier(b / "PC EntrepriseA" / "projet.zip", 300)                 # seulement sur B
    fichier(b / "PC EntrepriseA" / "node_modules" / "x.js", 77)       # régénérable sûr des deux côtés
    ia, ib = inventorier(a, sortie), inventorier(b, sortie)

    class D:
        pass
    d = D()
    d.a, d.b, d.ia, d.ib, d.sortie, d.tmp = a, b, ia, ib, sortie, tmp_path
    return d


# ================================================================ cas nominaux

def test_comparaison_nominale(deux):
    c = comparer.comparer(deux.ia, deux.ib)
    ab, ba = c.ab, c.ba
    # A : base = 100 + 100 + 1000 + 20 + 5 (le vide, node_modules et le jeu retiré exclus)
    assert (ab.base_nb, ab.base_vol) == (5, 1225)
    assert (ab.present_nb, ab.present_vol) == (3, 220)        # les deux Lettre.docx + été.txt
    assert ab.present_distinct == 120                         # Lettre.docx compté une fois
    assert ab.absent_vol == 1005
    assert comparer.NATURE_JEUX not in ab.absent_par_nature
    assert ab.absent_par_nature["Vidéos"] == [1, 1000]
    assert ab.utile_vol == 1225
    # B : base = 100 + 20 + 999 + 300
    assert (ba.base_vol, ba.present_vol, ba.absent_vol) == (1419, 120, 1299)
    # unités
    assert ab.unites[os.path.join("Trié", "Documents").replace(os.sep, "\\")] == [220, 220]
    assert ab.unites["Trié\\Vidéos"] == [1000, 0]
    assert "Trié\\Jeux" not in ab.unites
    assert ba.unites["PC IUT"] == [1119, 120]
    assert ba.unites["PC EntrepriseA"] == [300, 0]
    # structure finale : utile A (1225) + utile B (1419) ; sans doublons, Lettre et été une fois
    assert c.final_tout == 1225 + 1419
    assert c.final_distinct == 1225 + 1419 - 100 - 100 - 20
    assert not c.meme_disque


def test_rapport_et_csv(deux, monkeypatch):
    fichier(deux.b / "=Formule" / "a.txt", 9)
    ib = inventorier(deux.b, deux.sortie)
    c = comparer.comparer(deux.ia, ib)
    md, cs = comparer.ecrire(c, deux.sortie)
    texte = open(md, encoding="utf-8").read()
    for attendu in ("## 1. Les deux inventaires", "## 2. A vers B", "## 3. B vers A", "## 4. Par unité",
                    "## 5. Volume estimé", "contenu non vérifié", "même version du scan",
                    "**N'existe que sur A**", "- Trié\\Vidéos", "- PC EntrepriseA", "comparer.py v1.1"):
        assert attendu in texte, attendu
    assert "COMPARAISON PARTIELLE" not in texte
    with open(cs, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f, delimiter=";"))
    assert rows[0][0] == "Côté"
    assert ["B", "'=Formule", "9", "0", "0.0"] in rows
    assert ["A", "Trié\\Documents", "220", "220", "100.0"] in rows


def test_seuil_absent(deux):
    c = comparer.comparer(deux.ia, deux.ib, seuil_absent=0)
    assert "**N'existe que sur A**" in comparer.rendre_rapport(c)
    assert "- Trié\\Vidéos" not in comparer.rendre_rapport(c)      # 0 % n'est pas < 0 %
    c = comparer.comparer(deux.ia, deux.ib, seuil_absent=100)
    assert "- Trié\\Documents" not in comparer.rendre_rapport(c)   # 100 % n'est pas < 100 %
    assert "- PC IUT" in comparer.rendre_rapport(c)                # 11 % < 100 %


def test_meme_disque_avertissement(deux):
    fichier(deux.a / "nouveau.txt", 3)
    ia2 = inventorier(deux.a, deux.sortie)
    c = comparer.comparer(deux.ia, ia2)
    assert c.meme_disque
    assert "Même disque des deux côtés" in comparer.rendre_rapport(c)
    assert c.ba.absent_vol == 3


def test_disque_avec_erreurs_comparaison_partielle(deux, monkeypatch):
    vrai = os.scandir
    monkeypatch.setattr(scan.os, "scandir", lambda c: (_ for _ in ()).throw(PermissionError(13, "x"))
                        if str(c).endswith("PC EntrepriseA") else vrai(c))
    ib = inventorier(deux.b, deux.sortie)
    monkeypatch.undo()
    c = comparer.comparer(deux.ia, ib)
    texte = comparer.rendre_rapport(c)
    assert "COMPARAISON PARTIELLE" in texte and "- PC EntrepriseA" in texte
    assert c.b.partiel and not c.a.partiel


def test_rien_d_autre_n_est_ouvert_que_les_deux_inventaires(deux, monkeypatch):
    permis = {os.path.realpath(deux.ia), os.path.realpath(deux.ib)}
    sortie = os.path.realpath(deux.sortie)
    vrai_open, vrai_gz = builtins.open, gzip.open

    def garde(chemin, *a, **k):
        if isinstance(chemin, (str, os.PathLike)):
            p = os.path.realpath(os.fspath(chemin))
            if p not in permis and not p.startswith(sortie + os.sep):
                raise AssertionError(f"ouverture interdite : {p}")
            if p.startswith(sortie + os.sep) and p not in permis and "w" not in (a[0] if a else k.get("mode", "r")) \
                    and "x" not in (a[0] if a else k.get("mode", "r")):
                raise AssertionError(f"lecture interdite : {p}")
        return vrai_open(chemin, *a, **k)
    monkeypatch.setattr(builtins, "open", garde)
    monkeypatch.setattr(io, "open", garde)
    assert comparer.main([deux.ia, deux.ib, "--sortie", deux.sortie]) == 0


def test_main_et_rapport_jamais_ecrase(deux, capsys, monkeypatch):
    class Fige(comparer._dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, 18, 12, 0, 0)
    monkeypatch.setattr(comparer._dt, "datetime", Fige)
    assert comparer.main([deux.ia, deux.ib, "--sortie", deux.sortie]) == 0
    assert comparer.main([deux.ia, deux.ib, "--sortie", deux.sortie]) == 0
    assert sorted(os.path.basename(p) for p in glob.glob(os.path.join(deux.sortie, "comparaison_*.md"))) == [
        "comparaison_20261218_120000.md", "comparaison_20261218_120000_1.md"]
    assert "A vers B" in capsys.readouterr().out


def test_menu_etape_7_et_commande(deux):
    assert trisauvegardes.main(["comparer", deux.ia, deux.ib, "--sortie", deux.sortie]) == 0
    assert trisauvegardes.ETAPES["7"][0] == "comparer"


def test_assistant(deux, monkeypatch):
    monkeypatch.setattr(scan, "_sortie_defaut", lambda: deux.sortie)
    dispo = comparer.inventaires_disponibles(deux.sortie)
    assert len(dispo) == 2
    reponses = iter(["7", "1", "2", "", "o"])
    assert trisauvegardes.main([], entree=lambda q="": next(reponses)) == 0
    assert glob.glob(os.path.join(deux.sortie, "comparaison_*.md"))


def test_assistant_abandons(deux, monkeypatch):
    monkeypatch.setattr(scan, "_sortie_defaut", lambda: deux.sortie)
    for reps in (["", ], ["1", ""], ["1", "2", "", "n"]):
        it = iter(reps)
        assert comparer.main([], entree=lambda q="": next(it)) == 1
    assert not glob.glob(os.path.join(deux.sortie, "comparaison_*"))


# ================================================================ refus

def _fin(rows):
    return rows[-1]


@pytest.mark.parametrize("cas,motif", [
    ("tronque", "sans ligne de contrôle"),
    ("totaux", "totaux"),
    ("entete", "en-tête"),
    ("format", "format inconnu"),
    ("interrompu", "scan INTERROMPU \\(partiel\\)"),
    ("statut", "statut inconnu"),
    ("apres", "après la ligne de contrôle"),
    ("champs", "champs au lieu de"),
    ("taille", "taille illisible"),
    ("negative", "taille négative"),
    ("json", "ligne de contrôle illisible"),
])
def test_refus_inventaire_abime(deux, cas, motif):
    def abimer(rows):
        if cas == "tronque":
            return rows[:-1]
        if cas == "totaux":
            rows[-1][2] = str(int(rows[-1][2]) + 1)
        elif cas == "entete":
            rows[0][1] = "Fichier"
        elif cas == "format":
            info = json.loads(rows[-1][4])
            info["format"] = 2
            rows[-1][4] = json.dumps(info)
        elif cas == "interrompu":
            rows[-1][5] = "INTERROMPU"
        elif cas == "statut":
            rows[-1][5] = "BIZARRE"
        elif cas == "apres":
            rows.append(rows[1])
        elif cas == "champs":
            rows[1] = rows[1][:5]
        elif cas == "taille":
            rows[1][2] = "beaucoup"
        elif cas == "negative":
            rows[1][2] = "-1"
        elif cas == "json":
            rows[-1][4] = "{pas du json"
        return rows
    mauvais = reecrire(deux.ib, abimer, str(deux.tmp / "abime.csv.gz"))
    with pytest.raises(comparer.Refus, match=motif):
        comparer.comparer(deux.ia, mauvais)
    assert comparer.main([deux.ia, mauvais, "--sortie", deux.sortie]) == 1
    assert not glob.glob(os.path.join(deux.sortie, "comparaison_*"))


def test_refus_meme_fichier(deux):
    with pytest.raises(comparer.Refus, match="même fichier"):
        comparer.comparer(deux.ia, deux.ia)


def test_refus_gzip_abime_absent_vide(deux):
    tronque = str(deux.tmp / "coupe.csv.gz")
    data = open(deux.ib, "rb").read()
    open(tronque, "wb").write(data[: len(data) // 2])
    with pytest.raises(comparer.Refus, match="illisible|tronqué"):
        comparer.comparer(deux.ia, tronque)
    pas_gz = str(deux.tmp / "texte.csv.gz")
    open(pas_gz, "w").write("Dossier;Nom\n")
    with pytest.raises(comparer.Refus, match="illisible"):
        comparer.comparer(deux.ia, pas_gz)
    vide = str(deux.tmp / "vide.csv.gz")
    with gzip.open(vide, "wt") as f:
        f.write("")
    with pytest.raises(comparer.Refus, match="vide"):
        comparer.comparer(deux.ia, vide)
    with pytest.raises(comparer.Refus, match="introuvable"):
        comparer.comparer(deux.ia, str(deux.tmp / "absent.csv.gz"))


def test_refus_inventaire_partiel_de_scan(deux, monkeypatch):
    import signal
    if os.name == "nt":
        pytest.skip("signal simulé : POSIX")
    for i in range(5):
        fichier(deux.b / "X" / f"f{i}.txt")
    vrai = scan.classer_entree
    compte = {"n": 0}

    def classe(e):
        compte["n"] += 1
        if compte["n"] == 2:
            os.kill(os.getpid(), signal.SIGINT)
        return vrai(e)
    monkeypatch.setattr(scan, "classer_entree", classe)
    assert scan.main([str(deux.b), "--sortie", deux.sortie]) == 130
    monkeypatch.undo()
    (partiel,) = glob.glob(os.path.join(deux.sortie, "*_PARTIEL.csv.gz"))
    with pytest.raises(comparer.Refus, match="scan INTERROMPU \\(partiel\\)"):
        comparer.comparer(deux.ia, partiel)


def test_arguments_invalides(deux, capsys):
    assert comparer.main([deux.ia]) == 1
    assert comparer.main([deux.ia, deux.ib, "--seuil-absent", "150"]) == 1
    assert "entre 0 et 100" in capsys.readouterr().err


def test_sortie_impossible(deux, capsys):
    bloque = deux.tmp / "bloque"
    bloque.write_text("x")
    assert comparer.main([deux.ia, deux.ib, "--sortie", str(bloque / "r")]) == 1
    assert "impossible d'écrire" in capsys.readouterr().err


# ================================================================ unités internes

def test_cles_premiere_fois():
    from array import array
    c = comparer.Cles(array("Q", [5, 1, 5, 3]))
    assert list(c.v) == [1, 3, 5, 5]
    assert c.contient(3) and not c.contient(4)
    assert c.premiere_fois(5) and not c.premiere_fois(5) and not c.premiere_fois(4)
    c.remettre()
    assert c.premiere_fois(5)


def test_nature_et_base():
    assert comparer.nature(f"à confirmer : {scan.R_JEUX}", "Autres") == comparer.NATURE_JEUX
    assert comparer.nature(f"à confirmer : {scan.R_IDE}", "Code / développement") == comparer.NATURE_A_CONFIRMER
    assert comparer.nature("", "Photos") == "Photos"
    assert comparer.dans_la_base(1, f"à confirmer : {scan.R_JEUX}")
    assert not comparer.dans_la_base(1, f"sûr : {scan.R_NODE}")
    assert not comparer.dans_la_base(0, "")
    assert comparer.est_utile(1, "") and not comparer.est_utile(1, f"à confirmer : {scan.R_JEUX}")


def test_versions_de_scan_differentes_avertissement(deux, monkeypatch):
    """Relecture hostile du cycle 5b : un inventaire 2.3 face à un 2.4 est signalé en tête."""
    monkeypatch.setattr(scan, "VERSION", "2.3")
    ia = inventorier(deux.a, deux.sortie)
    monkeypatch.undo()
    c = comparer.comparer(ia, deux.ib)
    md, cs = comparer.ecrire(c, deux.sortie)
    assert "versions du scan différentes" in open(md, encoding="utf-8").read()
    c = comparer.comparer(deux.ia, deux.ib)
    md, cs = comparer.ecrire(c, deux.sortie)
    assert "versions du scan différentes" not in open(md, encoding="utf-8").read()
