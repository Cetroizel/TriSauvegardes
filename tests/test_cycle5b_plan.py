"""Tests du cycle 5b côté plan : jeux retirés (scan.py 2.4), récupération nommée sous une
corbeille et message « racine probablement fausse » (plan.py 1.6)."""
import os
import sys

import pytest

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(ICI))
sys.path.insert(0, ICI)
import plan  # noqa: E402
import scan  # noqa: E402
from test_plan import fichier, verifier_invariant  # noqa: E402
from test_regles import c, j, lancer, par_source, regles_csv  # noqa: E402

ENTETE_R = ("Source", "Destination", "Récupérer")


@pytest.fixture
def disque(tmp_path):
    r = tmp_path / "disque"
    r.mkdir()
    return r


@pytest.fixture
def sortie(tmp_path):
    return tmp_path / "rapports"


def resoudre(res, tmp_path, lignes, entete=ENTETE_R):
    return plan.resoudre_regles(res, plan.lire_fichier_regles(regles_csv(tmp_path, lignes, entete=entete)))


def corbeille(disque):
    rb = disque / "$RECYCLE.BIN" / "S-1-5-21"
    fichier(rb / "$RAB12CD" / "Episode 01.mkv", 40)
    fichier(rb / "$RAB12CD" / "OAV" / "OAV 1.mkv", 30)
    fichier(rb / "$RAB12CD" / "outil" / "node_modules" / "x.js", 9)
    fichier(rb / "$RAB12CD" / "outil" / "package.json", 2)
    fichier(rb / "$RZZ99" / "raccourci.lnk", 5)
    fichier(rb / "$IAB12CD", 1)
    fichier(disque / "Trié" / "Vidéos" / "Animés" / "autre.mkv", 7)


# ================================================================ jeux retirés dans le plan

def test_jeu_retire_non_copie_et_donnees_de_joueur_copiees(disque, sortie, tmp_path):
    fichier(disque / "Trié" / "Jeux" / "Steam" / "steamapps" / "common" / "a.pak", 100)
    fichier(disque / "Trié" / "Jeux" / "Steam" / "userdata" / "42" / "760" / "capture.jpg", 8)
    fichier(disque / "Trié" / "Jeux" / "Lichdom - Battlemage" / "jeu.pak", 12)
    res, md, cs, bilan, L = lancer(disque, sortie, [[c("Trié", "Jeux"), c("Perso", "Jeux")]], tmp_path)
    verifier_invariant(res, bilan, L)
    regen = [l for l in L if l["Décision"] == plan.D_REGEN]
    assert len(regen) == 1 and regen[0]["Source"] == j("Trié", "Jeux", "Steam")
    assert regen[0]["Taille"] == "100" and scan.R_JEUX in regen[0]["Détail"]
    ps = par_source(L)
    capture = ps[j("Trié", "Jeux", "Steam", "userdata", "42", "760", "capture.jpg")]
    assert capture["Décision"] == plan.D_COPIER and capture["Détail"] == plan.X_A_CONFIRMER
    assert capture["Cible"] == c("Perso", "Jeux", "Steam", "userdata", "42", "760", "capture.jpg")
    assert ps[j("Trié", "Jeux", "Lichdom - Battlemage", "jeu.pak")]["Décision"] == plan.D_COPIER


def test_regle_sur_un_jeu_retire_refusee(disque, tmp_path):
    fichier(disque / "Trié" / "Jeux" / "SteamLibrary" / "a.pak")
    res = scan.scanner(str(disque))
    with pytest.raises(plan.ErreurRegles, match="régénérable"):
        resoudre(res, tmp_path, [[c("Trié", "Jeux", "SteamLibrary"), c("Perso", "Jeux"), ""]])


