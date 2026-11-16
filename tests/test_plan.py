"""Tests de plan.py — arborescences fabriquées dans un dossier temporaire."""
import builtins
import csv
import io
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import plan  # noqa: E402
import scan  # noqa: E402

AN_2015 = time.mktime((2015, 6, 1, 12, 0, 0, 0, 0, -1))
SEP = os.sep


def fichier(chemin, taille=10, mtime=AN_2015):
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    with open(chemin, "wb") as f:
        f.write(b"x" * taille)
    os.utime(chemin, (mtime, mtime))


def lancer(racine, sortie, **kw):
    res = scan.scanner(str(racine))
    md, cs, bilan = plan.faire_plan(res, str(sortie), **kw)
    lignes = lire_plan(cs, bilan)
    return res, md, cs, bilan, lignes


def lire_plan(cs, bilan=None):
    """Lit le CSV et vérifie sa dernière ligne de contrôle (statut et totaux)."""
    with open(cs, encoding="utf-8-sig", newline="") as f:
        lignes = list(csv.DictReader(f, delimiter=";"))
    fin = lignes.pop()
    assert fin["Source"] == plan.LIGNE_FIN and fin["Source exacte (hex)"] == "FIN"
    assert int(fin["Fichiers"]) == sum(int(l["Fichiers"]) for l in lignes)
    assert int(fin["Taille"]) == sum(int(l["Taille"]) for l in lignes)
    if bilan is not None:
        assert fin["Décision"] == plan.statut(bilan)
    return lignes


def par_source(lignes):
    return {l["Source"]: l for l in lignes}


def j(*morceaux):
    return SEP.join(morceaux)


def c(*morceaux):
    return "\\".join(morceaux)


@pytest.fixture
def disque(tmp_path):
    r = tmp_path / "disque"
    r.mkdir()
    return r


@pytest.fixture
def sortie(tmp_path):
    return tmp_path / "rapports"


def verifier_invariant(res, bilan, lignes):
    assert sum(int(l["Fichiers"]) for l in lignes) == res.nb_fichiers
    assert sum(int(l["Taille"]) for l in lignes) == res.volume
    for l in lignes:
        if l["Décision"] == plan.D_COPIER:
            assert l["Cible"]
        else:
            assert not l["Cible"]
            assert l["Décision"] in (plan.D_REGEN, plan.D_NON_PLANIFIE, plan.D_ACCEPTE)
    cibles = [scan.unicodedata.normalize("NFC", l["Cible"]).casefold() for l in lignes if l["Cible"]]
    assert len(cibles) == len(set(cibles))


def pc_type(base, compte="moi"):
    """Une copie de PC : profil complet, un projet, une copie de Windows."""
    for d in ("Desktop", "Documents", "Pictures", "Downloads", "Music", "Videos"):
        fichier(base / "Users" / compte / d / "a.txt", 10)
    fichier(base / "Users" / compte / "NTUSER.DAT", 30)
    fichier(base / "Users" / compte / "AppData" / "Local" / "Temp" / "t.tmp", 100)
    fichier(base / "Users" / compte / "AppData" / "Roaming" / "app" / "conf.ini", 20)
    fichier(base / "Users" / compte / "Pictures" / "Vacances" / "p.jpg", 5000)
    fichier(base / "Users" / compte / "Favorites" / "lien.url", 1)
    fichier(base / "Users" / "desktop.ini", 1)
    fichier(base / "projets" / "site" / "package.json", 2)
    fichier(base / "projets" / "site" / "node_modules" / "x" / "i.js", 500)
    fichier(base / "projets" / "site" / "src" / "app.ts", 40)
    fichier(base / "projets" / "site" / ".svn" / "p.svn-base", 7)
    fichier(base / "Windows" / "System32" / "k.dll", 900)
    fichier(base / "Program Files" / "a.exe", 9)
    fichier(base / "pagefile.sys", 777)


# ================================================================ cas nominaux

