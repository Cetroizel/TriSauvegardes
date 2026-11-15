"""Tests de scan.py — arborescences fabriquées dans un dossier temporaire."""
import builtins
import csv
import io
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import scan  # noqa: E402

AN_2015 = time.mktime((2015, 6, 1, 12, 0, 0, 0, 0, -1))
AN_2020 = time.mktime((2020, 6, 1, 12, 0, 0, 0, 0, -1))


def fichier(chemin, taille=10, mtime=AN_2015):
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    with open(chemin, "wb") as f:
        f.write(b"x" * taille)
    os.utime(chemin, (mtime, mtime))


def idx_de(res, *morceaux):
    cible = os.path.join(res.racine, *morceaux)
    for i in range(len(res.dossiers)):
        if res.chemin(i) == cible:
            return i
    raise KeyError(cible)


@pytest.fixture
def disque(tmp_path):
    racine = tmp_path / "disque"
    racine.mkdir()
    return racine


@pytest.fixture
def sortie(tmp_path):
    return str(tmp_path / "rapports")


# ---------------------------------------------------------------- cas nominaux

def test_comptes_volumes_categories_annees(disque):
    fichier(disque / "a" / "photo.JPG", 100)
    fichier(disque / "a" / "film.mp4", 1000, AN_2020)
    fichier(disque / "b" / "doc.pdf", 50)
    fichier(disque / "b" / "c" / "inconnu.xyz", 5)
    fichier(disque / "sans_ext", 7)
    res = scan.scanner(str(disque))
    assert not res.interrompu
    assert res.nb_fichiers == 5
    assert res.volume == 1162
    assert len(res.dossiers) == 4
    assert res.cat_nb["Photos"] == 1 and res.cat_volume["Photos"] == 100
    assert res.cat_volume["Vidéos"] == 1000
    assert res.cat_volume["Documents"] == 50
    assert res.cat_volume["Autres"] == 12
    assert res.ext_nb["jpg"] == 1 and res.ext_nb["(sans extension)"] == 1
    assert res.annees[2015] == 162 and res.annees[2020] == 1000
    racine = res.dossiers[0]
    assert racine.sous_fichiers == 5 and racine.sous_volume == 1162 and racine.sous_dossiers == 3
    b = res.dossiers[idx_de(res, "b")]
    assert b.nb_fichiers == 1 and b.sous_fichiers == 2 and b.sous_volume == 55
    assert scan.periode(racine) == "2015–2020"


def test_racine_vide(disque, sortie):
    res = scan.scanner(str(disque))
    assert res.nb_fichiers == 0 and len(res.dossiers) == 1
    md, cs = scan.ecrire_rapports(res, sortie, 3)
    assert "Aucune." in open(md, encoding="utf-8").read()


def test_rapport_complet_et_csv(disque, sortie):
    fichier(disque / "x" / "=cmd" / "a.txt", 3)
    fichier(disque / "x" / "b.jpg", 4)
    res = scan.scanner(str(disque))
    md, cs = scan.ecrire_rapports(res, sortie, 3)
    texte = open(md, encoding="utf-8").read()
    for titre in ("## 1. Résumé", "## 2. Types", "## 3. Volume par année", "## 4. Arborescence",
                  "## 5. Régénérable", "## 6. Sauvegardes", "## 7. Recouvrement",
                  "## 8. Arborescences", "## 9. Les 30", "## 10. Erreurs"):
        assert titre in texte
    brut = open(cs, "rb").read()
    assert brut.startswith(b"\xef\xbb\xbf")
    lignes = list(csv.reader(io.StringIO(brut.decode("utf-8-sig")), delimiter=";"))
    assert lignes[0][0] == "Chemin"
    chemins = [l[0] for l in lignes[1:]]
    assert "(racine)" in chemins
    assert "'" + os.path.join("x", "=cmd") not in chemins  # le préfixe n'est mis qu'en tête de cellule
    assert any(c == os.path.join("x", "=cmd") for c in chemins)  # « x/... » ne commence pas par =
    assert not any(c.startswith("=") for c in chemins)


def test_cellule_formule_neutralisee():
    assert scan.neutraliser_cellule("=SOMME(A1)") == "'=SOMME(A1)"
    assert scan.neutraliser_cellule("+33") == "'+33"
    assert scan.neutraliser_cellule("photo") == "photo"
    assert scan.neutraliser_cellule(12) == 12


def test_dossier_racine_formule_dans_csv(disque, sortie):
    fichier(disque / "=SOMME(1)" / "a.txt", 3)
    res = scan.scanner(str(disque))
    _, cs = scan.ecrire_rapports(res, sortie, 3)
    lignes = list(csv.reader(open(cs, encoding="utf-8-sig"), delimiter=";"))
    assert ["'=SOMME(1)"] == [l[0] for l in lignes[1:] if "SOMME" in l[0]]


def test_arbre_limite_enfants_et_profondeur(disque):
    for i in range(20):
        fichier(disque / f"d{i:02d}" / "f.bin", 100 + i)
    fichier(disque / "d19" / "p1" / "p2" / "p3" / "profond.txt", 1)
    res = scan.scanner(str(disque))
    def arbre(p):
        t = scan.rendre_rapport(res, p)
        return t.split("## 4.")[1].split("## 5.")[0]
    texte = arbre(1)
    assert "5 autres dossiers" in texte
    assert "p1" not in texte
    texte3 = arbre(3)
    assert "p2" in texte3 and "p3" not in texte3


def test_dates_aberrantes(disque):
    fichier(disque / "vieux.txt", 10, mtime=0)
    fichier(disque / "ok.txt", 10)
    res = scan.scanner(str(disque))
    assert res.annees[None] == 10 and res.annees[2015] == 10
    assert "date aberrante" in scan.rendre_rapport(res, 2)
    assert scan.periode(res.dossiers[0]) == "2015"


def test_noms_unicode(disque, sortie):
    fichier(disque / "Été 2014 — mère" / "photo é.jpg", 10)
    res = scan.scanner(str(disque))
    md, _ = scan.ecrire_rapports(res, sortie, 3)
    assert "Été 2014 — mère" in open(md, encoding="utf-8").read()