@pytest.mark.parametrize("ile", [
    ("Steam", "userdata"),                                         # données de joueur (à confirmer)
    ("Steam", "steamapps", "common", "Lichdom - Battlemage"),      # jeu gardé sous un jeu retiré
    ("Steam", "steamapps", "common", "Lichdom - Battlemage", "Saves"),   # dans l'île
])
def test_regle_sur_une_ile_sous_un_jeu_retire_acceptee(disque, sortie, tmp_path, ile):
    """Relecture hostile n° 2, constat 7 : une île sous un jeu retiré est copiée comme une
    branche ; une règle peut donc la ranger ailleurs."""
    base = disque / "Trié" / "Jeux"
    fichier(base / "Steam" / "steamapps" / "common" / "a.pak", 100)
    fichier(base / "Steam" / "userdata" / "42" / "capture.jpg", 8)
    fichier(base / "Steam" / "steamapps" / "common" / "Lichdom - Battlemage" / "Saves" / "s1.sav", 6)
    fichier(base / "Steam" / "steamapps" / "common" / "Lichdom - Battlemage" / "jeu.pak", 12)
    res, md, cs, bilan, L = lancer(disque, sortie, [[c("Trié", "Jeux", *ile), c("Perso", "Rangé")]], tmp_path)
    verifier_invariant(res, bilan, L)
    ps = par_source(L)
    regle = [l for l in L if l["Source"].startswith(j("Trié", "Jeux", *ile) + os.sep)]
    assert regle and all(l["Décision"] == plan.D_COPIER for l in regle)
    assert all(l["Cible"].startswith(c("Perso", "Rangé") + "\\") for l in regle)
    assert j("Trié", "Jeux", "Steam", "steamapps", "common", "a.pak") not in ps
    assert any(l["Décision"] == plan.D_REGEN and l["Source"] == j("Trié", "Jeux", "Steam") for l in L)


def test_regle_sous_du_regenerable_dans_une_ile_toujours_refusee(disque, tmp_path):
    """Une île n'efface pas le régénérable qu'elle contient : node_modules sous un jeu gardé."""
    base = disque / "Trié" / "Jeux" / "Steam" / "steamapps" / "common" / "Lichdom - Battlemage"
    fichier(base / "outil" / "node_modules" / "x.js", 3)
    fichier(base / "outil" / "package.json", 2)
    fichier(disque / "Trié" / "Jeux" / "Steam" / "a.pak", 50)
    res = scan.scanner(str(disque))
    with pytest.raises(plan.ErreurRegles, match="régénérable"):
        resoudre(res, tmp_path, [[c("Trié", "Jeux", "Steam", "steamapps", "common",
                                    "Lichdom - Battlemage", "outil", "node_modules"), c("Perso", "X"), ""]])


# ================================================================ récupération nommée

def test_recuperation_sous_corbeille(disque, sortie, tmp_path):
    corbeille(disque)
    src = c("$RECYCLE.BIN", "S-1-5-21", "$RAB12CD")
    res = scan.scanner(str(disque))
    regles = resoudre(res, tmp_path, [[src, c("Perso", "Vidéos", "Animés", "Eyeshield 21"), "oui"],
                                      [c("Trié", "Vidéos", "Animés"), c("Perso", "Vidéos", "Animés"), ""]])
    assert [r.recuperer for r in regles] == [True, False]
    md, cs, bilan = plan.faire_plan(res, str(sortie), regles=regles, nom_regles="r.csv")
    from test_plan import lire_plan
    L = lire_plan(cs, bilan)
    verifier_invariant(res, bilan, L)
    assert plan.statut(bilan) == "COMPLET"
    ps = par_source(L)
    ep = ps[j("$RECYCLE.BIN", "S-1-5-21", "$RAB12CD", "Episode 01.mkv")]
    assert ep["Décision"] == plan.D_COPIER and ep["Détail"] == ""
    assert ep["Cible"] == c("Perso", "Vidéos", "Animés", "Eyeshield 21", "Episode 01.mkv")
    assert ps[j("$RECYCLE.BIN", "S-1-5-21", "$RAB12CD", "OAV", "OAV 1.mkv")]["Cible"] == \
        c("Perso", "Vidéos", "Animés", "Eyeshield 21", "OAV", "OAV 1.mkv")
    # node_modules dans le dossier récupéré : reste régénérable, en une ligne agrégée
    nm = ps[j("$RECYCLE.BIN", "S-1-5-21", "$RAB12CD", "outil", "node_modules")]
    assert nm["Décision"] == plan.D_REGEN
    # le reste de la corbeille : une ligne agrégée, sans les fichiers récupérés
    tete = ps[j("$RECYCLE.BIN")]
    assert tete["Décision"] == plan.D_REGEN and tete["Taille"] == "6"
    texte = open(md, encoding="utf-8").read()
    assert "Récupérations" in texte and "récupéré d'une corbeille" in texte


@pytest.mark.parametrize("valeur", ["oui", "OUI", " Oui "])
def test_valeurs_acceptees(disque, tmp_path, valeur):
    corbeille(disque)
    res = scan.scanner(str(disque))
    r = resoudre(res, tmp_path, [[c("$RECYCLE.BIN", "S-1-5-21", "$RAB12CD"), c("Perso", "A"), valeur]])
    assert r[0].recuperer