def test_plan_nominal_profil_projet_systeme(disque, sortie):
    sv = disque / "Sauvegardes"
    pc_type(sv / "PC Travail" / "2020-10-20")
    pc_type(sv / "PC Travail" / "2023-04-27")
    fichier(sv / "Photos famille" / "IMG1.jpg", 3000)
    fichier(sv / "Photos famille" / "2019" / "IMG2.jpg", 3000)
    fichier(sv / "notes.txt", 3)
    fichier(disque / "$RECYCLE.BIN" / "z", 44)
    res, md, cs, bilan, lignes = lancer(disque, sortie)
    assert plan.statut(bilan) == "COMPLET", bilan.statut_raisons
    verifier_invariant(res, bilan, lignes)
    L = par_source(lignes)
    u = j("Sauvegardes", "PC Travail", "2023-04-27")
    ori = "PC Travail - 2023-04-27 - moi"
    assert L[j(u, "Users", "moi", "Desktop", "a.txt")]["Cible"] == c("Bureau", ori, "Desktop", "a.txt")
    assert L[j(u, "Users", "moi", "Pictures", "Vacances", "p.jpg")]["Cible"] == \
        c("Images", ori, "Pictures", "Vacances", "p.jpg")
    assert L[j(u, "Users", "moi", "Music", "a.txt")]["Cible"] == c("Musique", ori, "Music", "a.txt")
    assert L[j(u, "Users", "moi", "Videos", "a.txt")]["Cible"] == c("Vidéos", ori, "Videos", "a.txt")
    assert L[j(u, "Users", "moi", "Downloads", "a.txt")]["Cible"].startswith("Téléchargements\\")
    assert L[j(u, "Users", "moi", "Favorites", "lien.url")]["Cible"].startswith("Divers\\")
    conf = L[j(u, "Users", "moi", "AppData", "Roaming", "app", "conf.ini")]
    assert conf["Cible"] == c("À confirmer", ori, "AppData", "Roaming", "app", "conf.ini")
    assert conf["Détail"] == plan.X_A_CONFIRMER
    # projet entier dans Projets, .svn compris (à confirmer interne), node_modules agrégé
    assert L[j(u, "projets", "site", "src", "app.ts")]["Cible"] == \
        c("Projets", "PC Travail - 2023-04-27", "projets", "site", "src", "app.ts")
    svn = L[j(u, "projets", "site", ".svn", "p.svn-base")]
    assert svn["Cible"].startswith("Projets\\") and svn["Détail"] == plan.X_A_CONFIRMER
    nm = L[j(u, "projets", "site", "node_modules")]
    assert nm["Décision"] == plan.D_REGEN and nm["Fichiers"] == "1" and nm["Taille"] == "500"
    assert L[j(u, "Windows")]["Décision"] == plan.D_REGEN
    assert L[j(u, "pagefile.sys")]["Détail"] == plan.X_SYSTEME
    # fichier dans un dossier de passage (Users) : sa propre catégorie, chemin conservé
    assert L[j(u, "Users", "desktop.ini")]["Cible"] == \
        c("Logiciels", "PC Travail - 2023-04-27", "Users", "desktop.ini")
    # unité sans profil
    assert L[j("Sauvegardes", "Photos famille", "2019", "IMG2.jpg")]["Cible"] == \
        c("Images", "Photos famille", "2019", "IMG2.jpg")
    # hors sauvegarde
    assert L[j("Sauvegardes", "notes.txt")]["Cible"] == c("Documents", "Hors sauvegarde", "Sauvegardes", "notes.txt")
    assert L["$RECYCLE.BIN"]["Décision"] == plan.D_REGEN
    texte = open(md, encoding="utf-8").read()
    assert "PLAN COMPLET" in texte and "couvre exactement" in texte
    assert not os.path.basename(cs).endswith("_INCOMPLET.csv")


def test_unite_qui_est_un_profil(disque, sortie):
    base = disque / "Sauvegardes" / "PC Proche"
    for d in ("Desktop", "Documents", "Pictures"):
        fichier(base / d / "f.txt", 5)
    fichier(base / "AppData" / "Local" / "x.dat", 5)
    fichier(base / "Jeux" / "save.bin", 5)
    res, md, cs, bilan, lignes = lancer(disque, sortie)
    L = par_source(lignes)
    assert L[j("Sauvegardes", "PC Proche", "Documents", "f.txt")]["Cible"] == \
        c("Documents", "PC Proche", "Documents", "f.txt")
    assert L[j("Sauvegardes", "PC Proche", "Jeux", "save.bin")]["Cible"].startswith("Logiciels\\PC Proche\\Jeux")
    verifier_invariant(res, bilan, lignes)


def test_profil_faible_sous_un_nom_de_sauvegarde(disque, sortie):
    """Intention d'origine : 3 dossiers standard sous un nom de sauvegarde, sans NTUSER.DAT ni
    AppData. Décision cycle 3 : le dossier reste un conteneur (pour ne pas avaler un vrai
    « Sauvegardes »), donc chaque dossier standard est une unité. Aucune perte."""
    base = disque / "Sauvegarde PC 2015"
    for d in ("Bureau", "Documents", "Images"):
        fichier(base / d / "f.txt", 5)
    fichier(base / "lisez-moi.txt", 5)
    res = scan.scanner(str(disque))
    assert sorted(scan._rel(res, u.idx) for u in res.unites) == [
        j("Sauvegarde PC 2015", "Bureau"), j("Sauvegarde PC 2015", "Documents"),
        j("Sauvegarde PC 2015", "Images")]
    res, md, cs, bilan, lignes = lancer(disque, sortie)
    assert plan.statut(bilan) == "COMPLET"
    verifier_invariant(res, bilan, lignes)
    L = par_source(lignes)
    assert L[j("Sauvegarde PC 2015", "Images", "f.txt")]["Cible"] == c("Documents", "Sauvegarde PC 2015 - Images", "f.txt")
    assert L[j("Sauvegarde PC 2015", "lisez-moi.txt")]["Origine"] == "Hors sauvegarde"


def test_profil_prouve_sous_un_nom_de_sauvegarde_n_est_pas_un_conteneur(disque, sortie):
    base = disque / "Sauvegarde PC 2015"
    for d in ("Bureau", "Documents", "Images"):
        fichier(base / d / "f.txt", 5)
    fichier(base / "AppData" / "Roaming" / "x.ini", 1)   # profil prouvé
    fichier(base / "lisez-moi.txt", 5)
    res = scan.scanner(str(disque))
    assert [scan._rel(res, u.idx) for u in res.unites] == ["Sauvegarde PC 2015"]
    res, md, cs, bilan, lignes = lancer(disque, sortie)
    L = par_source(lignes)
    assert L[j("Sauvegarde PC 2015", "lisez-moi.txt")]["Cible"] == c("Documents", "Sauvegarde PC 2015", "lisez-moi.txt")
    assert L[j("Sauvegarde PC 2015", "Images", "f.txt")]["Cible"].startswith("Images\\Sauvegarde PC 2015\\Images")