@pytest.mark.skipif(os.name == "nt", reason="noms d'octets invalides : propre à Linux")
def test_nom_non_decodable(disque, sortie):
    os.makedirs(os.fsencode(str(disque)) + b"/r\xe9pertoire")
    with open(os.fsencode(str(disque)) + b"/r\xe9pertoire/f\xff.jpg", "wb") as f:
        f.write(b"abc")
    res = scan.scanner(str(disque))
    assert res.nb_fichiers == 1
    md, cs = scan.ecrire_rapports(res, sortie, 3)
    assert "\\udce9" in open(md, encoding="utf-8").read()


# ---------------------------------------------------------------- sauvegardes repérées

def test_profil_systeme_et_imbrication(disque):
    base = disque / "Sauvegarde PC 2012"
    for d in ("Windows", "Program Files", "Users"):
        fichier(base / d / "x.dll", 10)
    for d in ("Desktop", "Documents", "Pictures"):
        fichier(base / "Users" / "Papa" / d / "f.txt", 10)
    # une sauvegarde dans la sauvegarde
    for d in ("Mes documents", "Bureau"):
        fichier(base / "Users" / "Papa" / "Documents" / "vieux backup" / d / "g.txt", 10)
    res = scan.scanner(str(disque))
    cands = {res.chemin(c.idx): c for c in scan.reperer_sauvegardes(res)}
    sys_copy = cands[str(base)]
    assert "Copie de disque système" in sys_copy.genres
    papa = cands[str(base / "Users" / "Papa")]
    assert papa.genres[0].startswith("Profil utilisateur")
    assert papa.dans == idx_de(res, "Sauvegarde PC 2012")
    vieux = cands[str(base / "Users" / "Papa" / "Documents" / "vieux backup")]
    assert vieux.dans == idx_de(res, "Sauvegarde PC 2012", "Users", "Papa")


def test_nom_evocateur_seuil_et_annee(disque, monkeypatch):
    monkeypatch.setattr(scan, "SEUIL_NOM_EVOCATEUR", 50)
    fichier(disque / "Backup portable" / "a.txt", 100)
    fichier(disque / "petit backup" / "a.txt", 10)
    fichier(disque / "2009" / "a.txt", 100)
    fichier(disque / "x" / "y" / "2009" / "a.txt", 100)   # trop profond pour l'année seule
    fichier(disque / "Saved Games" / "a.txt", 100)       # « save » n'est pas un mot entier
    res = scan.scanner(str(disque))
    noms = {res.chemin(c.idx) for c in scan.reperer_sauvegardes(res)}
    assert str(disque / "Backup portable") in noms
    assert str(disque / "petit backup") not in noms
    assert str(disque / "2009") in noms
    assert str(disque / "x" / "y" / "2009") not in noms
    assert str(disque / "Saved Games") not in noms


def test_fichiers_image_sauvegarde(disque):
    fichier(disque / "img" / "pc.tib", 30)
    fichier(disque / "img" / "disque.VHDX", 40)
    res = scan.scanner(str(disque))
    assert sorted(t for _, t in res.fichiers_sauvegarde) == [30, 40]
    assert "pc.tib" in scan.rendre_rapport(res, 3)


# ---------------------------------------------------------------- doublons

def _copie(base, taille=100):
    fichier(base / "Photos" / "a.jpg", taille)
    fichier(base / "Photos" / "Vacances" / "b.jpg", 200)
    fichier(base / "Docs" / "c.pdf", 300)


def test_arborescences_identiques_groupe_maximal(disque, monkeypatch):
    monkeypatch.setattr(scan, "SEUIL_DOUBLON", 1)
    _copie(disque / "Sauvegarde 1" / "Cyril")
    fichier(disque / "Sauvegarde 1" / "autre.txt", 1)
    _copie(disque / "Sauvegarde 2" / "Old" / "Cyril")
    res = scan.scanner(str(disque))
    groupes = scan.arborescences_identiques(res)
    assert len(groupes) == 1
    assert {res.chemin(i) for i in groupes[0]} == {
        str(disque / "Sauvegarde 1" / "Cyril"), str(disque / "Sauvegarde 2" / "Old" / "Cyril")}
    texte = scan.rendre_rapport(res, 2)
    assert "Groupe 1" in texte and "Groupe 2" not in texte


def test_casse_ignoree_mais_taille_comptee(disque, monkeypatch):
    monkeypatch.setattr(scan, "SEUIL_DOUBLON", 1)
    _copie(disque / "A" / "Cyril")
    _copie(disque / "B" / "CYRIL")
    fichier(disque / "B" / "en_plus.txt", 1)
    _copie(disque / "C" / "cyril", taille=101)
    res = scan.scanner(str(disque))
    groupes = scan.arborescences_identiques(res)
    chemins = [{res.chemin(i) for i in g} for g in groupes]
    assert {str(disque / "A" / "Cyril"), str(disque / "B" / "CYRIL")} in chemins
    assert not any(str(disque / "C" / "cyril") in g for g in chemins)


def test_parents_a_enfant_unique_identiques(disque, monkeypatch):
    """Deux dossiers qui ne contiennent que la même copie sont eux-mêmes identiques : on montre le plus haut."""
    monkeypatch.setattr(scan, "SEUIL_DOUBLON", 1)
    _copie(disque / "Sauvegarde 1" / "Cyril")
    _copie(disque / "Sauvegarde 2" / "Old" / "Cyril")
    res = scan.scanner(str(disque))
    groupes = scan.arborescences_identiques(res)
    assert [{res.chemin(i) for i in g} for g in groupes] == [
        {str(disque / "Sauvegarde 1"), str(disque / "Sauvegarde 2" / "Old")}]


def test_groupe_de_parents_identiques_masque_les_enfants(disque, monkeypatch):
    monkeypatch.setattr(scan, "SEUIL_DOUBLON", 1)
    _copie(disque / "S1" / "Cyril")
    _copie(disque / "S2" / "Cyril")
    res = scan.scanner(str(disque))
    groupes = scan.arborescences_identiques(res)
    assert [{res.chemin(i) for i in g} for g in groupes] == [{str(disque / "S1"), str(disque / "S2")}]


def test_doublons_seuil_et_dossiers_sans_fichier(disque):
    _copie(disque / "S1")
    _copie(disque / "S2")
    os.makedirs(disque / "vide1")
    os.makedirs(disque / "vide2")
    res = scan.scanner(str(disque))
    assert scan.arborescences_identiques(res) == []  # sous le seuil par défaut de 10 Mo