@pytest.mark.parametrize("valeur", ["non", "x", "1", "vrai"])
def test_valeur_refusee_avant_le_scan(tmp_path, valeur):
    with pytest.raises(plan.ErreurRegles, match="attendu"):
        plan.lire_fichier_regles(regles_csv(tmp_path, [["A", "Perso\\A", valeur]], entete=ENTETE_R))


def test_deux_colonnes_recuperer_refusees(tmp_path):
    with pytest.raises(plan.ErreurRegles, match="une au plus"):
        plan.lire_fichier_regles(regles_csv(tmp_path, [["A", "Perso\\A", "", ""]],
                                            entete=ENTETE_R + ("Récupérer",)))


@pytest.mark.parametrize("cas", ["hors_regen", "node_modules", "corbeille_elle_meme", "svi"])
def test_recuperer_refuse_hors_corbeille(disque, tmp_path, cas):
    corbeille(disque)
    fichier(disque / "Projet" / "package.json")
    fichier(disque / "Projet" / "node_modules" / "lib" / "a.js")
    fichier(disque / "System Volume Information" / "x" / "y.dat")
    src = {"hors_regen": c("Trié", "Vidéos"), "node_modules": c("Projet", "node_modules", "lib"),
           "corbeille_elle_meme": "$RECYCLE.BIN", "svi": c("System Volume Information", "x")}[cas]
    res = scan.scanner(str(disque))
    with pytest.raises(plan.ErreurRegles, match="corbeille"):
        resoudre(res, tmp_path, [[src, c("Perso", "A"), "oui"]])


def test_regle_sous_corbeille_sans_recuperer_toujours_refusee(disque, tmp_path):
    corbeille(disque)
    res = scan.scanner(str(disque))
    with pytest.raises(plan.ErreurRegles, match="régénérable"):
        resoudre(res, tmp_path, [[c("$RECYCLE.BIN", "S-1-5-21", "$RAB12CD"), c("Perso", "A"), ""]])


def test_regle_imbriquee_dans_une_recuperation(disque, sortie, tmp_path):
    corbeille(disque)
    res = scan.scanner(str(disque))
    src = c("$RECYCLE.BIN", "S-1-5-21", "$RAB12CD")
    regles = resoudre(res, tmp_path, [[src, c("Perso", "Animés", "E21"), "oui"],
                                      [src + "\\OAV", c("Perso", "Animés", "E21 OAV"), ""]])
    md, cs, bilan = plan.faire_plan(res, str(sortie), regles=regles, nom_regles="r.csv")
    from test_plan import lire_plan
    ps = par_source(lire_plan(cs, bilan))
    assert ps[j("$RECYCLE.BIN", "S-1-5-21", "$RAB12CD", "OAV", "OAV 1.mkv")]["Cible"] == \
        c("Perso", "Animés", "E21 OAV", "OAV 1.mkv")


def test_recuperation_dans_une_recuperation_refusee(disque, tmp_path):
    corbeille(disque)
    res = scan.scanner(str(disque))
    src = c("$RECYCLE.BIN", "S-1-5-21", "$RAB12CD")
    with pytest.raises(plan.ErreurRegles, match="déjà comprise"):
        resoudre(res, tmp_path, [[src, c("Perso", "A"), "oui"], [src + "\\OAV", c("Perso", "B"), "oui"]])


def test_sous_dossier_de_corbeille_racine_utilisateur(disque, tmp_path):
    """Le dossier S-1-5-21 (un utilisateur) peut aussi être récupéré en entier."""
    corbeille(disque)
    res = scan.scanner(str(disque))
    r = resoudre(res, tmp_path, [[c("$RECYCLE.BIN", "S-1-5-21"), c("Perso", "Corbeille"), "oui"]])
    assert r[0].recuperer


def test_empreinte_inchangee_sans_recuperation_et_differente_avec(disque, tmp_path):
    corbeille(disque)
    res = scan.scanner(str(disque))
    sans = plan.resoudre_regles(res, [(2, c("Trié", "Vidéos"), c("Perso", "V"))])
    import hashlib
    h = hashlib.blake2b(digest_size=8)
    h.update(c("Trié", "Vidéos").encode() + b"\0" + c("Perso", "V").encode() + b"\n")
    assert plan.empreinte_regles(sans) == h.hexdigest()   # comme plan.py 1.5
    res2 = scan.scanner(str(disque))
    src = c("$RECYCLE.BIN", "S-1-5-21", "$RAB12CD")
    a = plan.resoudre_regles(res2, [(2, src, c("Perso", "V2"), True)])
    b = [plan.Regle(a[0].idx, a[0].source, a[0].destination, a[0].parts, 2, False)]
    assert plan.empreinte_regles(a) != plan.empreinte_regles(b)