def test_racine_jamais_profil(disque, sortie):
    for d in ("Documents", "Images", "Vidéos"):
        fichier(disque / d / "f.txt", 5)
    fichier(disque / "Sauvegardes" / "PC" / "x.doc", 5)
    res, md, cs, bilan, lignes = lancer(disque, sortie)
    noms = sorted(scan._rel(res, u.idx) for u in res.unites)
    assert noms == ["Documents", "Images", j("Sauvegardes", "PC"), "Vidéos"]
    L = par_source(lignes)
    assert L[j("Documents", "f.txt")]["Cible"] == c("Documents", "Documents", "f.txt")
    assert all(l["Origine"] for l in lignes)


def test_plusieurs_profils_et_windows_old(disque, sortie):
    u = disque / "Sauvegardes" / "PC"
    for racine in (u / "Users" / "cyril", u / "Windows.old" / "Users" / "cyril", u / "Users" / "Public"):
        for d in ("Desktop", "Documents", "Pictures"):
            fichier(racine / d / "f.txt", 3)
    fichier(u / "Windows" / "a.dll", 1)
    res, md, cs, bilan, lignes = lancer(disque, sortie)
    verifier_invariant(res, bilan, lignes)
    L = par_source(lignes)
    a = L[j("Sauvegardes", "PC", "Users", "cyril", "Documents", "f.txt")]["Origine"]
    b = L[j("Sauvegardes", "PC", "Windows.old", "Users", "cyril", "Documents", "f.txt")]["Origine"]
    p = L[j("Sauvegardes", "PC", "Users", "Public", "Documents", "f.txt")]["Origine"]
    assert len({a.casefold(), b.casefold(), p.casefold()}) == 3
    assert "Windows.old" in b or "(2)" in b


def test_profil_imbrique_n_eclate_pas_documents(disque, sortie):
    u = disque / "Sauvegardes" / "PC"
    for d in ("Desktop", "Documents", "Pictures"):
        fichier(u / "Users" / "cyril" / d / "f.txt", 3)
    vieux = u / "Users" / "cyril" / "Documents" / "Vieux PC" / "Users" / "bob"
    for d in ("Desktop", "Documents", "Pictures"):
        fichier(vieux / d / "g.txt", 3)
    fichier(u / "Users" / "cyril" / "Documents" / "facture.pdf", 3)
    fichier(u / "Users" / "cyril" / "Documents" / "Photos" / "p.jpg", 900)
    res, md, cs, bilan, lignes = lancer(disque, sortie)
    L = par_source(lignes)
    base = j("Sauvegardes", "PC", "Users", "cyril", "Documents")
    for s in (j(base, "facture.pdf"), j(base, "Photos", "p.jpg"),
              j(base, "Vieux PC", "Users", "bob", "Pictures", "g.txt")):
        assert L[s]["Cible"].startswith("Documents\\PC - cyril\\Documents\\"), L[s]["Cible"]


def test_faux_profils(disque, sortie):
    site = disque / "Sauvegardes" / "Travail" / "site"
    for d in ("images", "documents", "videos"):
        fichier(site / d / "f.txt", 3)
    fichier(site / "package.json", 2)
    xp = disque / "Sauvegardes" / "Travail" / "Mes documents"
    for d in ("Ma musique", "Mes images", "Mes vidéos"):
        fichier(xp / d / "g.txt", 3)
    res = scan.scanner(str(disque))
    idx = {res.chemin(i): i for i in range(len(res.dossiers))}
    assert not scan.est_profil_strict(res.dossiers[idx[str(site)]])
    assert not scan.est_profil_strict(res.dossiers[idx[str(xp)]])
    res, md, cs, bilan, lignes = lancer(disque, sortie)
    L = par_source(lignes)
    assert L[j("Sauvegardes", "Travail", "site", "images", "f.txt")]["Cible"].startswith("Projets\\Travail\\site\\")


def test_branche_dominante_hors_regenerable_et_hiberfil(disque, sortie):
    b = disque / "Sauvegardes" / "PC" / "Divers"
    fichier(b / "photo.jpg", 1000)
    fichier(b / "hiberfil.sys", 50_000)          # ne doit pas faire basculer en Logiciels
    fichier(b / "app" / "package.json", 1)
    fichier(b / "app" / "node_modules" / "m.exe", 90_000)
    res, md, cs, bilan, lignes = lancer(disque, sortie)
    L = par_source(lignes)
    assert L[j("Sauvegardes", "PC", "Divers", "photo.jpg")]["Cible"].startswith("Images\\")
    assert L[j("Sauvegardes", "PC", "Divers", "hiberfil.sys")]["Décision"] == plan.D_REGEN
    verifier_invariant(res, bilan, lignes)


def test_branche_mixte_listee(disque, sortie, monkeypatch):
    monkeypatch.setattr(plan, "SEUIL_SECONDAIRE", 100)
    b = disque / "Sauvegardes" / "PC" / "Mélange"
    fichier(b / "film.mp4", 5000)
    fichier(b / "rapport.pdf", 200)
    res, md, cs, bilan, lignes = lancer(disque, sortie)
    section = open(md, encoding="utf-8").read().split("## 3.")[1].split("## 4.")[0]
    assert "Mélange" in section and "Vidéos" in section