def test_redondance_nom_taille(disque):
    fichier(disque / "a" / "IMG_1.jpg", 100)
    fichier(disque / "b" / "img_1.jpg", 100)
    fichier(disque / "c" / "IMG_1.jpg", 100)
    fichier(disque / "d" / "IMG_1.jpg", 99)
    fichier(disque / "e" / "vide.txt", 0)
    fichier(disque / "f" / "vide.txt", 0)
    res = scan.scanner(str(disque))
    assert res.redondant_nb == 2 and res.redondant_volume == 200


def test_dossier_incomplet_exclu_des_doublons(disque, monkeypatch):
    monkeypatch.setattr(scan, "SEUIL_DOUBLON", 1)
    _copie(disque / "S1" / "Cyril")
    _copie(disque / "S2" / "Cyril")
    vrai_scandir = os.scandir
    interdit = str(disque / "S2" / "Cyril" / "Docs")

    def faux_scandir(chemin):
        if str(chemin).endswith(interdit):
            raise PermissionError(13, "Accès refusé")
        return vrai_scandir(chemin)

    monkeypatch.setattr(scan.os, "scandir", faux_scandir)
    res = scan.scanner(str(disque))
    assert res.dossiers[idx_de(res, "S2", "Cyril")].incomplet
    assert res.dossiers[0].incomplet
    groupes = scan.arborescences_identiques(res)
    tous = {res.chemin(i) for g in groupes for i in g}
    assert not any(c.startswith(str(disque / "S2")) and "Photos" not in c for c in tous)
    # les sous-dossiers complets restent comparables
    assert str(disque / "S2" / "Cyril" / "Photos") in tous
    assert res.erreurs_par_type == {"Accès refusé": 1}
    assert "[incomplet]" in scan.rendre_rapport(res, 3)


# ---------------------------------------------------------------- garde-fous

def test_aucun_fichier_ouvert_sur_la_racine(disque, monkeypatch):
    _copie(disque / "S1")
    fichier(disque / "z.tib", 5)
    racine = os.path.realpath(str(disque))
    vrai_open = builtins.open
    vrai_os_open = os.open

    def garde(chemin, *a, **k):
        if isinstance(chemin, (str, bytes, os.PathLike)) and \
                os.path.realpath(os.fsdecode(chemin)).startswith(racine):
            raise AssertionError(f"ouverture interdite : {chemin}")
        return vrai_open(chemin, *a, **k)

    def garde_os(chemin, *a, **k):
        if os.path.realpath(os.fsdecode(chemin)).startswith(racine):
            raise AssertionError(f"ouverture interdite : {chemin}")
        return vrai_os_open(chemin, *a, **k)

    monkeypatch.setattr(builtins, "open", garde)
    monkeypatch.setattr(io, "open", garde)
    monkeypatch.setattr(os, "open", garde_os)
    res = scan.scanner(str(disque))
    assert res.nb_fichiers == 4


def test_rien_ecrit_sur_le_disque_scanne(disque, sortie):
    _copie(disque / "S1")
    avant = sorted((r, tuple(sorted(d)), tuple(sorted(f)), ) for r, d, f in os.walk(disque))
    mtimes = {os.path.join(r, n): os.stat(os.path.join(r, n)).st_mtime_ns
              for r, _, fs in os.walk(disque) for n in fs}
    assert scan.main([str(disque), "--sortie", sortie]) == 0
    apres = sorted((r, tuple(sorted(d)), tuple(sorted(f)), ) for r, d, f in os.walk(disque))
    assert avant == apres
    assert mtimes == {os.path.join(r, n): os.stat(os.path.join(r, n)).st_mtime_ns
                      for r, _, fs in os.walk(disque) for n in fs}


def test_sortie_dans_la_racine_refusee(disque, capsys):
    fichier(disque / "a.txt", 1)
    for s in (str(disque), str(disque / "rapports"), str(disque / "a" / ".." / "rapports")):
        assert scan.main([str(disque), "--sortie", s]) == 1
    assert "disque analysé" in capsys.readouterr().err
    assert sorted(os.listdir(disque)) == ["a.txt"]
    res = scan.scanner(str(disque))
    with pytest.raises(ValueError):
        scan.ecrire_rapports(res, str(disque / "r"), 2)
    assert sorted(os.listdir(disque)) == ["a.txt"]


@pytest.mark.skipif(os.name == "nt", reason="liens symboliques : droits administrateur sous Windows")
def test_sortie_via_lien_vers_la_racine_refusee(disque, tmp_path):
    lien = tmp_path / "raccourci"
    os.symlink(disque, lien)
    assert scan.verifier(str(disque), str(lien / "rapports")) is not None


@pytest.mark.skipif(os.name == "nt", reason="liens symboliques : droits administrateur sous Windows")
def test_liens_non_suivis(disque, tmp_path):
    fichier(disque / "a" / "f.txt", 10)
    dehors = tmp_path / "dehors"
    fichier(dehors / "gros.bin", 10_000)
    os.symlink(disque, disque / "a" / "boucle")
    os.symlink(dehors, disque / "vers_dehors")
    os.symlink(dehors / "gros.bin", disque / "lien_fichier.bin")
    res = scan.scanner(str(disque))
    assert res.nb_fichiers == 1 and res.volume == 10
    assert res.nb_liens == 3
    assert "boucle" in scan.rendre_rapport(res, 3)


def test_racine_inexistante(tmp_path, sortie, capsys):
    assert scan.main([str(tmp_path / "nexiste_pas"), "--sortie", sortie]) == 1
    assert "n'existe pas" in capsys.readouterr().err
    assert not os.path.exists(sortie)


def test_racine_est_un_fichier(tmp_path, sortie):
    fichier(tmp_path / "f.txt", 1)
    assert scan.main([str(tmp_path / "f.txt"), "--sortie", sortie]) == 1


def test_profondeur_invalide(disque, sortie):
    assert scan.main([str(disque), "--sortie", sortie, "--profondeur", "0"]) == 1