def test_la_recuperation_ne_touche_pas_le_disque(disque, tmp_path, monkeypatch):
    corbeille(disque)
    res = scan.scanner(str(disque))
    avant = sorted((p, os.stat(os.path.join(p, f)).st_mtime_ns) for p, _, fs in os.walk(disque) for f in fs)
    import builtins
    vrai_open = builtins.open

    def garde(f, *a, **k):
        assert not str(f).startswith(str(disque)), f"ouverture interdite : {f}"
        return vrai_open(f, *a, **k)
    monkeypatch.setattr(builtins, "open", garde)
    resoudre(res, tmp_path, [[c("$RECYCLE.BIN", "S-1-5-21", "$RAB12CD"), c("Perso", "A"), "oui"]])
    monkeypatch.undo()
    apres = sorted((p, os.stat(os.path.join(p, f)).st_mtime_ns) for p, _, fs in os.walk(disque) for f in fs)
    assert avant == apres


# ================================================================ racine probablement fausse

def test_racine_probablement_fausse(disque, tmp_path):
    fichier(disque / "PC A" / "a.txt")
    res = scan.scanner(str(disque))
    lignes = [[c("Sauvegardes", "PC A"), c("Perso", "A"), ""], [c("Sauvegardes", "PC B"), c("Perso", "B"), ""],
              [c("PC A"), c("Perso", "C"), ""]]
    with pytest.raises(plan.ErreurRegles) as e:
        resoudre(res, tmp_path, lignes)
    assert "probablement fausse" in e.value.erreurs[0]
    assert sum("source absente" in x for x in e.value.erreurs) == 2


def test_pas_d_alerte_pour_une_minorite_d_absentes(disque, tmp_path):
    fichier(disque / "PC A" / "a.txt")
    fichier(disque / "PC B" / "b.txt")
    res = scan.scanner(str(disque))
    lignes = [["PC A", c("Perso", "A"), ""], ["PC B", c("Perso", "B"), ""], ["PC C", c("Perso", "C"), ""]]
    with pytest.raises(plan.ErreurRegles) as e:
        resoudre(res, tmp_path, lignes)
    assert not any("probablement fausse" in x for x in e.value.erreurs)


def test_recuperation_dans_le_contenu_d_une_autre_regle_est_un_conflit(disque, sortie, tmp_path):
    """Comme pour toute règle (cycle 4a) : la destination d'une récupération ne peut pas tomber dans
    un dossier rempli par une autre règle ; il faut une règle sur ce dossier (test précédent)."""
    corbeille(disque)
    res = scan.scanner(str(disque))
    regles = resoudre(res, tmp_path, [
        [c("$RECYCLE.BIN", "S-1-5-21", "$RAB12CD"), c("Perso", "Vidéos", "Animés", "Eyeshield 21"), "oui"],
        [c("Trié", "Vidéos"), c("Perso", "Vidéos"), ""]])
    md, cs, bilan = plan.faire_plan(res, str(sortie), regles=regles, nom_regles="r.csv")
    assert plan.statut(bilan) == "INCOMPLET"


def test_recuperer_refuse_sur_une_ile_deja_copiee(disque, tmp_path):
    """Un .git sous une corbeille est déjà copié (île) : « Récupérer » n'a pas de sens, refusé."""
    corbeille(disque)
    fichier(disque / "$RECYCLE.BIN" / "S-1-5-21" / "$RPROJ" / ".git" / "HEAD", 3)
    res = scan.scanner(str(disque))
    with pytest.raises(plan.ErreurRegles, match="corbeille"):
        resoudre(res, tmp_path, [[c("$RECYCLE.BIN", "S-1-5-21", "$RPROJ", ".git"), c("Perso", "G"), "oui"]])


def test_racine_fausse_seuil_exactement_la_moitie(disque, tmp_path):
    fichier(disque / "PC A" / "a.txt")
    fichier(disque / "PC B" / "b.txt")
    res = scan.scanner(str(disque))
    lignes = [["PC A", c("Perso", "A"), ""], ["PC B", c("Perso", "B"), ""],
              ["PC C", c("Perso", "C"), ""], ["PC D", c("Perso", "D"), ""]]
    with pytest.raises(plan.ErreurRegles) as e:
        resoudre(res, tmp_path, lignes)
    assert not any("probablement fausse" in x for x in e.value.erreurs)