def test_avec_regenerable(disque, sortie):
    pc_type(disque / "Sauvegardes" / "PC")
    res, md, cs, bilan, lignes = lancer(disque, sortie, avec_regen=True)
    verifier_invariant(res, bilan, lignes)
    L = par_source(lignes)
    i = L[j("Sauvegardes", "PC", "projets", "site", "node_modules", "x", "i.js")]
    assert i["Décision"] == plan.D_COPIER and i["Cible"].startswith("Régénérable\\PC\\")
    assert L[j("Sauvegardes", "PC", "pagefile.sys")]["Cible"].startswith("Régénérable\\")
    assert all(l["Décision"] == plan.D_COPIER for l in lignes)


def test_unite_nommee_hors_sauvegarde(disque, sortie):
    # « Hors sauvegarde » a un nom de sauvegarde : ce serait un conteneur, sauf s'il est un profil.
    for d in ("Desktop", "Documents", "Pictures"):
        fichier(disque / "Hors sauvegarde" / d / "f.txt", 1)
    fichier(disque / "Hors sauvegarde" / "NTUSER.DAT", 1)
    fichier(disque / "Hors sauvegarde" / "a.doc", 5)
    fichier(disque / "Sauvegardes" / "b.doc", 5)
    res, md, cs, bilan, lignes = lancer(disque, sortie)
    L = par_source(lignes)
    o1 = L[j("Hors sauvegarde", "a.doc")]["Origine"]
    o2 = L[j("Sauvegardes", "b.doc")]["Origine"]
    assert o2 == "Hors sauvegarde" and o1 != o2 and o1.casefold() != o2.casefold()
    verifier_invariant(res, bilan, lignes)


def test_collision_d_origines(disque, sortie):
    fichier(disque / "A - B" / "C" / "x.doc", 5)
    fichier(disque / "A" / "B - C" / "y.doc", 5)
    fichier(disque / "A" / "z" / "v.doc", 5)   # A n'est pas une unité si… elle l'est ; peu importe
    res, md, cs, bilan, lignes = lancer(disque, sortie)
    verifier_invariant(res, bilan, lignes)


# ================================================================ noms

def test_assainir():
    assert plan.assainir("normal.txt") == ("normal.txt", False)
    n, ch = plan.assainir("a:b?.txt")
    assert ch and n.startswith("a_b_~") and n.endswith(".txt")
    n, _ = plan.assainir("CON.txt")
    assert n.startswith("_CON~")
    n, _ = plan.assainir("COM¹")
    assert n.startswith("_COM¹~")
    n, _ = plan.assainir("fin. ")
    assert n.startswith("fin_~")
    n, _ = plan.assainir("Icon\r")
    assert "\r" not in n
    n, _ = plan.assainir("\udce9t\udce9.jpg")
    assert plan.encodable(n)
    long = "x" * 300 + "." + "e" * 80
    n, ch = plan.assainir(long)
    assert ch and len(n) <= 255
    assert plan.assainir("a:b")[0] != plan.assainir("a?b")[0]   # empreintes différentes
    assert plan.assainir("a:b") == plan.assainir("a:b")         # déterministe


def test_renommer_collision_boucle():
    noms = {plan.renommer_collision("f.txt", "src", k) for k in range(6)}
    assert len(noms) == 6 and all(len(x) <= 255 for x in noms)


def test_collision_sans_casse_renommee(disque, sortie, monkeypatch):
    # Source sensible à la casse (Linux) : Photo.jpg et photo.jpg côte à côte.
    if os.name == "nt":
        pytest.skip("NTFS est insensible à la casse")
    fichier(disque / "Sauvegardes" / "Tel" / "Photo.jpg", 5)
    fichier(disque / "Sauvegardes" / "Tel" / "photo.jpg", 6)
    res, md, cs, bilan, lignes = lancer(disque, sortie)
    verifier_invariant(res, bilan, lignes)
    renommes = [l for l in lignes if plan.X_RENOMME in l["Détail"]]
    assert len(renommes) == 1 and "~" in renommes[0]["Cible"]
    assert plan.statut(bilan) == "COMPLET"


@pytest.mark.skipif(os.name == "nt", reason="noms interdits sous Windows : seulement fabricables sous Linux")
def test_noms_interdits_et_non_encodables(disque, sortie):
    fichier(disque / "Sauvegardes" / "Mac" / "Icon\r", 1)
    fichier(disque / "Sauvegardes" / "Mac" / "a:b.txt", 2)
    fichier(disque / "Sauvegardes" / "Mac" / "CON.txt", 3)
    os.makedirs(os.fsencode(str(disque / "Sauvegardes" / "Mac")) + b"/r\xe9p")
    with open(os.fsencode(str(disque / "Sauvegardes" / "Mac")) + b"/r\xe9p/f\xff.jpg", "wb") as f:
        f.write(b"abc")
    res, md, cs, bilan, lignes = lancer(disque, sortie)
    assert plan.statut(bilan) == "COMPLET"
    verifier_invariant(res, bilan, lignes)
    illisible = [l for l in lignes if l["Source exacte (hex)"]]
    assert len(illisible) == 1
    brut = bytes.fromhex(illisible[0]["Source exacte (hex)"]).decode("utf-8", "surrogatepass")
    assert os.path.exists(os.path.join(str(disque), brut))      # réversible : désigne le vrai fichier
    for l in lignes:
        if l["Cible"]:
            for comp in l["Cible"].split("\\"):
                assert not set(comp) & plan.CARACTERES_INTERDITS and comp.isprintable()
                assert comp.split(".")[0].upper() not in plan.NOMS_RESERVES
    assert all(plan.X_RENOMME in l["Détail"] for l in lignes if l["Source"].startswith(j("Sauvegardes", "Mac")))