def test_rapports_jamais_ecrases(disque, sortie, monkeypatch):
    fichier(disque / "a.txt", 1)
    res = scan.scanner(str(disque))
    md1, cs1 = scan.ecrire_rapports(res, sortie, 2)
    with open(md1, "a", encoding="utf-8") as f:
        f.write("MARQUE")
    md2, cs2 = scan.ecrire_rapports(res, sortie, 2)
    md3, _ = scan.ecrire_rapports(res, sortie, 2)
    assert len({md1, md2, md3}) == 3 and md2.endswith("_1.md") and md3.endswith("_2.md")
    assert open(md1, encoding="utf-8").read().endswith("MARQUE")
    assert not [n for n in os.listdir(sortie) if n.endswith(".partiel")]


def test_echec_d_ecriture_ne_laisse_rien(disque, sortie, monkeypatch):
    fichier(disque / "a.txt", 1)
    res = scan.scanner(str(disque))

    def casse(*a, **k):
        raise OSError(28, "Disque plein")

    monkeypatch.setattr(scan, "lignes_csv", casse)
    with pytest.raises(OSError):
        scan.ecrire_rapports(res, sortie, 2)
    assert [n for n in os.listdir(sortie) if n.endswith(".csv") or n.endswith(".partiel")] == []


def test_erreur_d_iteration_en_cours_de_dossier(disque, monkeypatch):
    fichier(disque / "a" / "f1.txt", 1)
    fichier(disque / "a" / "f2.txt", 1)
    vrai = os.scandir

    class Casse:
        def __init__(self, it):
            self.it = it

        def __enter__(self):
            return self

        def __exit__(self, *a):
            self.it.close()

        def __next__(self):
            raise OSError(5, "Erreur d'E/S")

    def faux(chemin):
        it = vrai(chemin)
        return Casse(it) if str(chemin).endswith(os.sep + "a") else it

    monkeypatch.setattr(scan.os, "scandir", faux)
    res = scan.scanner(str(disque))
    assert res.dossiers[idx_de(res, "a")].incomplet
    assert sum(res.erreurs_par_type.values()) == 1


def test_dossier_systeme_refus_attendu(disque, monkeypatch):
    fichier(disque / "System Volume Information" / "x", 1)
    vrai = os.scandir

    def faux(chemin):
        if str(chemin).endswith("System Volume Information"):
            raise PermissionError(13, "Accès refusé")
        return vrai(chemin)

    monkeypatch.setattr(scan.os, "scandir", faux)
    res = scan.scanner(str(disque))
    assert res.erreurs_par_type == {"Dossier système (refus attendu)": 1}


def test_interruption_rapport_partiel(disque, sortie, monkeypatch, capsys):
    _copie(disque / "S1")
    _copie(disque / "S2")
    vrai = os.scandir
    appels = {"n": 0}

    def faux(chemin):
        appels["n"] += 1
        if appels["n"] == 3:
            raise KeyboardInterrupt
        return vrai(chemin)

    monkeypatch.setattr(scan.os, "scandir", faux)
    assert scan.main([str(disque), "--sortie", sortie]) == 130
    md = [n for n in os.listdir(sortie) if n.endswith(".md")][0]
    texte = open(os.path.join(sortie, md), encoding="utf-8").read()
    assert "SCAN INTERROMPU" in texte and "Non calculé" in texte
    assert "INTERROMPU" in capsys.readouterr().out


def test_progression_affichee(disque, monkeypatch):
    for i in range(1000):
        fichier(disque / "a" / f"f{i}.txt", 1)
    lignes = []
    t = iter(range(0, 100000, 10))
    res = scan.scanner(str(disque), afficher=lignes.append, horloge=lambda: next(t))
    assert res.nb_fichiers == 1000 and lignes and "fichiers" in lignes[0]


# ---------------------------------------------------------------- assistant

def _reponses(*valeurs):
    it = iter(valeurs)
    return lambda invite="": next(it)


def test_assistant_nominal(disque, sortie):
    fichier(disque / "a.txt", 1)
    assert scan.main([], entree=_reponses(str(disque), sortie, "2", "o")) == 0
    assert any(n.endswith(".md") for n in os.listdir(sortie))


def test_assistant_valeurs_par_defaut(disque, monkeypatch, tmp_path):
    monkeypatch.setattr(scan, "_sortie_defaut", lambda: str(tmp_path / "defaut"))
    assert scan.assistant(entree=_reponses(str(disque), "", "", "oui"), afficher=lambda *a: None) == (
        os.path.abspath(str(disque)), str(tmp_path / "defaut"), scan.PROFONDEUR_DEFAUT)


@pytest.mark.parametrize("reponses", [
    ("",),                                   # pas de racine
    ("{d}", "{s}", "abc"),                   # profondeur invalide
    ("{d}", "{s}", "-1"),
    ("{d}", "{s}", "2", "n"),                # refus final
    ("{d}", "{d}", "2"),                     # sortie dans la racine
    ("{d}/nexiste", "{s}", "2"),             # racine absente
])
def test_assistant_abandons(disque, sortie, reponses):
    valeurs = [r.format(d=str(disque), s=sortie) for r in reponses]
    assert scan.main([], entree=_reponses(*valeurs)) == 1
    assert not os.path.exists(sortie)


# ---------------------------------------------------------------- utilitaires

def test_taille_lisible():
    assert scan.taille_lisible(0) == "0 o"
    assert scan.taille_lisible(1536) == "1,5 Ko"
    assert scan.taille_lisible(3 * 1024 ** 4) == "3,0 To"
    assert scan.taille_lisible(5000 * 1024 ** 4) == "5000,0 To"


def test_extension():
    assert scan.extension("a.JPG") == "jpg"
    assert scan.extension(".bashrc") == ""
    assert scan.extension("sans") == ""
    assert scan.extension("arch.tar.gz") == "gz"


@pytest.mark.skipif(os.name != "nt", reason="lecteurs Windows")
def test_lecteur_sans_barre_windows():
    assert scan.normaliser_racine("C:") == "C:\\"
    assert scan.chemin_long("C:\\x") == "\\\\?\\C:\\x"
    assert scan.chemin_long("\\\\srv\\part") == "\\\\?\\UNC\\srv\\part"
    assert not scan.est_dans("D:\\rapports", "C:\\")
    assert scan.est_dans("c:\\Sauv\\R", "C:\\sauv")


