"""Tests de scan.py 2.3 et 2.4 (cycles 5a et 5b) : inventaire de tous les fichiers, conteneurs par nom,
jeux installés, colonne « Incomplet »."""
import builtins
import csv
import glob
import gzip
import io
import json
import os
import signal
import sys
import unicodedata

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import scan  # noqa: E402
from test_scan import AN_2015, fichier, idx_de  # noqa: E402


@pytest.fixture
def disque(tmp_path):
    racine = tmp_path / "disque"
    racine.mkdir()
    return racine


@pytest.fixture
def sortie(tmp_path):
    return str(tmp_path / "rapports")


def lire_inventaire(chemin):
    with gzip.open(chemin, "rt", encoding="utf-8", newline="") as f:
        lignes = list(csv.reader(f, delimiter=";"))
    return lignes[0], lignes[1:-1], lignes[-1]


def inventaire_unique(sortie):
    inv = glob.glob(os.path.join(sortie, "fichiers_*.csv.gz"))
    assert len(inv) == 1, inv
    return inv[0]


def restes_temporaires(sortie):
    return [n for n in os.listdir(sortie) if n.endswith((".partiel", ".brut"))]


# ================================================================ inventaire : cas nominaux

def test_inventaire_complet(disque, sortie):
    fichier(disque / "Sauvegardes" / "PC A" / "Documents" / "lettre.docx", 100)
    fichier(disque / "Sauvegardes" / "PC A" / "node_modules" / "x.js", 7)
    fichier(disque / "Sauvegardes" / "PC A" / "pagefile.sys", 9)
    fichier(disque / "racine.txt", 3)
    fichier(disque / "vide.txt", 0)
    assert scan.main([str(disque), "--sortie", sortie]) == 0
    entete, lignes, fin = lire_inventaire(inventaire_unique(sortie))
    assert entete == scan.ENTETE_INVENTAIRE
    assert len(lignes) == 5
    par_nom = {l[1]: l for l in lignes}
    assert par_nom["lettre.docx"] == ["Sauvegardes\\PC A\\Documents", "lettre.docx", "100",
                                      str(int(AN_2015) * 10**9), "Documents", "", "Sauvegardes\\PC A"]
    assert par_nom["x.js"][5] == f"sûr : {scan.R_NODE}"
    assert par_nom["pagefile.sys"][5] == f"sûr : {scan.R_FICHIERS}"
    assert par_nom["racine.txt"][0] == "" and par_nom["racine.txt"][6] == ""
    assert par_nom["vide.txt"][2] == "0"
    assert fin[:2] == [scan.LIGNE_FIN_INVENTAIRE, "FIN"]
    assert fin[2:4] == ["5", str(100 + 7 + 9 + 3)]
    info = json.loads(fin[4])
    assert info["format"] == 1 and info["scan"] == "2.4" and info["racine"] == str(disque)
    assert "serie" in info["identite"]
    assert fin[5] == "COMPLET"
    assert restes_temporaires(sortie) == []


def test_inventaire_noms_difficiles(disque, sortie):
    noms = ["a;b.txt", "=formule.txt", "accentué é.txt", "apos'trophe, virgule.txt",
            unicodedata.normalize("NFD", "décomposé.txt")]
    if os.name != "nt":          # interdits dans un nom Windows
        noms += ["retour\nligne.txt", 'guil"lemet.txt']
    for n in noms:
        fichier(disque / "D" / n, 4)
    assert scan.main([str(disque), "--sortie", sortie]) == 0
    _, lignes, fin = lire_inventaire(inventaire_unique(sortie))
    assert sorted(l[1] for l in lignes) == sorted(noms)   # aucun nom neutralisé ni abîmé
    assert fin[2] == str(len(noms))


@pytest.mark.skipif(os.name == "nt", reason="noms non décodables : POSIX seulement")
def test_inventaire_nom_non_decodable(disque, sortie):
    (disque / "D").mkdir()
    with open(os.path.join(os.fsencode(str(disque / "D")), b"mauvais\xff.txt"), "wb") as f:
        f.write(b"x")
    assert scan.main([str(disque), "--sortie", sortie]) == 0
    _, lignes, fin = lire_inventaire(inventaire_unique(sortie))
    assert len(lignes) == 1 and "mauvais" in lignes[0][1] and fin[5] == "COMPLET"