def test_chemin_long_signale(disque, sortie, monkeypatch):
    monkeypatch.setattr(plan, "LONGUEUR_ALERTE", 40)
    fichier(disque / "Sauvegardes" / "PC" / ("d" * 30) / ("e" * 30) / "f.txt", 1)
    res, md, cs, bilan, lignes = lancer(disque, sortie)
    assert bilan.nb_longs == 1 and plan.statut(bilan) == "COMPLET"


def test_nfd(disque, sortie):
    nfd = scan.unicodedata.normalize("NFD", "Vidéos")
    base = disque / "Sauvegardes" / "Mac" / "Users" / "moi"
    for d in ("Desktop", "Documents", nfd):
        fichier(base / d / "f.txt", 1)
    res, md, cs, bilan, lignes = lancer(disque, sortie)
    v = [l for l in lignes if nfd in l["Source"]][0]
    assert v["Cible"].startswith("Vidéos\\")


# ================================================================ erreurs et garde-fous

def test_passage1_interrompu_aucun_plan(disque, sortie, monkeypatch):
    fichier(disque / "A" / "x", 1)
    res = scan.scanner(str(disque))
    res.interrompu = True
    with pytest.raises(ValueError):
        plan.faire_plan(res, str(sortie))
    assert not os.path.exists(sortie) or not os.listdir(sortie)


def test_main_passage1_interrompu(disque, sortie, monkeypatch):
    fichier(disque / "A" / "x", 1)
    vrai = scan.scanner

    def faux(*a, **k):
        r = vrai(*a, **k)
        r.interrompu = True
        return r

    monkeypatch.setattr(scan, "scanner", faux)
    assert plan.main([str(disque), "--sortie", str(sortie)]) == 130
    assert not os.path.exists(sortie) or not os.listdir(sortie)


def test_fichier_ajoute_entre_les_passages(disque, sortie):
    fichier(disque / "Sauvegardes" / "PC" / "a.doc", 5)
    res = scan.scanner(str(disque))
    fichier(disque / "Sauvegardes" / "PC" / "b.doc", 5)
    md, cs, bilan = plan.faire_plan(res, str(sortie))
    assert bilan.incomplet() and cs.endswith("_INCOMPLET.csv")
    assert "PLAN INCOMPLET" in open(md, encoding="utf-8").read()


def test_taille_changee_et_dossier_apparu_ou_disparu(disque, sortie):
    fichier(disque / "S" / "PC" / "a.doc", 5)
    fichier(disque / "S" / "PC" / "sous" / "c.doc", 5)
    for action in ("taille", "apparu", "disparu"):
        res = scan.scanner(str(disque))
        if action == "taille":
            fichier(disque / "S" / "PC" / "a.doc", 6)
        elif action == "apparu":
            fichier(disque / "S" / "PC" / "neuf" / "n.doc", 1)
        else:
            os.remove(disque / "S" / "PC" / "sous" / "c.doc")
            os.rmdir(disque / "S" / "PC" / "sous")
        md, cs, bilan = plan.faire_plan(res, str(sortie))
        assert bilan.incomplet(), action


def _scandir_refuse(monkeypatch, fin):
    vrai = os.scandir

    def faux(chemin):
        if str(chemin).endswith(fin):
            raise PermissionError(13, "Accès refusé")
        return vrai(chemin)

    monkeypatch.setattr(scan.os, "scandir", faux)


def test_dossier_illisible_puis_exception(disque, sortie, monkeypatch):
    fichier(disque / "Sauvegardes" / "PC" / "ok.doc", 5)
    fichier(disque / "Sauvegardes" / "PC" / "Privé" / "secret.doc", 5)
    _scandir_refuse(monkeypatch, "Privé")
    res, md, cs, bilan, lignes = lancer(disque, sortie)
    assert bilan.incomplet() and cs.endswith("_INCOMPLET.csv")
    l = par_source(lignes)[j("Sauvegardes", "PC", "Privé")]
    assert l["Décision"] == plan.D_NON_PLANIFIE and l["Détail"] == plan.X_ILLISIBLE
    verifier_invariant(res, bilan, lignes)
    # accepté nommément (casse et séparateurs indifférents)
    res, md, cs, bilan, lignes = lancer(disque, sortie, exceptions=["sauvegardes\\pc\\PRIVÉ", "n'existe/pas"])
    assert not bilan.incomplet() and plan.statut(bilan) == "COMPLET AVEC RÉSERVES"
    assert par_source(lignes)[j("Sauvegardes", "PC", "Privé")]["Décision"] == plan.D_ACCEPTE
    assert bilan.exceptions_inutiles == ["n'existe/pas"]
    texte = open(md, encoding="utf-8").read()
    assert "RÉSERVES" in texte and "Exceptions sans effet" in texte


def test_regenerable_illisible_ne_double_pas(disque, sortie, monkeypatch):
    fichier(disque / "S" / "PC" / "p" / "package.json", 1)
    fichier(disque / "S" / "PC" / "p" / "node_modules" / "a.js", 5)
    _scandir_refuse(monkeypatch, "node_modules")
    res, md, cs, bilan, lignes = lancer(disque, sortie)
    verifier_invariant(res, bilan, lignes)