def test_points_d_analyse_windows_simules(disque, monkeypatch):
    """Jonction et point inconnu non suivis ; dossier OneDrive parcouru ; fichier point d'analyse compté."""
    import types
    fichier(disque / "jonction" / "cache.txt", 1000)
    fichier(disque / "inconnu" / "cache.txt", 1000)
    fichier(disque / "nuage" / "doc.txt", 7)
    fichier(disque / "en_ligne.docx", 5)
    attributs = {  # nom -> (attributs, tag)
        "jonction": (0x400, 0xA0000003),   # IO_REPARSE_TAG_MOUNT_POINT
        "inconnu": (0x400, 0),             # tag illisible : dans le doute, on ne suit pas
        "nuage": (0x400, 0x9000001A),      # IO_REPARSE_TAG_CLOUD_6 (pas de bit name surrogate)
        "en_ligne.docx": (0x400, 0x9000001A),
    }

    class Entree:
        def __init__(self, e):
            self.e, self.name = e, e.name

        def stat(self, follow_symlinks=True):
            st = self.e.stat(follow_symlinks=False)
            attr, tag = attributs.get(self.name, (0, 0))
            return types.SimpleNamespace(st_mode=st.st_mode, st_size=st.st_size, st_mtime=st.st_mtime,
                                         st_file_attributes=attr, st_reparse_tag=tag)

        def is_symlink(self):
            return False

        def is_junction(self):
            return False

    vrai = os.scandir

    class It:
        def __init__(self, chemin):
            self.it = vrai(chemin)

        def __enter__(self):
            return self

        def __exit__(self, *a):
            self.it.close()

        def __next__(self):
            return Entree(next(self.it))

    monkeypatch.setattr(scan.os, "scandir", It)
    res = scan.scanner(str(disque))
    assert res.nb_liens == 2
    assert res.nb_fichiers == 2 and res.volume == 12


# ================================================================ cycle 2

def _etiquette(res, *morceaux):
    d = res.dossiers[idx_de(res, *morceaux)]
    return (d.regen, d.regen_niveau)


def test_ts_typescript_ou_video(disque):
    fichier(disque / "app.ts", 2000)
    fichier(disque / "film.TS", 6 * 1024 * 1024)
    res = scan.scanner(str(disque))
    assert res.cat_nb["Code / développement"] == 1
    assert res.cat_nb["Vidéos"] == 1


def test_racine_avec_corbeille_n_est_pas_une_copie_systeme(disque):
    fichier(disque / "$RECYCLE.BIN" / "x", 1)
    fichier(disque / "System Volume Information" / "y", 1)
    fichier(disque / "Sauvegardes" / "Windows" / "a.dll", 1)
    fichier(disque / "Sauvegardes" / "Users" / "b.txt", 1)
    res = scan.scanner(str(disque))
    cands = {res.chemin(c.idx): c.genres for c in scan.reperer_sauvegardes(res)}
    assert str(disque) not in cands
    assert "Copie de disque système" in cands[str(disque / "Sauvegardes")]


def test_regles_regenerable(disque):
    p = disque / "proj"
    fichier(p / "package.json", 1)
    fichier(p / "pom.xml", 1)
    fichier(p / "node_modules" / "lib" / "index.js", 100)
    fichier(p / "node_modules" / "lib" / ".git" / "HEAD", 1)       # .git : jamais
    fichier(p / "target" / "app.jar", 50)
    fichier(p / ".svn" / "pristine" / "aa.svn-base", 30)
    fichier(p / ".idea" / "workspace.xml", 3)
    fichier(p / "venv" / "pyvenv.cfg", 1)
    fichier(p / "__pycache__" / "m.pyc", 2)
    fichier(disque / "Photos" / "Target" / "cible.jpg", 10)        # pas de fichier de projet
    fichier(disque / "Photos" / "build" / "maison.jpg", 10)
    fichier(disque / "autre" / "venv" / "notes.txt", 10)           # pas de pyvenv.cfg
    fichier(disque / "Divers" / "Cache" / "important.doc", 10)     # pas sous AppData
    u = disque / "Users" / "moi" / "AppData"
    fichier(u / "Roaming" / "Thunderbird" / "prefs.js", 5)
    fichier(u / "Local" / "Temp" / "t.tmp", 7)
    fichier(u / "Local" / "Google" / "Chrome" / "User Data" / "Default" / "Cache" / "f_0001", 8)
    fichier(u / "Local" / "Android" / "Sdk" / "platforms" / "a.jar", 9)
    fichier(disque / ".thumbnails" / "t.jpg", 4)
    res = scan.scanner(str(disque))
    S, C = scan.SUR, scan.A_CONFIRMER
    assert _etiquette(res, "proj", "node_modules") == (scan.R_NODE, S)
    assert _etiquette(res, "proj", "node_modules", "lib") == (scan.R_NODE, S)
    assert _etiquette(res, "proj", "node_modules", "lib", ".git") == (None, None)
    assert _etiquette(res, "proj", "target") == (scan.R_SORTIES, S)
    assert _etiquette(res, "proj", ".svn") == (scan.R_SVN, C)
    assert _etiquette(res, "proj", ".svn", "pristine") == (scan.R_SVN, C)
    assert _etiquette(res, "proj", ".idea") == (scan.R_IDE, C)
    assert _etiquette(res, "proj", "venv") == (scan.R_PYTHON, S)
    assert _etiquette(res, "proj", "__pycache__") == (scan.R_PYTHON, S)
    assert _etiquette(res, "Photos", "Target") == (None, None)
    assert _etiquette(res, "Photos", "build") == (None, None)
    assert _etiquette(res, "autre", "venv") == (None, None)
    assert _etiquette(res, "Divers", "Cache") == (None, None)
    assert _etiquette(res, "Users", "moi", "AppData") == (scan.R_APPDATA, C)
    assert _etiquette(res, "Users", "moi", "AppData", "Roaming", "Thunderbird") == (scan.R_APPDATA, C)
    assert _etiquette(res, "Users", "moi", "AppData", "Local", "Temp") == (scan.R_CACHE_APPLI, S)
    assert _etiquette(res, "Users", "moi", "AppData", "Local", "Google", "Chrome", "User Data",
                      "Default", "Cache") == (scan.R_CACHE_APPLI, S)
    assert _etiquette(res, "Users", "moi", "AppData", "Local", "Android", "Sdk") == (scan.R_ANDROID, S)
    assert _etiquette(res, ".thumbnails") == (scan.R_VIGNETTES, S)
    assert _etiquette(res, "Users") == (None, None)