def test_inventaire_jamais_ecrase(disque, sortie):
    fichier(disque / "a.txt")
    res = scan.scanner(str(disque))
    for _ in range(2):
        chemin, f, w = scan.ouvrir_brut(sortie)
        res2 = scan.scanner(str(disque), brut=w)
        f.close()
        res2.debut = res.debut
        scan.ecrire_inventaire(res2, sortie, chemin)
        scan._supprimer(chemin)
    noms = sorted(os.path.basename(p) for p in glob.glob(os.path.join(sortie, "fichiers_*.csv.gz")))
    assert len(noms) == 2 and noms[1].endswith("_1.csv.gz")


def test_scanner_sans_brut_inchange(disque):
    fichier(disque / "a" / "b.txt", 5)
    res = scan.scanner(str(disque))
    assert res.nb_brut == 0 and res.nb_fichiers == 1


def test_rapport_porte_la_version(disque):
    fichier(disque / "a.txt")
    assert "scan.py v2.4" in scan.rendre_rapport(scan.scanner(str(disque)), 2)


# ================================================================ inventaire : erreurs

def test_inventaire_aucun_open_sur_la_racine(disque, sortie, monkeypatch):
    fichier(disque / "S" / "a.txt", 5)
    racine = os.path.realpath(str(disque))
    vrai_open, vrai_os_open = builtins.open, os.open

    def interdit(chemin):
        return isinstance(chemin, (str, bytes, os.PathLike)) and \
            os.path.realpath(os.fsdecode(chemin)).startswith(racine + os.sep)

    def garde(chemin, *a, **k):
        if interdit(chemin):
            raise AssertionError(f"ouverture interdite : {chemin}")
        return vrai_open(chemin, *a, **k)

    def garde_os(chemin, *a, **k):
        if interdit(chemin):
            raise AssertionError(f"ouverture interdite : {chemin}")
        return vrai_os_open(chemin, *a, **k)

    monkeypatch.setattr(builtins, "open", garde)
    monkeypatch.setattr(io, "open", garde)
    monkeypatch.setattr(os, "open", garde_os)
    assert scan.main([str(disque), "--sortie", sortie]) == 0
    monkeypatch.undo()
    assert lire_inventaire(inventaire_unique(sortie))[2][2] == "1"


def test_inventaire_refuse_dans_la_racine(disque):
    fichier(disque / "a.txt")
    res = scan.scanner(str(disque))
    with pytest.raises(ValueError):
        scan.ecrire_inventaire(res, str(disque / "r"), "inutile")
    assert not (disque / "r").exists()


def test_dossier_illisible_statut_avec_erreurs(disque, sortie, monkeypatch):
    fichier(disque / "ok" / "a.txt")
    fichier(disque / "ko" / "b.txt")
    fichier(disque / "System Volume Information" / "c.dat")
    vrai = os.scandir

    def faux(chemin):
        if str(chemin).endswith(("ko", "System Volume Information")):
            raise PermissionError(13, "refusé")
        return vrai(chemin)

    monkeypatch.setattr(scan.os, "scandir", faux)
    assert scan.main([str(disque), "--sortie", sortie]) == 0
    fin = lire_inventaire(inventaire_unique(sortie))[2]
    # le refus attendu de System Volume Information ne compte pas
    assert fin[5] == "AVEC ERREURS (1 dossiers illisibles)"
    assert json.loads(fin[4])["refus_attendus"] == 1


def test_seul_un_refus_attendu_reste_complet(disque, sortie, monkeypatch):
    fichier(disque / "ok" / "a.txt")
    (disque / "$RECYCLE.BIN").mkdir()
    vrai = os.scandir
    monkeypatch.setattr(scan.os, "scandir", lambda c: (_ for _ in ()).throw(PermissionError(13, "x"))
                        if str(c).endswith("$RECYCLE.BIN") else vrai(c))
    assert scan.main([str(disque), "--sortie", sortie]) == 0
    assert lire_inventaire(inventaire_unique(sortie))[2][5] == "COMPLET"