def test_ctrl_c_au_passage_2(disque, sortie, monkeypatch):
    for i in range(5):
        fichier(disque / "S" / f"PC{i}" / "a.doc", 5)
    res = scan.scanner(str(disque))
    vrai = plan.Planificateur._traiter_dossier
    n = {"k": 0}

    def faux(self, idx):
        n["k"] += 1
        if n["k"] == 3:
            raise KeyboardInterrupt
        return vrai(self, idx)

    monkeypatch.setattr(plan.Planificateur, "_traiter_dossier", faux)
    md, cs, bilan = plan.faire_plan(res, str(sortie))
    assert bilan.interrompu and cs.endswith("_INCOMPLET.csv")


def test_sortie_sur_le_disque_refusee(disque, sortie):
    fichier(disque / "a.txt", 1)
    assert plan.main([str(disque), "--sortie", str(disque / "r")]) == 1
    assert sorted(os.listdir(disque)) == ["a.txt"]
    res = scan.scanner(str(disque))
    with pytest.raises(ValueError):
        plan.faire_plan(res, str(disque / "r"))
    assert sorted(os.listdir(disque)) == ["a.txt"]


def test_aucune_ouverture_et_rien_de_change(disque, sortie, monkeypatch):
    pc_type(disque / "Sauvegardes" / "PC")
    avant = sorted((r, tuple(sorted(d)), tuple(sorted(f))) for r, d, f in os.walk(disque))
    mt = {os.path.join(r, n): os.stat(os.path.join(r, n)).st_mtime_ns
          for r, _, fs in os.walk(disque) for n in fs}
    racine = os.path.realpath(str(disque))
    vrai_open, vrai_os_open = builtins.open, os.open

    def garde(chemin, *a, **k):
        if isinstance(chemin, (str, bytes, os.PathLike)) and \
                os.path.realpath(os.fsdecode(chemin)).startswith(racine + os.sep):
            raise AssertionError(f"ouverture interdite : {chemin}")
        return vrai_open(chemin, *a, **k)

    def garde_os(chemin, *a, **k):
        if os.path.realpath(os.fsdecode(chemin)).startswith(racine + os.sep):
            raise AssertionError(f"ouverture interdite : {chemin}")
        return vrai_os_open(chemin, *a, **k)

    monkeypatch.setattr(builtins, "open", garde)
    monkeypatch.setattr(io, "open", garde)
    monkeypatch.setattr(os, "open", garde_os)
    assert plan.main([str(disque), "--sortie", str(sortie)]) == 0
    monkeypatch.undo()
    assert avant == sorted((r, tuple(sorted(d)), tuple(sorted(f))) for r, d, f in os.walk(disque))
    assert mt == {os.path.join(r, n): os.stat(os.path.join(r, n)).st_mtime_ns
                  for r, _, fs in os.walk(disque) for n in fs}


def test_jamais_d_ecrasement_et_plan_reproductible(disque, sortie):
    pc_type(disque / "Sauvegardes" / "PC A")
    pc_type(disque / "Sauvegardes" / "PC B")
    res = scan.scanner(str(disque))
    md1, cs1, _ = plan.faire_plan(res, str(sortie))
    with open(cs1, "a", encoding="utf-8") as f:
        f.write("MARQUE")
    md2, cs2, _ = plan.faire_plan(res, str(sortie))
    assert cs1 != cs2 and md1 != md2
    assert open(cs1, encoding="utf-8-sig").read().endswith("MARQUE")
    assert not [n for n in os.listdir(sortie) if n.endswith(".partiel")]
    res2 = scan.scanner(str(disque))
    _, cs3, _ = plan.faire_plan(res2, str(sortie))
    contenu = lambda p: open(p, encoding="utf-8-sig").read()
    assert contenu(cs2) == contenu(cs3)


def test_echec_d_ecriture_ne_laisse_rien(disque, sortie, monkeypatch):
    fichier(disque / "S" / "PC" / "a.doc", 1)
    res = scan.scanner(str(disque))

    def casse(*a, **k):
        raise OSError(28, "Disque plein")

    monkeypatch.setattr(plan, "rendre_rapport", casse)
    with pytest.raises(OSError):
        plan.faire_plan(res, str(sortie))
    assert os.listdir(sortie) == []


def test_exceptions_fichier_introuvable(disque, sortie):
    fichier(disque / "a.txt", 1)
    assert plan.main([str(disque), "--sortie", str(sortie), "--exceptions", str(disque.parent / "nope.txt")]) == 1


def test_code_retour_incomplet(disque, sortie, monkeypatch):
    fichier(disque / "S" / "PC" / "Privé" / "x.doc", 1)
    fichier(disque / "S" / "PC" / "a.doc", 1)
    _scandir_refuse(monkeypatch, "Privé")
    assert plan.main([str(disque), "--sortie", str(sortie)]) == 2


# ================================================================ assistant et point d'entrée

def _rep(*v):
    it = iter(v)
    return lambda invite="": next(it)


def test_assistant_plan(disque, sortie, tmp_path):
    fichier(disque / "S" / "PC" / "a.doc", 1)
    exc = tmp_path / "exc.txt"
    exc.write_text("# commentaire\nS/PC/rien\n", encoding="utf-8")
    assert plan.main([], entree=_rep(str(disque), str(sortie), "n", str(exc), "", "o")) == 0
    assert any(n.endswith(".csv") for n in os.listdir(sortie))
    assert plan.main([], entree=_rep(str(disque), str(sortie), "n", "", "", "n")) == 1
    assert plan.main([], entree=_rep("")) == 1
    assert plan.main([], entree=_rep(str(disque), str(sortie), "n", str(tmp_path / "x.txt"), "")) == 1