def test_copie_systeme_et_fichiers_systeme(disque):
    base = disque / "PC" / "2022-09-26"
    fichier(base / "Windows" / "System32" / "k.dll", 100)
    fichier(base / "Program Files" / "App" / "a.exe", 50)
    fichier(base / "ProgramData" / "Licence" / "l.lic", 5)
    fichier(base / "Windows.old" / "Users" / "moi" / "Documents" / "lettre.doc", 20)
    fichier(base / "Users" / "moi" / "Documents" / "cv.doc", 3)
    fichier(base / "pagefile.sys", 1000)
    fichier(base / "Users" / "moi" / "crash.dmp", 400)
    res = scan.scanner(str(disque))
    S, C = scan.SUR, scan.A_CONFIRMER
    assert _etiquette(res, "PC", "2022-09-26", "Windows") == (scan.R_SYSTEME, S)
    assert _etiquette(res, "PC", "2022-09-26", "Windows", "System32") == (scan.R_SYSTEME, S)
    assert _etiquette(res, "PC", "2022-09-26", "Program Files") == (scan.R_SYSTEME, S)
    assert _etiquette(res, "PC", "2022-09-26", "ProgramData") == (scan.R_PROGRAMDATA, C)
    assert _etiquette(res, "PC", "2022-09-26", "Windows.old") == (None, None)
    postes = {p.categorie: p for p in scan.bilan_regenerable(res)}
    assert postes[scan.R_SYSTEME].volume == 150 and postes[scan.R_SYSTEME].dossiers == 2
    assert postes[scan.R_FICHIERS].volume == 1400 and postes[scan.R_FICHIERS].fichiers == 2
    assert postes[scan.R_PROGRAMDATA].volume == 5
    total = sum(p.volume for p in postes.values())
    assert total == 1555
    texte = scan.rendre_rapport(res, 4)
    assert "## 5. Régénérable" in texte and "1,5 Ko** sûr" in texte


def test_bilan_sans_double_comptage(disque):
    u = disque / "Users" / "moi" / "AppData"
    fichier(u / "Roaming" / "x.dat", 10)
    fichier(u / "Local" / "Temp" / "a" / "t.tmp", 20)
    fichier(u / "Local" / "Temp" / "b" / "t2.tmp", 30)
    fichier(disque / "doc.txt", 1)
    res = scan.scanner(str(disque))
    postes = {p.categorie: p for p in scan.bilan_regenerable(res)}
    assert postes[scan.R_APPDATA].volume == 10
    assert postes[scan.R_CACHE_APPLI].volume == 50
    assert postes[scan.R_CACHE_APPLI].dossiers == 1
    assert postes[scan.R_CACHE_APPLI].chemins[0][0] == 50
    assert sum(p.volume for p in postes.values()) + 1 == res.volume


def test_regenerable_exclu_de_la_redondance_et_des_doublons(disque, monkeypatch):
    monkeypatch.setattr(scan, "SEUIL_DOUBLON", 1)
    for n, proj in enumerate(("p1", "p2", "p3")):
        fichier(disque / proj / "package.json", 1 + n)
        fichier(disque / proj / "node_modules" / "lib" / "index.js", 100)
        fichier(disque / proj / f"code_{proj}.ts", 5)
    fichier(disque / "a" / "photo.jpg", 70)
    fichier(disque / "b" / "photo.jpg", 70)
    res = scan.scanner(str(disque))
    assert res.redondant_nb == 1 and res.redondant_volume == 70
    groupes = scan.arborescences_identiques(res)
    tous = {res.chemin(i) for g in groupes for i in g}
    assert not any("node_modules" in c for c in tous)


def test_unites_et_recouvrement(disque, monkeypatch):
    monkeypatch.setattr(scan, "SEUIL_UNITE", 1)
    pc = disque / "Sauvegardes" / "PC Travail"
    for i in range(4):
        fichier(pc / "2020-10-20" / "Documents" / f"f{i}.doc", 100)
    for i in range(4):
        fichier(pc / "2022-09-26" / "Documents" / f"f{i}.doc", 100)   # copie de 2020 + nouveautés
    for i in range(4, 8):
        fichier(pc / "2022-09-26" / "Documents" / f"f{i}.doc", 100)
    fichier(pc / "2022-09-26" / "node_modules" / "f0.doc", 100)        # régénérable : ignoré
    fichier(disque / "Sauvegardes" / "Téléphone" / "IMG_1.jpg", 300)
    fichier(disque / "Sauvegardes" / "Téléphone" / "copie" / "IMG_1.jpg", 300)  # même unité
    fichier(disque / "Sauvegardes" / "Téléphone" / "IMG_2.jpg", 50)
    fichier(disque / "Divers" / "IMG_2.jpg", 50)
    res = scan.scanner(str(disque))
    noms = {_rel(res, u.idx): u for u in res.unites}
    assert set(noms) == {os.path.join("Sauvegardes", "PC Travail", "2020-10-20"),
                         os.path.join("Sauvegardes", "PC Travail", "2022-09-26"),
                         os.path.join("Sauvegardes", "Téléphone"), "Divers"}
    a = noms[os.path.join("Sauvegardes", "PC Travail", "2020-10-20")]
    b = noms[os.path.join("Sauvegardes", "PC Travail", "2022-09-26")]
    t = noms[os.path.join("Sauvegardes", "Téléphone")]
    assert (a.volume, a.ailleurs) == (400, 400)
    assert (b.volume, b.ailleurs) == (800, 400)
    assert (t.volume, t.fichiers, t.ailleurs) == (350, 2, 50)   # doublon interne non compté
    texte = scan.rendre_rapport(res, 3)
    section = texte.split("## 7.")[1].split("## 8.")[0]
    assert "100 % | 50 %" in section
    assert "Surtout dans" in section


def _rel(res, idx):
    return scan._rel(res, idx)


def test_unites_racine_sans_dossier_sauvegardes(disque, monkeypatch):
    monkeypatch.setattr(scan, "SEUIL_UNITE", 1)
    fichier(disque / "PC A" / "x.doc", 10)
    fichier(disque / "PC B" / "x.doc", 10)
    fichier(disque / "$RECYCLE.BIN" / "y", 10)
    res = scan.scanner(str(disque))
    assert sorted(_rel(res, u.idx) for u in res.unites) == ["PC A", "PC B"]
    assert res.couples and res.couples[0][2] == 10