def _ctrl_c_au_fichier(monkeypatch, n, fois=1):
    vrai = scan.classer_entree
    compte = {"n": 0}

    def classe(entree):
        genre, st = vrai(entree)
        if genre == scan.FICHIER:
            compte["n"] += 1
            if n <= compte["n"] < n + fois:
                os.kill(os.getpid(), signal.SIGINT)
        return genre, st
    monkeypatch.setattr(scan, "classer_entree", classe)


@pytest.mark.skipif(os.name == "nt", reason="signal simulé par os.kill : POSIX")
def test_ctrl_c_inventaire_partiel_sans_ligne_coupee(disque, sortie, monkeypatch):
    for i in range(30):
        fichier(disque / f"d{i % 3}" / f"f{i}.txt", i + 1)
    _ctrl_c_au_fichier(monkeypatch, 10)
    assert scan.main([str(disque), "--sortie", sortie]) == 130
    inv = inventaire_unique(sortie)
    assert inv.endswith("_PARTIEL.csv.gz")
    _, lignes, fin = lire_inventaire(inv)
    assert fin[5] == "INTERROMPU"
    assert 10 <= len(lignes) < 30 and int(fin[2]) == len(lignes)
    assert all(len(l) == 7 and l[6] == "" for l in lignes)    # pas d'unités, aucune ligne coupée
    assert signal.getsignal(signal.SIGINT) is signal.default_int_handler
    assert restes_temporaires(sortie) == []


@pytest.mark.skipif(os.name == "nt", reason="signal simulé par os.kill : POSIX")
def test_deux_ctrl_c_arret_immediat(disque, sortie, monkeypatch):
    for i in range(10):
        fichier(disque / f"f{i}.txt")
    vrai = scan.classer_entree
    compte = {"n": 0}

    def classe(entree):
        compte["n"] += 1
        if compte["n"] == 3:
            os.kill(os.getpid(), signal.SIGINT)
            os.kill(os.getpid(), signal.SIGINT)   # le 2e lève KeyboardInterrupt ici même
        return vrai(entree)
    monkeypatch.setattr(scan, "classer_entree", classe)
    assert scan.main([str(disque), "--sortie", sortie]) == 130
    assert signal.getsignal(signal.SIGINT) is signal.default_int_handler
    # arrêt au 3e fichier lui-même (pas au suivant) : 2 lignes seulement dans l'inventaire
    _, lignes, fin = lire_inventaire(inventaire_unique(sortie))
    assert len(lignes) == 2 and fin[5] == "INTERROMPU"


def test_echec_de_l_inventaire_rien_ne_reste(disque, sortie, monkeypatch, capsys):
    fichier(disque / "a.txt")

    def casse(*a, **k):
        raise OSError(28, "disque plein")
    monkeypatch.setattr(scan, "ecrire_inventaire", casse)
    assert scan.main([str(disque), "--sortie", sortie]) == 1
    assert "inventaire non écrit" in capsys.readouterr().err
    assert glob.glob(os.path.join(sortie, "scan_*.md"))       # le rapport, lui, est écrit
    assert restes_temporaires(sortie) == []


def test_ctrl_c_pendant_l_ecriture_de_l_inventaire(disque, sortie, monkeypatch):
    fichier(disque / "a.txt")
    vrai = scan.csv.writer

    class Interrompu:
        def __init__(self, f, **k):
            self.w = vrai(f, **k)
            self.n = 0

        def writerow(self, r):
            self.n += 1
            if self.n == 2 and r and r[0] == "":     # 1re ligne de l'inventaire définitif
                raise KeyboardInterrupt
            return self.w.writerow(r)
    monkeypatch.setattr(scan.csv, "writer", Interrompu)
    with pytest.raises(KeyboardInterrupt):
        scan.main([str(disque), "--sortie", sortie])
    assert not glob.glob(os.path.join(sortie, "fichiers_*"))
    assert restes_temporaires(sortie) == []