def test_point_d_entree_unique(disque, sortie):
    import trisauvegardes
    fichier(disque / "S" / "PC" / "a.doc", 1)
    assert trisauvegardes.main(["scan", str(disque), "--sortie", str(sortie)]) == 0
    assert trisauvegardes.main(["plan", str(disque), "--sortie", str(sortie)]) == 0
    assert trisauvegardes.main([], entree=_rep("q")) == 0
    assert trisauvegardes.main([], entree=_rep("1", str(disque), str(sortie), "2", "o")) == 0
    assert trisauvegardes.main([], entree=_rep("2", str(disque), str(sortie), "", "", "", "o")) == 0
    assert trisauvegardes.main(["inconnu"]) == 1
    noms = os.listdir(sortie)
    assert sum(n.startswith("plan_") and n.endswith(".csv") for n in noms) >= 2
    assert sum(n.startswith("scan_") for n in noms) >= 2


# ================================================================ relectures du code (cycle 3)

def test_ile_non_regenerable_sous_regenerable(disque, sortie):
    """B1/I1 : vieux Windows.old jeté dans la corbeille — pas de double comptage, documents
    jamais rangés dans Régénérable sans l'option."""
    base = disque / "$RECYCLE.BIN" / "S-1-5" / "$RABC" / "Windows.old"
    fichier(base / "Windows" / "k.dll", 10)
    fichier(base / "Program Files" / "a.exe", 10)
    fichier(base / "Users" / "moi" / "Documents" / "cv.docx", 10)
    fichier(base / "notes.txt", 10)
    res, md, cs, bilan, lignes = lancer(disque, sortie)
    assert plan.statut(bilan) == "COMPLET", bilan.statut_raisons
    verifier_invariant(res, bilan, lignes)
    L = par_source(lignes)
    cv = L[j("$RECYCLE.BIN", "S-1-5", "$RABC", "Windows.old", "Users", "moi", "Documents", "cv.docx")]
    assert cv["Décision"] == plan.D_COPIER and not cv["Cible"].startswith("Régénérable")
    assert not any(l["Cible"].startswith("Régénérable") for l in lignes)


def test_beaucoup_d_unites_datees_rapide(disque, sortie):
    """I2 : pas de complexité quadratique sur un conteneur à milliers de dossiers datés."""
    pc = disque / "PC"
    for k in range(3000):
        os.makedirs(pc / f"2019-{1 + k % 12:02d}-{1 + k % 28:02d}_{k}")
        with open(pc / f"2019-{1 + k % 12:02d}-{1 + k % 28:02d}_{k}" / "a.doc", "wb") as f:
            f.write(b"x")
    res = scan.scanner(str(disque))
    t = time.time()
    plan.preparer(res)
    assert time.time() - t < 10


def test_longueur_utf16():
    nom = "\U0001F600" * 124 + "a.txt "          # 253 unités UTF-16, espace final
    n, ch = plan.assainir(nom)
    assert ch and plan.longueur16(n) <= 255
    for k in range(5):
        assert plan.longueur16(plan.renommer_collision("\U0001F600" * 126 + ".txt", "s", k)) <= 255
    assert plan.assainir("CONIN$")[1] and plan.assainir("conout$.log")[1]


def test_conteneur_sans_unite_est_un_passage(disque, sortie):
    fichier(disque / "Sauvegardes" / "notes.txt", 3)
    fichier(disque / "Sauvegardes" / "proj" / "package.json", 1)
    fichier(disque / "Sauvegardes" / "proj" / "node_modules" / "a.js", 5)
    fichier(disque / "Sauvegardes" / "photo.jpg", 3)
    res, md, cs, bilan, lignes = lancer(disque, sortie)
    verifier_invariant(res, bilan, lignes)
    L = par_source(lignes)
    assert L[j("Sauvegardes", "photo.jpg")]["Cible"] == c("Images", "Hors sauvegarde", "Sauvegardes", "photo.jpg")
    assert L[j("Sauvegardes", "notes.txt")]["Cible"].startswith("Documents\\")


def test_profil_de_test_sous_un_projet_n_eclate_pas(disque, sortie):
    projet = disque / "Sauvegardes" / "PC" / "Projet"
    fichier(projet / "pom.xml", 1)
    fichier(projet / "src" / "A.java", 50)
    for d in ("Desktop", "Documents", "Pictures"):
        fichier(projet / "fixtures" / "User" / d / "f.txt", 1)
    res, md, cs, bilan, lignes = lancer(disque, sortie)
    assert all(l["Cible"].startswith("Projets\\") for l in lignes if "Projet" in l["Source"])


def test_ctrl_c_pendant_la_publication_ne_laisse_pas_de_csv(disque, sortie, monkeypatch):
    fichier(disque / "S" / "PC" / "a.doc", 1)
    res = scan.scanner(str(disque))
    vrai = plan._publier
    n = {"k": 0}

    def faux(temp, dossier, base, ext):
        n["k"] += 1
        if ext == ".csv":
            raise KeyboardInterrupt
        return vrai(temp, dossier, base, ext)

    monkeypatch.setattr(plan, "_publier", faux)
    with pytest.raises(KeyboardInterrupt):
        plan.faire_plan(res, str(sortie))
    assert not [x for x in os.listdir(sortie) if x.endswith(".csv") or x.endswith(".partiel")]


