"""Tests des règles de rangement (cycle 4a) et de la non-régression sans règles."""
import builtins
import csv
import io
import os
import random
import re
import sys

import pytest

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(ICI))
sys.path.insert(0, ICI)
import plan  # noqa: E402
import reference  # noqa: E402
import scan  # noqa: E402
from test_plan import fichier, lire_plan, verifier_invariant  # noqa: E402

SEP = os.sep


def j(*m):
    return SEP.join(m)


def c(*m):
    return "\\".join(m)


@pytest.fixture
def disque(tmp_path):
    r = tmp_path / "disque"
    r.mkdir()
    return r


@pytest.fixture
def sortie(tmp_path):
    return tmp_path / "rapports"


def regles_csv(tmp_path, lignes, nom="regles.csv", entete=("Source", "Destination"), bom=True):
    chemin = tmp_path / nom
    with open(chemin, "w", encoding="utf-8-sig" if bom else "utf-8", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(entete)
        w.writerows(lignes)
    return str(chemin)


def lancer(racine, sortie, lignes_regles=None, tmp=None, **kw):
    res = scan.scanner(str(racine))
    regles = None
    if lignes_regles is not None:
        chemin = regles_csv(tmp, lignes_regles)
        regles = plan.resoudre_regles(res, plan.lire_fichier_regles(chemin))
    md, cs, bilan = plan.faire_plan(res, str(sortie), regles=regles, nom_regles="regles.csv", **kw)
    return res, md, cs, bilan, lire_plan(cs, bilan)


def par_source(lignes):
    return {l["Source"]: l for l in lignes}


def projet(base):
    fichier(base / "package.json", 2)
    fichier(base / "src" / "app.ts", 40)
    fichier(base / "node_modules" / "x" / "i.js", 500)
    fichier(base / "node_modules" / "x" / ".git" / "HEAD", 3)   # île non régénérable
    fichier(base / "LISEZMOI.txt", 5)


# ================================================================ non-régression sans règles

def _normaliser_md(texte, racine):
    texte = texte.replace(str(racine), "<RACINE>")
    return re.sub(r"^\*plan\.py v.*$", "<EN-TETE>", texte, flags=re.M)


@pytest.mark.parametrize("avec,nom", [(False, "reference_v12"), (True, "reference_v12_avec_regen")])
def test_sans_regles_identique_a_la_v12(tmp_path, avec, nom):
    racine = tmp_path / "disque"
    racine.mkdir()
    reference.construire(str(racine))
    res = scan.scanner(str(racine))
    md, cs, bilan = plan.faire_plan(res, str(tmp_path / "out"), avec_regen=avec)
    with open(cs, encoding="utf-8-sig", newline="") as f:
        lignes = list(csv.reader(f, delimiter=";"))
    fin = lignes.pop()
    assert fin[0] == plan.LIGNE_FIN and len(fin) == 11 and fin[10] == ""
    with open(os.path.join(ICI, "donnees", nom + ".csv"), encoding="utf-8", newline="") as f:
        attendu = list(csv.reader(f, delimiter=";"))
    assert fin[1] == "FIN" and fin[6] == "COMPLET" and "règles" not in fin[7]
    assert int(fin[2]) == sum(int(l[2]) for l in attendu[1:])
    assert int(fin[9]) == sum(int(l[9]) for l in attendu[1:])
    assert lignes[0][:10] == attendu[0] and lignes[0][10] == "Règle"
    obtenu = []
    for l in lignes[1:]:
        assert len(l) == 11 and l[10] == ""
        obtenu.append([l[0].replace(SEP, "/")] + l[1:10])
    assert obtenu == attendu[1:]
    assert not any(l[8].startswith(plan.NON_CLASSE) for l in lignes[1:])
    with open(os.path.join(ICI, "donnees", nom + ".md"), encoding="utf-8") as f:
        assert _normaliser_md(open(md, encoding="utf-8").read(), racine) == f.read()


@pytest.mark.parametrize("graine", [1, 2, 3])
def test_sans_regles_identique_a_la_v12_aleatoire(tmp_path, graine):
    racine = tmp_path / "disque"
    racine.mkdir()
    reference.construire_aleatoire(str(racine), graine)
    res = scan.scanner(str(racine))
    _, cs, bilan = plan.faire_plan(res, str(tmp_path / "out"))
    with open(cs, encoding="utf-8-sig", newline="") as f:
        lignes = list(csv.reader(f, delimiter=";"))[:-1]
    with open(os.path.join(ICI, "donnees", f"reference_v12_alea{graine}.csv"), encoding="utf-8", newline="") as f:
        attendu = list(csv.reader(f, delimiter=";"))
    assert [[l[0].replace(SEP, "/")] + l[1:10] for l in lignes] == attendu
    assert all(l[10] == "" for l in lignes[1:])


# ================================================================ sémantique

def test_heritage_imbrication_et_non_classe(disque, sortie, tmp_path):
    sv = disque / "Sauvegardes"
    projet(sv / "PC" / "2023" / "clientb" / "facture")
    projet(sv / "PC" / "2023" / "clientb" / "facture-api")
    fichier(sv / "PC" / "2023" / "clientb" / "note.txt", 7)
    fichier(sv / "PC" / "2023" / "Documents" / "Perso" / "banque" / "releve.pdf", 9)
    fichier(sv / "PC" / "2023" / "Documents" / "Perso" / "divers.txt", 9)
    fichier(sv / "Autre" / "x.doc", 4)
    fichier(sv / "PC" / "2023" / "bureau.lnk", 1)   # sinon la règle du poste ne capterait rien
    regles = [
        ["Sauvegardes/PC/2023", "Travail/EntrepriseA/Poste/2023"],
        ["Sauvegardes\\PC\\2023\\clientb", "Travail\\EntrepriseA\\Projets\\ClientA-CLIENTB\\2023"],
        ["sauvegardes\\pc\\2023\\CLIENTB\\FACTURE", "Travail\\EntrepriseA\\Projets\\PRJ"],   # casse
        ["Sauvegardes\\PC\\2023\\Documents\\Perso", "Perso\\À trier\\EntrepriseA 2023"],
        ["Sauvegardes\\PC\\2023\\Documents\\Perso\\banque", "Perso\\Administratif\\Banque"],
    ]
    res, md, cs, bilan, lignes = lancer(disque, sortie, regles, tmp_path)
    assert plan.statut(bilan) == "COMPLET", bilan.statut_raisons
    verifier_invariant(res, bilan, lignes)
    L = par_source(lignes)
    jb = j("Sauvegardes", "PC", "2023", "clientb", "facture")
    assert L[j(jb, "src", "app.ts")]["Cible"] == c("Travail", "EntrepriseA", "Projets", "PRJ", "src", "app.ts")
    assert L[j(jb, "src", "app.ts")]["Règle"] == jb
    api = j("Sauvegardes", "PC", "2023", "clientb", "facture-api", "src", "app.ts")
    assert L[api]["Cible"] == c("Travail", "EntrepriseA", "Projets", "ClientA-CLIENTB", "2023", "facture-api", "src", "app.ts")
    assert L[j("Sauvegardes", "PC", "2023", "clientb", "note.txt")]["Cible"] == \
        c("Travail", "EntrepriseA", "Projets", "ClientA-CLIENTB", "2023", "note.txt")
    # île .git sous node_modules : copiée à sa place, dans la règle
    ile = L[j(jb, "node_modules", "x", ".git", "HEAD")]
    assert ile["Cible"] == c("Travail", "EntrepriseA", "Projets", "PRJ", "node_modules", "x", ".git", "HEAD")
    # régénérable : ligne agrégée, colonne Règle remplie
    agr = L[j(jb, "node_modules")]
    assert agr["Décision"] == plan.D_REGEN and agr["Règle"] == jb
    assert L[j("Sauvegardes", "PC", "2023", "Documents", "Perso", "banque", "releve.pdf")]["Cible"] == \
        c("Perso", "Administratif", "Banque", "releve.pdf")
    assert L[j("Sauvegardes", "PC", "2023", "Documents", "Perso", "divers.txt")]["Cible"] == \
        c("Perso", "À trier", "EntrepriseA 2023", "divers.txt")
    autre = L[j("Sauvegardes", "Autre", "x.doc")]
    assert autre["Cible"].startswith(plan.NON_CLASSE + "\\") and autre["Règle"] == ""
    texte = open(md, encoding="utf-8").read()
    assert "## 8. Couverture des règles" in texte and "Règles imbriquées" in texte
    assert "Non classé" in texte and "≈ 240" in texte
    fin = open(cs, encoding="utf-8-sig").read().splitlines()[-1]
    assert "règles : 5 (empreinte " in fin


def test_avec_regenerable_en_place(disque, sortie, tmp_path):
    projet(disque / "S" / "PC" / "p")
    fichier(disque / "S" / "PC" / "pagefile.sys", 11)
    res, md, cs, bilan, lignes = lancer(disque, sortie, [["S\\PC", "Travail\\X"]], tmp_path, avec_regen=True)
    verifier_invariant(res, bilan, lignes)
    L = par_source(lignes)
    assert L[j("S", "PC", "p", "node_modules", "x", "i.js")]["Cible"] == c("Travail", "X", "p", "node_modules", "x", "i.js")
    assert L[j("S", "PC", "pagefile.sys")]["Cible"] == c("Travail", "X", "pagefile.sys")


def test_fichier_systeme_et_illisible_sous_regle(disque, sortie, tmp_path, monkeypatch):
    fichier(disque / "S" / "PC" / "pagefile.sys", 11)
    fichier(disque / "S" / "PC" / "Privé" / "a.doc", 3)
    fichier(disque / "S" / "PC" / "ok.doc", 3)
    vrai = os.scandir

    def faux(ch):
        if str(ch).endswith("Privé"):
            raise PermissionError(13, "refus")
        return vrai(ch)

    monkeypatch.setattr(scan.os, "scandir", faux)
    res, md, cs, bilan, lignes = lancer(disque, sortie, [["S\\PC", "Travail\\X"]], tmp_path)
    L = par_source(lignes)
    assert L[j("S", "PC", "pagefile.sys")]["Règle"] == j("S", "PC")
    assert L[j("S", "PC", "Privé")]["Règle"] == j("S", "PC") and bilan.incomplet()
    verifier_invariant(res, bilan, lignes)


def test_noms_a_assainir_sous_une_destination(disque, sortie, tmp_path):
    if os.name == "nt":
        pytest.skip("noms interdits sous Windows")
    fichier(disque / "S" / "PC" / "a:b" / "f?.txt", 3)
    res, md, cs, bilan, lignes = lancer(disque, sortie, [["S\\PC", "Perso\\PC"]], tmp_path)
    l = [x for x in lignes if x["Cible"]][0]
    assert l["Cible"].startswith("Perso\\PC\\a_b~") and plan.X_RENOMME in l["Détail"]
    assert plan.statut(bilan) == "COMPLET"


# ================================================================ conflits entre règles (B2)

def test_destinations_imbriquees_sans_conflit(disque, sortie, tmp_path):
    fichier(disque / "S" / "EntrepriseA" / "Career" / "cv.pdf", 3)
    fichier(disque / "S" / "Bayonne" / "Bonita" / "cv2.pptx", 3)
    res, md, cs, bilan, lignes = lancer(disque, sortie, [
        ["S\\EntrepriseA\\Career", "Travail\\EntrepriseA\\Career"],
        ["S\\Bayonne\\Bonita", "Travail\\EntrepriseA\\Career\\Bonita, again !"]], tmp_path)
    assert plan.statut(bilan) == "COMPLET", bilan.statut_raisons
    verifier_invariant(res, bilan, lignes)


@pytest.mark.parametrize("nature", ["dossier", "fichier"])
def test_conflit_entre_regles(disque, sortie, tmp_path, nature):
    if nature == "dossier":
        fichier(disque / "S" / "A" / "Bonita, again !" / "x.txt", 3)
    else:
        fichier(disque / "S" / "A" / "Bonita, again !", 3)
    fichier(disque / "S" / "B" / "cv.pptx", 3)
    res, md, cs, bilan, lignes = lancer(disque, sortie, [
        ["S\\A", "Travail\\EntrepriseA\\Career"],
        ["S\\B", "Travail\\EntrepriseA\\Career\\Bonita, again !"]], tmp_path)
    assert bilan.incomplet() and bilan.conflits_regles
    assert not any("~" in l["Cible"] for l in lignes)
    verifier_invariant(res, bilan, lignes)
    assert "conflit entre règles" in open(md, encoding="utf-8").read()


def test_conflit_sur_un_ancetre_de_destination(disque, sortie, tmp_path):
    fichier(disque / "S" / "A" / "Projets", 3)            # un fichier nommé comme l'ancêtre
    fichier(disque / "S" / "B" / "y.txt", 3)
    res, md, cs, bilan, lignes = lancer(disque, sortie, [
        ["S\\A", "Travail\\C"], ["S\\B", "Travail\\C\\Projets\\X"]], tmp_path)
    assert bilan.incomplet() and bilan.conflits_regles
    assert not any("~" in l["Cible"] for l in lignes)
    verifier_invariant(res, bilan, lignes)
    section = open(md, encoding="utf-8").read().split("## 7.")[1]
    assert "conflit entre règles" in section and "Aucun." not in section.split("## 8.")[0]


def test_regle_videe_par_ses_sous_regles_incomplet(disque, sortie, tmp_path):
    fichier(disque / "S" / "A" / "B" / "f.txt", 3)
    res, md, cs, bilan, lignes = lancer(disque, sortie, [
        ["S\\A", "Travail\\A"], ["S\\A\\B", "Travail\\B"]], tmp_path)
    assert bilan.incomplet() and [r.source for r in bilan.regles_vides] == [j("S", "A")]
    assert "(vide)" in open(md, encoding="utf-8").read()


# ================================================================ erreurs (aucun plan)

def _main_erreurs(disque, sortie, tmp_path, lignes, capsys, **kw):
    chemin = regles_csv(tmp_path, lignes, **kw)
    code = plan.main([str(disque), "--sortie", str(sortie), "--regles", chemin])
    err = capsys.readouterr().err
    assert code == 1
    assert not os.path.exists(sortie) or not [n for n in os.listdir(sortie) if n.startswith("plan_")]
    return err


def test_erreurs_de_destination_avant_le_passage_1(disque, sortie, tmp_path, capsys, monkeypatch):
    fichier(disque / "S" / "a" / "f.txt", 1)
    appels = {"n": 0}
    vrai = scan.scanner

    def compte(*a, **k):
        appels["n"] += 1
        return vrai(*a, **k)

    monkeypatch.setattr(scan, "scanner", compte)
    err = _main_erreurs(disque, sortie, tmp_path, [
        ["S\\zz", "travail\\a:b"],          # source absente ET destination fausse : la destination est signalée
        ["S\\a", "Travail\\CON"],
        ["S\\a", "Perso\\a:b"],
        ["S\\a", "\\Travail\\X"],
        ["S\\a", "Travail\\..\\X"],
        ["S\\a", "Travail\\X\\"],
        ["#S\\a", "Perso\\Commentée"],
    ], capsys)
    assert appels["n"] == 0                        # aucun passage 1 lancé
    lignes = [l for l in err.splitlines() if l.strip().startswith("- ligne")]
    attendus = {2: "orthographe exacte", 3: "nom invalide", 4: "nom invalide", 5: "mal formée",
                6: "mal formée", 7: "mal formée", 8: "ligne commentée"}
    for n, motif in attendus.items():
        assert any(l.strip().startswith(f"- ligne {n} :") and motif in l for l in lignes), (n, lignes)


def test_erreurs_de_source_listees_en_une_fois(disque, sortie, tmp_path, capsys):
    fichier(disque / "S" / "PC" / "a" / "f.txt", 1)
    fichier(disque / "S" / "PC" / "b" / "g.txt", 1)
    projet(disque / "S" / "PC" / "p")
    err = _main_erreurs(disque, sortie, tmp_path, [
        ["S\\PC\\inexistant\\x", "Travail\\A"],
        ["S\\PC\\a", "Travail\\B"],
        ["S/PC/A", "Travail\\C"],
        ["S\\PC\\p\\node_modules", "Travail\\N"],
        ["S\\PC\\p\\node_modules\\x", "Travail\\N2"],
    ], capsys)
    lignes = [l.strip() for l in err.splitlines() if l.strip().startswith("- ligne")]
    attendus = {2: "plus long début existant : « S\\PC »", 5: "régénérable", 6: "régénérable"}
    for n, motif in attendus.items():
        assert any(l.startswith(f"- ligne {n} :") and motif in l for l in lignes), (n, lignes)
    assert any(l.startswith("- lignes 3, 4 :") and "même source" in l for l in lignes), lignes


def test_sources_mal_formees_avant_le_passage_1(disque, sortie, tmp_path, capsys):
    fichier(disque / "S" / "PC" / "a" / "f.txt", 1)
    err = _main_erreurs(disque, sortie, tmp_path, [
        ["", "Travail\\Vide"], [".", "Travail\\Point"], ["D:\\S\\PC", "Travail\\Lecteur"],
        ["\\S\\PC", "Travail\\Sep"], ["S\\\\PC", "Travail\\Double"], ["S\\PC\\", "Travail\\Fin"],
        ["S\\PC\\..\\PC", "Travail\\PointPoint"]], capsys)
    lignes = [l.strip() for l in err.splitlines() if l.strip().startswith("- ligne")]
    for n in range(2, 9):
        assert any(l.startswith(f"- ligne {n} :") and "source mal formée" in l for l in lignes), (n, lignes)


def test_destinations_identiques_et_casse(disque, sortie, tmp_path, capsys):
    fichier(disque / "S" / "a" / "f", 1)
    fichier(disque / "S" / "b" / "g", 1)
    fichier(disque / "S" / "c" / "h", 1)
    err = _main_erreurs(disque, sortie, tmp_path, [
        ["S\\a", "Travail\\X"], ["S\\b", "Travail\\x"],
        ["S\\c", "Travail\\EntrepriseA\\Y"]], capsys)
    assert "même destination" in err
    err = _main_erreurs(disque, sortie, tmp_path, [
        ["S\\a", "Travail\\EntrepriseA\\A"], ["S\\b", "Travail\\entreprisea\\B"]], capsys)
    assert "ne diffèrent que par la casse" in err


@pytest.mark.skipif(os.name == "nt", reason="dossiers ne différant que par la casse : Linux")
def test_source_ambigue(disque, sortie, tmp_path, capsys):
    fichier(disque / "S" / "Photos" / "a", 1)
    fichier(disque / "S" / "photos" / "b", 1)
    err = _main_erreurs(disque, sortie, tmp_path, [["S\\PHOTOS", "Perso\\P"]], capsys)
    assert "ambiguë" in err


def test_source_nfd(disque, sortie, tmp_path):
    nfd = scan.unicodedata.normalize("NFD", "Vidéos")
    fichier(disque / "S" / nfd / "a.mp4", 1)
    res, md, cs, bilan, lignes = lancer(disque, sortie, [["S\\Vidéos", "Perso\\Vidéos"]], tmp_path)
    assert lignes[0]["Cible"] == c("Perso", "Vidéos", "a.mp4") and lignes[0]["Règle"] == j("S", nfd)


def test_formats_refuses(disque, sortie, tmp_path, capsys):
    fichier(disque / "S" / "a" / "f", 1)
    # encodage Windows-1252
    p = tmp_path / "ansi.csv"
    p.write_bytes("Source;Destination\r\nS\\a;Perso\\Élément\r\n".encode("cp1252"))
    assert plan.main([str(disque), "--sortie", str(sortie), "--regles", str(p)]) == 1
    assert "UTF-8" in capsys.readouterr().err
    # virgule
    p2 = tmp_path / "virgule.csv"
    p2.write_text("Source,Destination\nS\\a,Perso\\A\n", encoding="utf-8")
    assert plan.main([str(disque), "--sortie", str(sortie), "--regles", str(p2)]) == 1
    assert "point-virgule" in capsys.readouterr().err
    # en-tête en double / absent
    for entete in (("Source", "Destination", "Destination"), ("Src", "Destination")):
        _main_erreurs(disque, sortie, tmp_path, [["S\\a", "Perso\\A", ""]], capsys, entete=entete)
    # aucune règle active
    err = _main_erreurs(disque, sortie, tmp_path, [["S\\a", ""]], capsys)
    assert "aucune règle active" in err
    # fichier de règles sur le disque analysé
    sur_disque = regles_csv(disque, [["S\\a", "Perso\\A"]])
    assert plan.main([str(disque), "--sortie", str(sortie), "--regles", sur_disque]) == 1
    assert "sur le disque analysé" in capsys.readouterr().err


def test_tolerance_excel(disque, sortie, tmp_path):
    fichier(disque / "S" / "a b" / "f.txt", 1)
    fichier(disque / "S" / "c" / "g.txt", 1)
    p = tmp_path / "excel.csv"
    p.write_bytes(("\ufeffRemarque;Source;Destination;Volume;;\r\n"
                   ";;;;;\r\n"
                   "x;\"S\\a b\";\"Perso\\A; B\";12;;\r\n"
                   "y;#S\\c;;;;\r\n"
                   "z;S\\c\r\n").encode("utf-8"))
    actives = plan.lire_fichier_regles(str(p))
    assert actives == [(3, "S\\a b", "Perso\\A; B", False)]
    res = scan.scanner(str(disque))
    with pytest.raises(plan.ErreurRegles):   # « ? » est interdit sous Windows
        plan.resoudre_regles(res, [(3, "S\\a b", "Perso\\A?")])
    regles = plan.resoudre_regles(res, actives)
    assert regles[0].destination == "Perso\\A; B"


def test_ordre_des_lignes_et_empreinte_indifferents(disque, sortie, tmp_path):
    for n in "abcdef":
        fichier(disque / "S" / n / f"{n}.txt", 1)
    lignes = [[f"S\\{n}", f"Perso\\{n.upper()}"] for n in "abcdef"]
    res = scan.scanner(str(disque))
    r1 = plan.resoudre_regles(res, plan.lire_fichier_regles(regles_csv(tmp_path, lignes, "a.csv")))
    melange = lignes[:]
    random.Random(3).shuffle(melange)
    r2 = plan.resoudre_regles(res, plan.lire_fichier_regles(
        regles_csv(tmp_path, melange, "b.csv", entete=("Source", "Destination"), bom=False)))
    assert plan.empreinte_regles(r1) == plan.empreinte_regles(r2)
    _, cs1, _ = plan.faire_plan(res, str(sortie), regles=r1)
    _, cs2, _ = plan.faire_plan(res, str(sortie), regles=r2)
    assert open(cs1, encoding="utf-8-sig").read() == open(cs2, encoding="utf-8-sig").read()


def test_aucune_ouverture_avec_regles(disque, sortie, tmp_path, monkeypatch):
    projet(disque / "S" / "PC" / "p")
    chemin = regles_csv(tmp_path, [["S\\PC", "Travail\\PC"]])
    racine = os.path.realpath(str(disque))
    vrai_open, vrai_os_open = builtins.open, os.open

    def garde(ch, *a, **k):
        if isinstance(ch, (str, bytes, os.PathLike)) and \
                os.path.realpath(os.fsdecode(ch)).startswith(racine + os.sep):
            raise AssertionError(f"ouverture interdite : {ch}")
        return vrai_open(ch, *a, **k)

    def garde_os(ch, *a, **k):
        if os.path.realpath(os.fsdecode(ch)).startswith(racine + os.sep):
            raise AssertionError(f"ouverture interdite : {ch}")
        return vrai_os_open(ch, *a, **k)

    monkeypatch.setattr(builtins, "open", garde)
    monkeypatch.setattr(io, "open", garde)
    monkeypatch.setattr(os, "open", garde_os)
    assert plan.main([str(disque), "--sortie", str(sortie), "--regles", chemin]) == 0


@pytest.mark.parametrize("graine", range(10))
def test_invariant_regles_aleatoires(tmp_path, graine):
    rnd = random.Random(100 + graine)
    racine = tmp_path / "d"
    noms = ["Users", "moi", "Documents", "Pictures", "Desktop", "AppData", "node_modules", ".git",
            "src", "Perso", "banque", "Photos", "2020-01-02", "2021-03-04", "proj", "x", "Sauvegardes"]
    for _ in range(rnd.randint(20, 60)):
        ch = racine.joinpath(*[rnd.choice(noms) for _ in range(rnd.randint(1, 5))])
        f = ch / rnd.choice(["a.jpg", "b.txt", "package.json", "c.mp4", "pagefile.sys", "d.js"])
        if f.exists():
            continue
        try:
            fichier(f, rnd.randint(0, 900))
        except (OSError, NotADirectoryError):
            continue
    if not racine.exists():
        racine.mkdir()
    res = scan.scanner(str(racine))
    candidats = []
    for i, d in enumerate(res.dossiers):
        if i == 0:
            continue
        p, ok = i, True
        while p is not None:
            if res.dossiers[p].regen_niveau == scan.SUR:
                ok = False
            p = res.dossiers[p].parent
        if ok:
            candidats.append(i)
    rnd.shuffle(candidats)
    lignes = [["\\".join(plan._rel_parts(res, i, 0)), f"{rnd.choice(plan.PREMIERS_NIVEAUX)}\\R{k}"]
              for k, i in enumerate(candidats[:rnd.randint(1, 6)])]
    if not lignes:
        return
    regles = plan.resoudre_regles(res, plan.lire_fichier_regles(regles_csv(tmp_path, lignes)))
    for avec in (False, True):
        md, cs, bilan = plan.faire_plan(res, str(tmp_path / "r"), avec_regen=avec, regles=regles)
        lu = lire_plan(cs, bilan)
        # seules causes d'INCOMPLET admises ici : règle vide ou conflit entre règles
        assert all(("règles" in r) for r in bilan.statut_raisons), bilan.statut_raisons
        verifier_invariant(res, bilan, lu)


# ================================================================ squelette

def test_squelette(disque, sortie, monkeypatch):
    monkeypatch.setattr(plan, "SQUELETTE_SEUIL", 1)
    u = disque / "Sauvegardes" / "PC" / "2023-04-27"
    for d in ("Desktop", "Documents", "Pictures"):
        fichier(u / "Users" / "moi" / d / "a.txt", 5)
    fichier(u / "Users" / "moi" / "AppData" / "x.ini", 5)
    fichier(u / "Users" / "moi" / "Documents" / "a" / "b" / "c" / "d" / "e" / "f" / "profond.txt", 5)
    projet(u / "proj")
    fichier(disque / "Sauvegardes" / "PC" / "2020-10-20" / "z.txt", 1)
    assert plan.main([str(disque), "--sortie", str(sortie), "--squelette"]) == 0
    noms = os.listdir(sortie)
    assert len(noms) == 1 and noms[0].startswith("regles_squelette_") and noms[0].endswith(".csv")
    with open(os.path.join(sortie, noms[0]), encoding="utf-8-sig", newline="") as f:
        lignes = list(csv.DictReader(f, delimiter=";"))
    sources = [l["Source"] for l in lignes]
    assert "Sauvegardes\\PC\\2023-04-27" in sources and "Sauvegardes\\PC" in sources
    assert any("unité" in l["Indice"] for l in lignes)
    assert any("profil" in l["Indice"] for l in lignes)
    assert not any("node_modules" in s for s in sources)
    assert all(l["Destination"] == "" for l in lignes)
    assert not any(s.endswith("\\e") or "\\f" in s for s in sources)   # au-delà de la profondeur 5
    # un second squelette (autre horodatage, ou suffixe _1) ne remplace jamais le premier
    assert plan.main([str(disque), "--sortie", str(sortie), "--squelette"]) == 0
    assert len(os.listdir(sortie)) == 2 and noms[0] in os.listdir(sortie)
    # un squelette rempli est directement utilisable
    with open(os.path.join(sortie, noms[0]), encoding="utf-8-sig", newline="") as f:
        lu = list(csv.reader(f, delimiter=";"))
    for l in lu[1:]:
        if l[0] == "Sauvegardes\\PC\\2023-04-27":
            l[1] = "Travail\\EntrepriseA\\Poste\\2023-04-27"
    rempli = os.path.join(str(disque.parent), "rempli.csv")
    with open(rempli, "w", encoding="utf-8-sig", newline="") as f:
        csv.writer(f, delimiter=";").writerows(lu)
    assert plan.main([str(disque), "--sortie", str(sortie), "--regles", rempli]) == 0


def test_squelette_combinaisons_refusees(disque, sortie, tmp_path):
    fichier(disque / "a" / "f", 1)
    chemin = regles_csv(tmp_path, [["a", "Perso\\A"]])
    assert plan.main([str(disque), "--sortie", str(sortie), "--squelette", "--regles", chemin]) == 1
    assert plan.main([str(disque), "--sortie", str(sortie), "--squelette", "--profondeur", "-1"]) == 1


def test_menu_squelette(disque, sortie):
    import trisauvegardes
    fichier(disque / "S" / "PC" / "a.doc", 1)
    rep = iter(["3", str(disque), str(sortie)])
    assert trisauvegardes.main([], entree=lambda invite="": next(rep)) == 0
    assert any(n.startswith("regles_squelette_") for n in os.listdir(sortie))


def test_assistant_avec_regles(disque, sortie, tmp_path):
    fichier(disque / "S" / "PC" / "a.doc", 1)
    chemin = regles_csv(tmp_path, [["S\\PC", "Travail\\PC"]])
    rep = iter([str(disque), str(sortie), "n", "", chemin, "o"])
    assert plan.main([], entree=lambda invite="": next(rep)) == 0
    cs = [n for n in os.listdir(sortie) if n.endswith(".csv")][0]
    assert "Travail\\PC\\a.doc" in open(os.path.join(sortie, cs), encoding="utf-8-sig").read()


# ================================================================ compléments (relectures du code)

def test_section_2_et_ligne_de_controle_avec_regles(disque, sortie, tmp_path):
    fichier(disque / "S" / "A" / "f.txt", 3)
    fichier(disque / "S" / "B" / "g.txt", 5)
    res, md, cs, bilan, lignes = lancer(disque, sortie, [["S\\A", "Travail\\EntrepriseA\\A"]], tmp_path)
    section = open(md, encoding="utf-8").read().split("## 2.")[1].split("## 3.")[0]
    assert "**Travail\\**" in section and "| EntrepriseA |" in section and "Sous-dossier" in section
    assert "**Non classé\\**" in section
    with open(cs, encoding="utf-8-sig", newline="") as f:
        fin = list(csv.reader(f, delimiter=";"))[-1]
    assert len(fin) == 11 and "règles : 1 (empreinte " in fin[7]


def test_chemin_long_sous_regle(disque, sortie, tmp_path, monkeypatch):
    monkeypatch.setattr(plan, "LONGUEUR_ALERTE", 30)
    fichier(disque / "S" / "A" / ("d" * 20) / "f.txt", 1)
    res, md, cs, bilan, lignes = lancer(disque, sortie, [["S\\A", "Travail\\Projet"]], tmp_path)
    assert bilan.nb_longs == 1 and plan.statut(bilan) == "COMPLET"


def test_entete_avec_espaces_et_numeros_de_ligne(tmp_path, disque):
    fichier(disque / "S" / "a" / "f", 1)
    p = tmp_path / "r.csv"
    p.write_text(' Source ; Destination \n"S\\a\nsuite";Perso\\A\nS\\a;travail\\X\n', encoding="utf-8")
    with pytest.raises(plan.ErreurRegles) as e:
        plan.lire_fichier_regles(str(p))
    assert e.value.erreurs[0].startswith("ligne 4 :")      # ligne physique où commence l'enregistrement


def test_csv_casse_et_fichier_vide(tmp_path):
    p = tmp_path / "casse.csv"
    p.write_text('Source;Destination\n"S\\a' + "x" * 200_000 + '\n', encoding="utf-8")
    with pytest.raises(plan.ErreurRegles) as e:
        plan.lire_fichier_regles(str(p))
    assert "mal formé" in e.value.erreurs[0]
    v = tmp_path / "vide.csv"
    v.write_bytes(b"")
    with pytest.raises(plan.ErreurRegles) as e:
        plan.lire_fichier_regles(str(v))
    assert "vide" in e.value.erreurs[0]


def test_destination_nfd_normalisee(disque, sortie, tmp_path):
    fichier(disque / "S" / "a" / "f.txt", 1)
    nfd = scan.unicodedata.normalize("NFD", "Perso\\Vidéos")
    res, md, cs, bilan, lignes = lancer(disque, sortie, [["S\\a", nfd]], tmp_path)
    assert lignes[0]["Cible"] == scan.unicodedata.normalize("NFC", "Perso\\Vidéos\\f.txt")


def test_a_confirmer_sous_regle(disque, sortie, tmp_path):
    fichier(disque / "S" / "PC" / "Users" / "moi" / "AppData" / "Roaming" / "x.ini", 3)
    for d in ("Desktop", "Documents", "Pictures"):
        fichier(disque / "S" / "PC" / "Users" / "moi" / d / "a.txt", 1)
    res, md, cs, bilan, lignes = lancer(disque, sortie, [["S\\PC", "Travail\\Poste"]], tmp_path)
    x = [l for l in lignes if l["Source"].endswith("x.ini")][0]
    assert x["Cible"] == c("Travail", "Poste", "Users", "moi", "AppData", "Roaming", "x.ini")
    assert x["Détail"] == plan.X_A_CONFIRMER


@pytest.mark.skipif(os.name == "nt", reason="source sensible à la casse : Linux")
def test_collision_sans_casse_renommee_dans_une_regle(disque, sortie, tmp_path):
    fichier(disque / "S" / "A" / "Photo.jpg", 3)
    fichier(disque / "S" / "A" / "photo.jpg", 4)
    res, md, cs, bilan, lignes = lancer(disque, sortie, [["S\\A", "Perso\\A"]], tmp_path)
    assert plan.statut(bilan) == "COMPLET"
    assert sum("~" in l["Cible"] for l in lignes) == 1
    verifier_invariant(res, bilan, lignes)


def test_exceptions_et_regles_reserves(disque, sortie, tmp_path, monkeypatch):
    fichier(disque / "S" / "PC" / "Privé" / "a.doc", 3)
    fichier(disque / "S" / "PC" / "ok.doc", 3)
    vrai = os.scandir

    def faux(ch):
        if str(ch).endswith("Privé"):
            raise PermissionError(13, "refus")
        return vrai(ch)

    monkeypatch.setattr(scan.os, "scandir", faux)
    res, md, cs, bilan, lignes = lancer(disque, sortie, [["S\\PC", "Travail\\X"]], tmp_path,
                                        exceptions=["S/PC/Privé"])
    assert plan.statut(bilan) == "COMPLET AVEC RÉSERVES"
    assert par_source(lignes)[j("S", "PC", "Privé")]["Règle"] == j("S", "PC")


def test_code_2_avec_regles(disque, sortie, tmp_path):
    fichier(disque / "S" / "A" / "B" / "f.txt", 3)
    chemin = regles_csv(tmp_path, [["S\\A", "Travail\\A"], ["S\\A\\B", "Travail\\B"]])
    assert plan.main([str(disque), "--sortie", str(sortie), "--regles", chemin]) == 2


def test_options_sans_racine(tmp_path, capsys):
    chemin = regles_csv(tmp_path, [["a", "Perso\\A"]])
    for argv in (["--regles", chemin], ["--avec-regenerable"], ["--sortie", str(tmp_path)],
                 ["--squelette", "--profondeur", "2", "--sortie", str(tmp_path)]):
        assert plan.main(argv) == 1, argv
    assert "indiquez le disque" in capsys.readouterr().err


def test_squelette_sans_racine_lance_son_assistant(disque, sortie):
    fichier(disque / "S" / "PC" / "a.doc", 1)
    rep = iter([str(disque), str(sortie)])
    assert plan.main(["--squelette"], entree=lambda invite="": next(rep)) == 0
    assert any(n.startswith("regles_squelette_") for n in os.listdir(sortie))


def test_squelette_profondeur_seuil_omis_et_ecrasement(disque, sortie, monkeypatch):
    u = disque / "Sauvegardes" / "PC"
    fichier(u / "a" / "b" / "gros.bin", 60 * 1024 * 1024)     # au-dessus du seuil de 50 Mo
    fichier(u / "a" / "b" / "c" / "gros2.bin", 60 * 1024 * 1024)
    fichier(u / "petit" / "f.txt", 10)                          # sous le seuil
    fichier(disque / "#archives" / "x.txt", 1)                  # nom lu comme un commentaire
    res = scan.scanner(str(disque))
    lignes, omis = plan.lignes_squelette(res, profondeur=2)
    sources = {l[0] for l in lignes}
    assert "Sauvegardes\\PC\\a\\b" in sources            # profondeur 2 sous l'unité PC
    assert "Sauvegardes\\PC\\a\\b\\c" not in sources   # profondeur 3
    assert "Sauvegardes\\PC\\petit" not in sources
    assert omis == 1 and not any(s.startswith("#") for s in sources)
    f1, n1, o1 = plan.ecrire_squelette(res, str(sortie), 2)
    f2, n2, o2 = plan.ecrire_squelette(res, str(sortie), 2)    # même horodatage
    assert f1 != f2 and f2.endswith("_1.csv") and n1 == n2


def test_squelette_combinaisons_supplementaires(disque, sortie, tmp_path):
    fichier(disque / "a" / "f", 1)
    exc = tmp_path / "e.txt"
    exc.write_text("x\n", encoding="utf-8")
    assert plan.main([str(disque), "--sortie", str(sortie), "--squelette", "--exceptions", str(exc)]) == 1
    assert plan.main([str(disque), "--sortie", str(sortie), "--squelette", "--avec-regenerable"]) == 1


def test_controles_d_ensemble_avant_le_passage_1(tmp_path):
    p = regles_csv(tmp_path, [["S\\\\a", "Perso\\A"], ["S\\b", "Perso\\A"], ["S\\c", "Perso\\X\\Y"],
                              ["S\\d", "Perso\\x\\Z"]])
    with pytest.raises(plan.ErreurRegles) as e:
        plan.lire_fichier_regles(p)
    texte = "\n".join(e.value.erreurs)
    assert "ligne 2 : source mal formée" in texte
    assert "lignes 2, 3 : même destination" in texte
    assert "ne diffèrent que par la casse" in texte


def test_numero_de_ligne_d_un_enregistrement_sur_plusieurs_lignes(tmp_path):
    p = tmp_path / "r.csv"
    p.write_text('Source;Destination\n"S\\a\nb";travail\\X\n', encoding="utf-8")
    with pytest.raises(plan.ErreurRegles) as e:
        plan.lire_fichier_regles(str(p))
    assert e.value.erreurs[0].startswith("ligne 2 :")


def test_profondeur_sans_racine(disque, sortie, capsys):
    assert plan.main(["--profondeur", "3"]) == 1
    fichier(disque / "Sauvegardes" / "PC" / "a" / "b" / "f.txt", 1)
    rep = iter([str(disque), str(sortie)])
    assert plan.main(["--squelette", "--profondeur", "0"], entree=lambda invite="": next(rep)) == 0