def test_brut_incoherent_refuse(disque, sortie):
    fichier(disque / "a.txt")
    chemin, f, w = scan.ouvrir_brut(sortie)
    res = scan.scanner(str(disque), brut=w)
    f.close()
    res.nb_fichiers += 1
    with pytest.raises(ValueError, match="incohérent"):
        scan.ecrire_inventaire(res, sortie, chemin)
    scan._supprimer(chemin)
    assert not glob.glob(os.path.join(sortie, "fichiers_*.csv.gz"))
    assert restes_temporaires(sortie) == []


def test_brut_abime_refuse(disque, sortie):
    fichier(disque / "a.txt")
    chemin, f, w = scan.ouvrir_brut(sortie)
    res = scan.scanner(str(disque), brut=w)
    f.close()
    with open(chemin, "r+b") as g:      # gzip tronqué
        g.truncate(os.path.getsize(chemin) // 2)
    with pytest.raises(ValueError, match="illisible|abîmé|incohérent"):
        scan.ecrire_inventaire(res, sortie, chemin)
    scan._supprimer(chemin)
    assert restes_temporaires(sortie) == []


# ================================================================ conteneurs par nom

def _unites(res):
    return sorted(scan._rel(res, u.idx) for u in res.unites)


@pytest.mark.parametrize("nom", ["Trié", "Trie", "A trier", "À trier", "a TRIER",
                                 unicodedata.normalize("NFD", "À trier"), "WD SmartWare.swstor"])
def test_conteneurs_par_nom(disque, monkeypatch, nom):
    monkeypatch.setattr(scan, "SEUIL_UNITE", 1)
    fichier(disque / nom / "Jeux" / "a.bin", 10)
    fichier(disque / nom / "Documents" / "b.doc", 10)
    res = scan.scanner(str(disque))
    assert _unites(res) == sorted([os.path.join(nom, "Documents"), os.path.join(nom, "Jeux")])


def test_conteneurs_imbriques_myBook(disque):
    base = disque / "WD SmartWare.swstor" / "PC-ALEX"
    fichier(base / "Trié" / "Documents" / "a.doc")
    fichier(base / "A trier" / "Sauvegardes" / "PC 2018" / "b.doc")
    fichier(base / "A trier" / "Downloads" / "c.zip")
    res = scan.scanner(str(disque))
    assert _unites(res) == sorted([
        os.path.join("WD SmartWare.swstor", "PC-ALEX", "A trier", "Downloads"),
        os.path.join("WD SmartWare.swstor", "PC-ALEX", "A trier", "Sauvegardes", "PC 2018"),
        os.path.join("WD SmartWare.swstor", "PC-ALEX", "Trié", "Documents")])
    # « PC-ALEX » porte « Trié » et « A trier » : c'est la racine d'un rangement, un conteneur.


def test_dossier_sans_trie_dans_un_swstor_est_une_unite(disque):
    fichier(disque / "WD SmartWare.swstor" / "PC-ALEX" / "Users" / "a.doc")
    res = scan.scanner(str(disque))
    assert _unites(res) == [os.path.join("WD SmartWare.swstor", "PC-ALEX")]


def test_profil_prouve_nomme_trie_reste_une_unite(disque):
    fichier(disque / "Sauvegardes" / "Trié" / "NTUSER.DAT")
    fichier(disque / "Sauvegardes" / "Trié" / "Documents" / "a.doc")
    res = scan.scanner(str(disque))
    assert _unites(res) == [os.path.join("Sauvegardes", "Trié")]


def test_nom_qui_contient_trier_sans_l_etre(disque):
    fichier(disque / "Photos à trier plus tard" / "a.jpg")
    fichier(disque / "Photos à trier plus tard" / "x" / "b.jpg")
    res = scan.scanner(str(disque))
    assert _unites(res) == ["Photos à trier plus tard"]


# ================================================================ jeux installés

def _etiquette(res, *morceaux):
    d = res.dossiers[idx_de(res, *morceaux)]
    return d.regen, d.regen_niveau


@pytest.mark.parametrize("nom", ["SteamLibrary", "steamapps", "Battle.net", "Riot Games",
                                 "League of Legends", "GalaxyClient", "Total_War_Arena", "osu!",
                                 "Ubisoft Game Launcher", "EDLaunch", "Paradox Interactive"])
def test_jeux_retires_surs(disque, nom):
    """scan 2.4 : les jeux retirés (décisions du 18-19/11 et du 21/12) sont régénérables « sûrs »."""
    fichier(disque / "Trié" / "Jeux" / nom / "jeu" / "data.pak", 50)
    res = scan.scanner(str(disque))
    assert _etiquette(res, "Trié", "Jeux", nom) == (scan.R_JEUX, scan.SUR)
    assert _etiquette(res, "Trié", "Jeux", nom, "jeu") == (scan.R_JEUX, scan.SUR)
    assert _etiquette(res, "Trié", "Jeux") == (None, None)
    postes = {p.categorie: p for p in scan.bilan_regenerable(res)}
    assert postes[scan.R_JEUX].volume == 50 and postes[scan.R_JEUX].niveau == scan.SUR
    assert "Jeux installés" in scan.rendre_rapport(res, 3)


def test_steam_et_frontier_exigent_leur_sous_dossier(disque):
    fichier(disque / "A" / "Steam" / "steamapps" / "common" / "x.pak")
    fichier(disque / "B" / "Steam" / "notes.txt")
    fichier(disque / "C" / "Frontier" / "EDLaunch" / "x.exe")
    fichier(disque / "D" / "Frontier" / "Elite Dangerous Odyssey" / "x.pak")
    fichier(disque / "E" / "Frontier" / "rapport.doc")
    res = scan.scanner(str(disque))
    assert _etiquette(res, "A", "Steam") == (scan.R_JEUX, scan.SUR)
    assert _etiquette(res, "B", "Steam") == (None, None)
    assert _etiquette(res, "C", "Frontier") == (scan.R_JEUX, scan.SUR)
    assert _etiquette(res, "D", "Frontier") == (scan.R_JEUX, scan.SUR)
    assert _etiquette(res, "E", "Frontier") == (None, None)


@pytest.mark.parametrize("nom", ["jeuGameJam2017", "Jeux GameCube", "cdimages", "PlayStation",
                                 "Pokémon Gemme", "Pokemon prism", "BeebEm", "PeterPan",
                                 "Jurassic Park Operation Genesis", "GarryTopper",
                                 "Lichdom - Battlemage", "THQ", "Dawn of War - Soulstorm",
                                 "Infestation Survivor Stories", "Paradox", "Paradox Interactive 2",
                                 "Jeux", "Steam Screenshots"])
def test_jeux_gardes_jamais_etiquetes(disque, nom):
    fichier(disque / "Trié" / "Jeux" / nom / "sauvegarde.sav")
    res = scan.scanner(str(disque))
    assert _etiquette(res, "Trié", "Jeux", nom) == (None, None)


def test_jeu_dans_une_copie_systeme_reste_sur(disque):
    pc = disque / "PC"
    fichier(pc / "Windows" / "a.dll")
    fichier(pc / "Users" / "x.txt")
    fichier(pc / "Program Files (x86)" / "Steam" / "steamapps" / "a.pak")
    res = scan.scanner(str(disque))
    assert _etiquette(res, "PC", "Program Files (x86)", "Steam", "steamapps") == (scan.R_SYSTEME, scan.SUR)


def test_cache_sous_un_jeu_reste_sur(disque):
    fichier(disque / "AppData" / "Local" / "Battle.net" / "Cache" / "a.bin")
    res = scan.scanner(str(disque))
    assert _etiquette(res, "AppData", "Local", "Battle.net") == (scan.R_JEUX, scan.SUR)
    assert _etiquette(res, "AppData", "Local", "Battle.net", "Cache") == (scan.R_JEUX, scan.SUR)


@pytest.mark.parametrize("donnees", ["userdata", "Screenshots", "screenshot", "Replays", "Saves",
                                     "save", "SaveGames", "Save Games", "Saved Games"])
def test_donnees_de_joueur_sous_un_jeu_restent_copiees(disque, donnees):
    """Sauvegardes, captures et replays ne se réinstallent pas : île « à confirmer » sous le jeu."""
    fichier(disque / "Trié" / "Jeux" / "Steam" / "steamapps" / "common" / "x.pak", 10)
    fichier(disque / "Trié" / "Jeux" / "Steam" / donnees / "123" / "partie.sav", 7)
    fichier(disque / "Trié" / "Jeux" / "osu!" / "Songs" / "a.osz", 5)
    fichier(disque / "Trié" / "Jeux" / "osu!" / donnees / "x.osr", 3)
    res = scan.scanner(str(disque))
    assert _etiquette(res, "Trié", "Jeux", "Steam") == (scan.R_JEUX, scan.SUR)
    assert _etiquette(res, "Trié", "Jeux", "Steam", donnees) == (scan.R_JEUX_DONNEES, scan.A_CONFIRMER)
    assert _etiquette(res, "Trié", "Jeux", "Steam", donnees, "123") == (scan.R_JEUX_DONNEES, scan.A_CONFIRMER)
    assert _etiquette(res, "Trié", "Jeux", "osu!", donnees) == (scan.R_JEUX_DONNEES, scan.A_CONFIRMER)
    assert _etiquette(res, "Trié", "Jeux", "osu!", "Songs") == (scan.R_JEUX, scan.SUR)
    postes = {p.categorie: p for p in scan.bilan_regenerable(res)}
    assert (postes[scan.R_JEUX].volume, postes[scan.R_JEUX_DONNEES].volume) == (15, 10)


def test_donnees_de_joueur_hors_jeu_ou_sous_autre_regenerable(disque):
    """L'île n'existe que sous un jeu retiré : ni sous un autre « sûr », ni hors régénérable."""
    fichier(disque / "Projet" / "package.json")
    fichier(disque / "Projet" / "node_modules" / "lib" / "screenshots" / "a.png")
    fichier(disque / "Perso" / "Screenshots" / "b.png")
    res = scan.scanner(str(disque))
    assert _etiquette(res, "Projet", "node_modules", "lib", "screenshots") == (scan.R_NODE, scan.SUR)
    assert _etiquette(res, "Perso", "Screenshots") == (None, None)


def test_cache_sous_des_donnees_de_joueur_peut_devenir_sur(disque):
    fichier(disque / "AppData" / "Local" / "Battle.net" / "Saves" / "GPUCache" / "c.bin")
    fichier(disque / "AppData" / "Local" / "Battle.net" / "Saves" / "p.sav")
    res = scan.scanner(str(disque))
    assert _etiquette(res, "AppData", "Local", "Battle.net", "Saves") == (scan.R_JEUX_DONNEES, scan.A_CONFIRMER)
    assert _etiquette(res, "AppData", "Local", "Battle.net", "Saves", "GPUCache") == (scan.R_CACHE_APPLI, scan.SUR)


# ================================================================ colonne « Incomplet »

def test_incomplet_oui_herite_vide(disque, sortie, monkeypatch):
    fichier(disque / "A" / "ko" / "a.txt")
    fichier(disque / "A" / "ok" / "b.txt")
    vrai = os.scandir
    monkeypatch.setattr(scan.os, "scandir", lambda c: (_ for _ in ()).throw(PermissionError(13, "x"))
                        if str(c).endswith("ko") else vrai(c))
    res = scan.scanner(str(disque))
    assert scan.incomplet(res.dossiers[idx_de(res, "A", "ko")]) == "oui"
    assert scan.incomplet(res.dossiers[idx_de(res, "A")]) == "hérité"
    assert scan.incomplet(res.dossiers[0]) == "hérité"
    assert scan.incomplet(res.dossiers[idx_de(res, "A", "ok")]) == ""
    _, cs = scan.ecrire_rapports(res, sortie, 3)
    with open(cs, encoding="utf-8-sig", newline="") as f:
        lignes = {l[0]: l for l in csv.reader(f, delimiter=";")}
    col = lignes["Chemin"].index("Incomplet")
    assert lignes[os.path.join("A", "ko")][col] == "oui"
    assert lignes["A"][col] == "hérité"
    assert lignes[os.path.join("A", "ok")][col] == ""
    rapport = scan.rendre_rapport(res, 3)
    assert "ko  [incomplet]" in rapport and "A  [incomplet : sous-dossier]" in rapport


def test_erreur_sur_une_entree_rend_le_dossier_incomplet_oui(disque, monkeypatch):
    fichier(disque / "A" / "a.txt")
    fichier(disque / "A" / "b.txt")
    vrai = scan.classer_entree

    def classe(entree):
        if entree.name == "b.txt":
            raise PermissionError(13, "x")
        return vrai(entree)
    monkeypatch.setattr(scan, "classer_entree", classe)
    res = scan.scanner(str(disque))
    assert scan.incomplet(res.dossiers[idx_de(res, "A")]) == "oui"


# ================================================================ clé des fichiers

def test_cle_fichier():
    k = scan.cle_fichier("Photo.JPG", 10)
    assert k == scan.cle_fichier("photo.jpg", 10)
    assert k == scan.cle_fichier(unicodedata.normalize("NFD", "Photo.JPG"), 10)
    assert scan.cle_fichier("été.txt", 1) == scan.cle_fichier(unicodedata.normalize("NFD", "ÉTÉ.txt"), 1)
    assert k != scan.cle_fichier("photo.jpg", 11)
    assert k != scan.cle_fichier("photo.jpeg", 10)
    assert 0 <= k < 2 ** 64
    # déterministe (pas le hash() de Python, qui change à chaque exécution)
    import hashlib
    attendu = int.from_bytes(hashlib.blake2b(b"a\x001", digest_size=8).digest(), "big")
    assert scan.cle_fichier("A", 1) == attendu


# ================================================================ après la relecture hostile du code

def test_pc_plein_pendant_le_scan_le_scan_continue(disque, sortie, monkeypatch, capsys):
    """Une écriture du temporaire qui échoue (PC plein) n'arrête pas le scan : le rapport est
    écrit, l'inventaire non, le temporaire est effacé, code 1."""
    for i in range(5):
        fichier(disque / f"f{i}.txt", 3)
    vrai = scan._FichierBrut.write
    compte = {"n": 0}

    def write(self, s):
        compte["n"] += 1
        if compte["n"] == 3:
            raise OSError(28, "No space left on device")
        return vrai(self, s)
    monkeypatch.setattr(scan._FichierBrut, "write", write)
    assert scan.main([str(disque), "--sortie", sortie]) == 1
    err = capsys.readouterr().err
    assert "inventaire non écrit" in err and "No space left" in err
    md = glob.glob(os.path.join(sortie, "scan_*.md"))
    assert md and "**5**" in open(md[0], encoding="utf-8").read()   # le scan est allé au bout
    assert not glob.glob(os.path.join(sortie, "fichiers_*.csv.gz"))
    assert restes_temporaires(sortie) == []


def test_fichier_brut_ferme_tout(tmp_path):
    chemin, f, w = scan.ouvrir_brut(str(tmp_path))
    w.writerow(["a", "b"])
    f.close()
    assert f.binaire.closed
    os.remove(chemin)          # supprimable tout de suite (Windows : fichier non tenu)
    open(chemin, "w").close()  # nom déjà pris : jamais écrasé, le suivant est choisi
    chemin2, f2, _ = scan.ouvrir_brut(str(tmp_path))
    f2.close()
    assert chemin2 != chemin and os.path.getsize(chemin) == 0
    with pytest.raises(FileExistsError):
        scan._FichierBrut(chemin)


@pytest.mark.parametrize("garde", ["Lichdom - Battlemage", "Jurassic Park Operation Genesis", "PeterPan"])
def test_jeu_garde_sous_un_jeu_retire_reste_copie(disque, garde):
    """Relecture hostile du cycle 5b : un jeu gardé installé sous SteamLibrary reste copié."""
    fichier(disque / "Trié" / "Jeux" / "SteamLibrary" / "steamapps" / "common" / garde / "jeu.pak", 9)
    fichier(disque / "Trié" / "Jeux" / "SteamLibrary" / "steamapps" / "common" / "Autre" / "x.pak", 4)
    res = scan.scanner(str(disque))
    base = ("Trié", "Jeux", "SteamLibrary", "steamapps", "common")
    assert _etiquette(res, *base, garde) == (None, None)
    assert _etiquette(res, *base, "Autre") == (scan.R_JEUX, scan.SUR)