def test_petites_unites_masquees(disque):
    fichier(disque / "A" / "x.doc", 10)
    fichier(disque / "B" / "x.doc", 10)
    res = scan.scanner(str(disque))
    section = scan.rendre_rapport(res, 2).split("## 7.")[1].split("## 8.")[0]
    assert "Aucune unité de plus de" in section


def test_arbre_tronque(disque, monkeypatch):
    monkeypatch.setattr(scan, "LIGNES_ARBRE_MAX", 5)
    for i in range(10):
        fichier(disque / f"d{i}" / "f.txt", 1)
    res = scan.scanner(str(disque))
    texte = scan.rendre_rapport(res, 3)
    arbre = texte.split("## 4.")[1].split("## 5.")[0]
    assert arbre.count("fichiers") <= 5
    assert "Arbre tronqué" in arbre


def test_etiquette_dans_l_arbre_et_le_csv(disque, sortie):
    fichier(disque / "proj" / "package.json", 1)
    fichier(disque / "proj" / "node_modules" / "lib" / "i.js", 1)
    res = scan.scanner(str(disque))
    arbre = scan.rendre_rapport(res, 4).split("## 4.")[1].split("## 5.")[0]
    assert arbre.count("[régénérable]") == 1
    _, cs = scan.ecrire_rapports(res, sortie, 3)
    lignes = list(csv.reader(open(cs, encoding="utf-8-sig"), delimiter=";"))
    assert lignes[0][-1] == "Régénérable"
    col = {l[0]: l[-1] for l in lignes[1:]}
    assert col[os.path.join("proj", "node_modules")] == f"sûr : {scan.R_NODE}"
    assert col["proj"] == ""


def test_interruption_sans_recouvrement(disque, sortie, monkeypatch):
    fichier(disque / "A" / "x.doc", 10)
    fichier(disque / "B" / "x.doc", 10)
    vrai = os.scandir
    appels = {"n": 0}

    def faux(chemin):
        appels["n"] += 1
        if appels["n"] == 2:
            raise KeyboardInterrupt
        return vrai(chemin)

    monkeypatch.setattr(scan.os, "scandir", faux)
    res = scan.scanner(str(disque))
    assert res.interrompu and res.unites == [] and res.couples == []
    assert "Non calculé" in scan.rendre_rapport(res, 2).split("## 7.")[1].split("## 8.")[0]


def test_ctrl_c_pendant_l_analyse(disque, sortie, monkeypatch):
    fichier(disque / "A" / "x.doc", 10)

    def casse(res):
        raise KeyboardInterrupt

    monkeypatch.setattr(scan, "analyser_fichiers", casse)
    assert scan.main([str(disque), "--sortie", sortie]) == 130
    md = [n for n in os.listdir(sortie) if n.endswith(".md")][0]
    assert "SCAN INTERROMPU" in open(os.path.join(sortie, md), encoding="utf-8").read()


def test_fichier_hors_unite_puis_dans_deux_unites(disque, monkeypatch):
    monkeypatch.setattr(scan, "SEUIL_UNITE", 1)
    sv = disque / "Sauvegardes"
    fichier(sv / "lisez-moi.doc", 40)            # directement dans le conteneur : hors unité
    fichier(sv / "A" / "lisez-moi.doc", 40)
    fichier(sv / "A" / "sous" / "lisez-moi.doc", 40)   # doublon interne à A
    fichier(sv / "B" / "lisez-moi.doc", 40)
    res = scan.scanner(str(disque))
    u = {_rel(res, x.idx): x for x in res.unites}
    a, b = u[os.path.join("Sauvegardes", "A")], u[os.path.join("Sauvegardes", "B")]
    assert (a.volume, a.fichiers, a.ailleurs) == (40, 1, 40)
    assert (b.volume, b.fichiers, b.ailleurs) == (40, 1, 40)
    assert [v for _, _, v in res.couples] == [40]
    assert res.redondant_nb == 3 and res.redondant_volume == 120


def test_fichier_banal_exclu_des_couples(disque, monkeypatch):
    monkeypatch.setattr(scan, "SEUIL_UNITE", 1)
    monkeypatch.setattr(scan, "UNITES_MAX_PAR_FICHIER", 3)
    for i in range(5):
        fichier(disque / f"U{i}" / "desktop.ini", 10)
    fichier(disque / "U0" / "photo.jpg", 100)
    fichier(disque / "U1" / "photo.jpg", 100)
    res = scan.scanner(str(disque))
    assert all(x.ailleurs >= 10 for x in res.unites)
    assert [v for _, _, v in res.couples] == [100]


# ================================================================ cycle 3

def test_doublons_volume_utile_hors_regenerable(disque, monkeypatch):
    monkeypatch.setattr(scan, "SEUIL_DOUBLON", 50)
    for s in ("S1", "S2"):
        fichier(disque / s / "web" / "package.json", 1)
        fichier(disque / s / "web" / "src.ts", 10)
        fichier(disque / s / "web" / "node_modules" / "gros.js", 1000)
        fichier(disque / s / f"autre_{s}.txt", 1)
    res = scan.scanner(str(disque))
    assert scan.arborescences_identiques(res) == []   # 11 o utiles < seuil de 50 o
    monkeypatch.setattr(scan, "SEUIL_DOUBLON", 5)
    groupes = scan.arborescences_identiques(res)
    assert len(groupes) == 1
    section = scan.rendre_rapport(res, 2).split("## 8.")[1].split("## 9.")[0]
    assert "11 o utiles" in section and "régénérable non compté" in section and "11 o en trop" in section


def test_surtout_dans_masque_sous_1_pourcent(disque, monkeypatch):
    monkeypatch.setattr(scan, "SEUIL_UNITE", 1)
    fichier(disque / "A" / "commun.doc", 1)
    fichier(disque / "A" / "gros.doc", 1000)
    fichier(disque / "B" / "commun.doc", 1)
    res = scan.scanner(str(disque))
    section = scan.rendre_rapport(res, 2).split("## 7.")[1].split("## 8.")[0]
    ligne_a = [l for l in section.splitlines() if l.startswith("| A |")][0]
    assert ligne_a.endswith("| — |")
    ligne_b = [l for l in section.splitlines() if l.startswith("| B |")][0]
    assert "A (100 %)" in ligne_b