@pytest.mark.skipif(os.name == "nt", reason="source sensible à la casse : Linux")
def test_origines_ne_differant_que_par_la_casse_reproductibles(disque, sortie):
    fichier(disque / "PC" / "a.doc", 1)
    fichier(disque / "pc" / "b.doc", 1)
    o = []
    for _ in range(2):
        res, md, cs, bilan, lignes = lancer(disque, sortie)
        verifier_invariant(res, bilan, lignes)
        o.append({l["Source"]: l["Origine"] for l in lignes})
    assert o[0] == o[1] and len(set(o[0].values())) == 2


def test_exceptions_sur_le_disque_refusees(disque, sortie):
    fichier(disque / "a.txt", 1)
    (disque / "exc.txt").write_text("x\n", encoding="utf-8")
    assert plan.main([str(disque), "--sortie", str(sortie), "--exceptions", str(disque / "exc.txt")]) == 1


def test_exceptions_espace_final_compte(tmp_path):
    f = tmp_path / "e.txt"
    f.write_text("# c\n\nA/B \nC\r\n", encoding="utf-8")
    assert plan.lire_exceptions(str(f)) == ["A/B ", "C"]


@pytest.mark.skipif(os.name == "nt", reason="liens symboliques : droits administrateur sous Windows")
def test_liens_signales_dans_le_rapport(disque, sortie, tmp_path):
    fichier(disque / "S" / "PC" / "a.doc", 1)
    os.symlink(tmp_path, disque / "S" / "PC" / "lien")
    res, md, cs, bilan, lignes = lancer(disque, sortie)
    assert "Liens et jonctions non suivis" in open(md, encoding="utf-8").read()


@pytest.mark.parametrize("graine", range(12))
def test_invariant_arborescence_aleatoire(tmp_path, graine):
    """Arborescences aléatoires mêlant profils, projets, régénérable, îles .git/Windows.old,
    copies système et noms bizarres : l'invariant de non-perte doit toujours tenir."""
    import random
    rnd = random.Random(graine)
    racine = tmp_path / "d"
    noms = ["Users", "moi", "Desktop", "Documents", "Pictures", "AppData", "Local", "Temp", "Cache",
            "node_modules", ".git", "Windows.old", "Windows", "Program Files", "ProgramData",
            "target", "build", "src", ".svn", ".idea", "Sauvegardes", "2020-01-02", "2021-03-04",
            "Photos", "Vacances", "$RECYCLE.BIN", "proj", "Mes documents", "Ma musique", "x"]
    fichiers = ["a.jpg", "b.mp4", "c.txt", "package.json", "pom.xml", "NTUSER.DAT", "pagefile.sys",
                "d.dmp", "e.js", "F.TXT", "f.txt", "CON.txt", "g.ts"]
    if os.name != "nt":
        fichiers += ["h:i.doc", "fin. "]
    for _ in range(rnd.randint(20, 80)):
        profondeur = rnd.randint(0, 6)
        chemin = racine.joinpath(*[rnd.choice(noms) for _ in range(profondeur)])
        f = chemin / rnd.choice(fichiers)
        if f.exists() and f.is_dir():
            continue
        try:
            fichier(f, rnd.randint(0, 3000))
        except (OSError, NotADirectoryError):
            continue
    if not racine.exists():
        racine.mkdir()
    sortie = tmp_path / "r"
    for avec in (False, True):
        res, md, cs, bilan, lignes = lancer(racine, sortie, avec_regen=avec)
        assert not bilan.incomplet(), (graine, avec, bilan.statut_raisons)
        verifier_invariant(res, bilan, lignes)
        if not avec:
            assert not any(l["Cible"].startswith("Régénérable") for l in lignes)


def test_profil_dans_la_corbeille_ne_prend_pas_le_nom(disque, sortie):
    u = disque / "Sauvegardes" / "PC"
    for d in ("Desktop", "Documents", "Pictures"):
        fichier(u / "Users" / "moi" / d / "f.txt", 1)
        fichier(u / "$RECYCLE.BIN" / "S-1" / "Windows.old" / "Users" / "moi" / d / "g.txt", 1)
    res, md, cs, bilan, lignes = lancer(disque, sortie)
    verifier_invariant(res, bilan, lignes)
    L = par_source(lignes)
    assert L[j("Sauvegardes", "PC", "Users", "moi", "Documents", "f.txt")]["Origine"] == "PC - moi"
    g = L[j("Sauvegardes", "PC", "$RECYCLE.BIN", "S-1", "Windows.old", "Users", "moi", "Documents", "g.txt")]
    assert g["Origine"] == "PC" and g["Décision"] == plan.D_COPIER


def test_fichier_nomme_comme_la_ligne_de_controle(disque, sortie):
    if os.name == "nt":
        pytest.skip("« # FIN DU PLAN » est un nom valide sous Windows aussi, mais le test suffit sous Linux")
    fichier(disque / plan.LIGNE_FIN, 3)
    res, md, cs, bilan, lignes = lancer(disque, sortie)
    vrai = [l for l in lignes if l["Source"] == plan.LIGNE_FIN]
    assert len(vrai) == 1 and vrai[0]["Source exacte (hex)"] != "FIN"