def test_erreur_propre_et_marqueurs_dossiers(disque, monkeypatch):
    fichier(disque / "P" / "Documents" / "f.txt", 1)
    fichier(disque / "P" / "documents.txt", 1)
    fichier(disque / "Q" / "x.txt", 1)
    fichier(disque / "Q" / "R" / "y.txt", 1)
    vrai = os.scandir

    def faux(chemin):
        if str(chemin).endswith(os.sep + "R"):
            raise PermissionError(13, "Accès refusé")
        return vrai(chemin)

    monkeypatch.setattr(scan.os, "scandir", faux)
    res = scan.scanner(str(disque))
    p = res.dossiers[idx_de(res, "P")]
    assert p.marqueurs_dossiers == {"documents"}
    assert res.dossiers[idx_de(res, "Q")].marqueurs_dossiers is None
    assert res.dossiers[idx_de(res, "Q", "R")].erreur_propre
    q = res.dossiers[idx_de(res, "Q")]
    assert q.incomplet and not q.erreur_propre


def test_profil_strict(disque):
    fichier(disque / "u1" / "NTUSER.DAT", 1)
    fichier(disque / "u1" / "x.txt", 1)
    fichier(disque / "u2" / "AppData" / "a", 1)
    for d in ("Bureau", "Documents", "Images"):
        fichier(disque / "u3" / d / "f", 1)
    for d in ("Documents", "Mes documents"):           # même rôle : 1 seul
        fichier(disque / "u4" / d / "f", 1)
    fichier(disque / "u4" / "Images" / "f", 1)
    fichier(disque / "u5" / "ntuser.dat" / "f", 1)      # un dossier, pas le fichier
    res = scan.scanner(str(disque))
    strict = {n: scan.est_profil_strict(res.dossiers[idx_de(res, n)]) for n in ("u1", "u2", "u3", "u4", "u5")}
    assert strict == {"u1": True, "u2": True, "u3": True, "u4": False, "u5": False}
    assert not scan.est_profil_strict(res.dossiers[0])


def test_copies_en_vrac_n_avalent_pas_le_conteneur(disque, monkeypatch):
    """Relecture I1 : « Sauvegardes » avec Bureau, Documents, Images en vrac reste un conteneur."""
    monkeypatch.setattr(scan, "SEUIL_UNITE", 1)
    sv = disque / "Sauvegardes"
    for d in ("Bureau", "Documents", "Images"):
        fichier(sv / d / "f.txt", 1)
    for i in range(3):
        fichier(sv / "PC Travail" / "2020-10-20" / f"f{i}.doc", 100)
        fichier(sv / "PC Travail" / "2022-09-26" / f"f{i}.doc", 100)
    res = scan.scanner(str(disque))
    noms = sorted(scan._rel(res, u.idx) for u in res.unites)
    assert len(noms) == 5 and os.path.join("Sauvegardes", "PC Travail", "2022-09-26") in noms
    assert any(v == 300 for _, _, v in res.couples)


def test_profil_fort_reste_une_unite(disque):
    base = disque / "Sauvegarde PC Cyril"
    fichier(base / "AppData" / "x", 1)
    fichier(base / "2019-01-01" / "a", 1)
    fichier(base / "2019-02-01" / "b", 1)
    res = scan.scanner(str(disque))
    assert [scan._rel(res, u.idx) for u in res.unites] == ["Sauvegarde PC Cyril"]


def test_frontiere_1_pourcent(disque, monkeypatch):
    monkeypatch.setattr(scan, "SEUIL_UNITE", 1)
    fichier(disque / "A" / "commun.doc", 10)
    fichier(disque / "A" / "gros.doc", 990)        # 10/1000 = 1,0 % : affiché
    fichier(disque / "B" / "commun.doc", 10)
    fichier(disque / "B" / "gros_b.doc", 1000)
    fichier(disque / "C" / "petit.doc", 4)
    fichier(disque / "C" / "x.doc", 1000)          # 4/1004 = 0,4 % : masqué
    fichier(disque / "D" / "petit.doc", 4)
    res = scan.scanner(str(disque))
    section = scan.rendre_rapport(res, 2).split("## 7.")[1].split("**Couples")[0]
    ligne = {l.split("|")[1].strip(): l for l in section.splitlines() if l.startswith("| ") and "|" in l[2:]}
    assert ligne["A"].endswith("B (1 %) |")
    assert ligne["C"].endswith("| — |")


def test_profil_strict_negatifs(disque, tmp_path):
    for d in ("Desktop", "Documents", "Pictures"):
        fichier(disque / "projet" / d / "f", 1)
    fichier(disque / "projet" / "package.json", 1)
    for d in ("Desktop", "Documents", "Pictures"):
        fichier(disque / "Documents" / d / "f", 1)        # nom standard lui-même
    os.makedirs(disque / "liens")
    fichier(tmp_path / "ailleurs" / "NTUSER.DAT", 1)
    os.makedirs(tmp_path / "ailleurs" / "AppData")
    if os.name != "nt":
        os.symlink(tmp_path / "ailleurs" / "NTUSER.DAT", disque / "liens" / "NTUSER.DAT")
        os.symlink(tmp_path / "ailleurs" / "AppData", disque / "liens" / "AppData")
    res = scan.scanner(str(disque))
    for n in ("projet", "Documents", "liens"):
        assert not scan.est_profil_strict(res.dossiers[idx_de(res, n)]), n


def test_erreur_propre_apres_entree_illisible(disque, monkeypatch):
    fichier(disque / "a" / "f.txt", 1)
    vrai = scan.classer_entree

    def faux(e):
        if e.name == "f.txt":
            raise OSError(5, "E/S")
        return vrai(e)

    monkeypatch.setattr(scan, "classer_entree", faux)
    res = scan.scanner(str(disque))
    assert res.dossiers[idx_de(res, "a")].erreur_propre


def test_volumes_utiles_sans_fichiers_systeme(disque):
    fichier(disque / "a" / "doc.txt", 10)
    fichier(disque / "a" / "hiberfil.sys", 1000)
    fichier(disque / "a" / "node_modules" / "x.js", 500)
    res = scan.scanner(str(disque))
    vol = scan.volumes_utiles(res)
    assert vol[idx_de(res, "a")] == 10 and vol[0] == 10
