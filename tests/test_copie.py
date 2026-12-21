"""Tests de copie.py (cycle 4b) et de l'identité du disque de plan.py 1.4.

Les volumes sont simulés : `identite_volume` est remplacée par une fonction qui attribue un numéro
de série selon le dossier (src = disque source, G et H = deux disques de destination).
"""
import builtins
import csv
import errno
import hashlib
import json
import os
import shutil
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import copie  # noqa: E402
import plan  # noqa: E402
import scan  # noqa: E402
import trisauvegardes  # noqa: E402

AN_2015 = time.mktime((2015, 6, 1, 12, 0, 0, 0, 0, -1))
AN_2019 = time.mktime((2019, 3, 4, 8, 30, 0, 0, 0, -1))


def fichier(chemin, contenu=b"x" * 10, mtime=AN_2015):
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    with open(chemin, "wb") as f:
        f.write(contenu)
    os.utime(chemin, (mtime, mtime))


def photo_arbre(racine):
    """Arborescence de test : une sauvegarde avec projet, documents, noms variés."""
    fichier(os.path.join(racine, "Sauvegardes", "PC", "Documents", "rapport.docx"), b"doc" * 100)
    fichier(os.path.join(racine, "Sauvegardes", "PC", "Documents", "vide.txt"), b"")
    fichier(os.path.join(racine, "Sauvegardes", "PC", "Documents", "notes.partiel"), b"vrai fichier")
    fichier(os.path.join(racine, "Sauvegardes", "PC", "Images", "été 2019", "IMG_0001.jpg"),
            os.urandom(5000), AN_2019)
    fichier(os.path.join(racine, "Sauvegardes", "PC", "Images", "été 2019", "IMG_0002.jpg"),
            os.urandom(3000), AN_2019)
    fichier(os.path.join(racine, "Sauvegardes", "PC", "Projets", "app", "pom.xml"), b"<project/>")
    fichier(os.path.join(racine, "Sauvegardes", "PC", "Projets", "app", "src", "Main.java"), b"class M{}")
    fichier(os.path.join(racine, "Sauvegardes", "PC", "Musique", "a" * 180 + ".mp3"), os.urandom(2000))
    for i in range(30):
        fichier(os.path.join(racine, "Sauvegardes", "PC", "Documents", "lot", f"f{i:02d}.txt"),
                f"contenu {i}".encode())


@pytest.fixture
def env(tmp_path, monkeypatch):
    src = tmp_path / "src"
    src.mkdir()
    for d in ("G", "H", "F"):
        (tmp_path / d).mkdir()
    etat = {"ro": True, "fs_dest": "exFAT"}

    def ident(chemin):
        chemin = os.path.abspath(chemin)
        for nom, serie in (("src", "AAAA0001"), ("G", "BBBB0002"), ("H", "CCCC0003"), ("F", "DDDD0004")):
            point = str(tmp_path / nom)
            if chemin == point or chemin.startswith(point + os.sep):
                fs = "NTFS" if nom == "src" else ("FAT32" if nom == "F" else etat["fs_dest"])
                return {"serie": serie, "fs": fs, "nom": nom, "point": point,
                        "lecture_seule": etat["ro"] if nom == "src" else False,
                        "dans_volume": os.path.relpath(chemin, point), "sep": os.sep, "racine": chemin}
        return {"serie": "EEEE0005", "fs": "ext4", "nom": "", "point": os.sep, "lecture_seule": False,
                "dans_volume": os.path.relpath(chemin, os.sep), "sep": os.sep, "racine": chemin}

    monkeypatch.setattr(plan, "identite_volume", ident)
    monkeypatch.setattr(copie, "identite_volume", ident)

    class Env:
        pass
    e = Env()
    e.tmp, e.src, e.out, e.etat = tmp_path, str(src), str(tmp_path / "out"), etat
    e.G, e.H = str(tmp_path / "G" / "Sauvegarde rangée"), str(tmp_path / "H" / "Sauvegarde rangée")
    return e


def faire_plan(env, **kw):
    res = scan.scanner(env.src)
    md, cs, bilan = plan.faire_plan(res, env.out, **kw)
    return cs


def lancer_copie(env, cs, dest, **kw):
    kw.setdefault("afficher", lambda *a: None)
    kw.setdefault("confirmer", False)
    return copie.copier(cs, env.src, dest, env.out, **kw)


def lancer_verif(env, dest, **kw):
    kw.setdefault("afficher", lambda *a: None)
    return copie.verifier(dest, env.out, **kw)


def photo_source(racine):
    """Photographie de la source : chemins, tailles, dates ns, contenus, dates des dossiers."""
    vue = {}
    for d, sous, fichiers in os.walk(racine):
        vue[d] = ("D", os.stat(d).st_mtime_ns, sorted(sous), sorted(fichiers))
        for f in fichiers:
            p = os.path.join(d, f)
            st = os.stat(p)
            with open(p, "rb") as fh:
                vue[p] = ("F", st.st_size, st.st_mtime_ns, st.st_mode, hashlib.sha256(fh.read()).hexdigest())
    return vue


def lignes_copier(cs):
    with open(cs, encoding="utf-8-sig", newline="") as f:
        return [r for r in csv.DictReader(f, delimiter=";") if r["Décision"] == "copier"]


def reecrire_plan(cs, transformer):
    with open(cs, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f, delimiter=";"))
    rows = transformer(rows)
    with open(cs, "w", encoding="utf-8-sig", newline="") as f:
        csv.writer(f, delimiter=";").writerows(rows)


def premiere_copier(rows):
    return next(i for i, r in enumerate(rows) if len(r) > 6 and r[6] == "copier")


# ================================================================ plan.py 1.4

def test_plan_14_identite_dans_la_ligne_de_controle(env):
    photo_arbre(env.src)
    cs = faire_plan(env)
    with open(cs, encoding="utf-8-sig", newline="") as f:
        fin = list(csv.reader(f, delimiter=";"))[-1]
    assert fin[0] == plan.LIGNE_FIN and len(fin) == 11
    ident = json.loads(fin[5])
    assert ident["serie"] == "AAAA0001" and ident["fs"] == "NTFS" and ident["sep"] == os.sep
    assert ident["dans_volume"] == "."
    assert f"scan.py {scan.VERSION} ; plan.py {plan.VERSION}" in fin[7]
    assert plan.VERSION == "1.6" and scan.VERSION == "2.4"
    md = cs[:-4] + ".md"
    assert "Disque : série AAAA0001, NTFS" in open(md, encoding="utf-8").read()


def test_plan_14_et_plan_15_acceptes_par_la_copie(env):
    """plan.py 1.5 n'ajoute que la version du scan dans la colonne Détail de la ligne de contrôle,
    que copie.py ne lit pas : un plan 1.4 (sans elle) reste copiable, et un plan 1.5 aussi."""
    photo_arbre(env.src)
    cs15 = faire_plan(env)
    assert copie.lire_plan(cs15).statut == "COMPLET"

    def en_14(rows):
        fin = rows[-1]
        fin[7] = fin[7].replace(f" ; scan.py {scan.VERSION} ; plan.py {plan.VERSION}", " ; plan.py 1.4")
        assert "scan.py" not in fin[7] and "plan.py 1.4" in fin[7]
        return rows
    cs14 = cs15[:-4] + "_v14.csv"
    shutil.copyfile(cs15, cs14)
    reecrire_plan(cs14, en_14)
    assert copie.lire_plan(cs14).statut == "COMPLET"
    assert lancer_copie(env, cs14, env.G) == 2
    assert lancer_copie(env, cs15, env.H) == 2


def test_identite_volume_reelle_ne_plante_pas(tmp_path):
    ident = plan.identite_volume(str(tmp_path))
    assert "erreur" in ident or (ident["serie"] and ident["sep"] == os.sep)
    assert ident["racine"] == os.path.abspath(str(tmp_path))


def test_plan_sans_identite_refuse(env, monkeypatch):
    photo_arbre(env.src)
    monkeypatch.setattr(plan, "identite_volume", lambda c: {"erreur": "test", "sep": os.sep, "racine": c})
    cs = faire_plan(env)
    with pytest.raises(copie.Refus, match="identité du disque"):
        copie.lire_plan(cs)


# ================================================================ nominal

def test_copie_nominale_puis_verification_complete(env, monkeypatch):
    photo_arbre(env.src)
    avant = photo_source(env.src)
    cs = faire_plan(env)
    # garde : aucun appel modifiant ne doit viser la source
    src = os.path.abspath(env.src)
    for nom in ("remove", "unlink", "rename", "replace", "utime", "link", "chmod", "truncate", "rmdir",
                "mkdir", "makedirs"):
        vrai = getattr(os, nom)

        def garde(*a, _vrai=vrai, _nom=nom, **k):
            for x in a[:2]:
                if isinstance(x, (str, bytes, os.PathLike)) and scan.est_dans(os.fsdecode(x), src):
                    raise AssertionError(f"os.{_nom} sur la source : {x}")
            return _vrai(*a, **k)
        monkeypatch.setattr(os, nom, garde)
    vrai_open = open

    def open_garde(chemin, mode="r", *a, **k):
        if any(c in mode for c in "wax+") and isinstance(chemin, (str, bytes, os.PathLike)) \
                and scan.est_dans(os.fsdecode(chemin), src):
            raise AssertionError(f"ouverture en écriture sur la source : {chemin}")
        return vrai_open(chemin, mode, *a, **k)
    monkeypatch.setattr(copie, "open", open_garde, raising=False)
    code = lancer_copie(env, cs, env.G)
    assert code == 2                       # copie terminée, pas encore vérifiée
    for r in lignes_copier(cs):
        s = os.path.join(env.src, r["Source"])
        d = os.path.join(env.G, *r["Cible"].split("\\"))
        assert open(s, "rb").read() == open(d, "rb").read()
        assert os.stat(d).st_mtime_ns == os.stat(s).st_mtime_ns
    etat = os.path.join(env.G, copie.DOSSIER_ETAT)
    assert os.path.isfile(os.path.join(etat, copie.MARQUEUR))
    assert copie.sha256_fichier(os.path.join(etat, copie.PLAN_COPIE)) == copie.sha256_fichier(cs)
    assert os.listdir(os.path.join(etat, copie.EN_COURS)) == []
    assert lancer_verif(env, env.G, apres_ejection=True) == 0
    m = copie.lire_marqueur(env.G)
    assert m["derniere_verification"]["statut"] == "COMPLET"
    assert photo_source(env.src) == avant


def test_verification_sans_ejection_reste_a_confirmer(env):
    photo_arbre(env.src)
    cs = faire_plan(env)
    lancer_copie(env, cs, env.G)
    assert lancer_verif(env, env.G) == 2
    assert copie.lire_marqueur(env.G)["derniere_verification"]["statut"] == "VÉRIFIÉE (CACHE POSSIBLE)"


def test_noms_unicode_icon_cr_et_zero_octet(env):
    if os.name == "nt":
        pytest.skip("noms avec \\r impossibles sous Windows")
    photo_arbre(env.src)
    fichier(os.path.join(env.src, "Sauvegardes", "Mac", "Icon\r"), b"")
    fichier(os.path.join(env.src, "Sauvegardes", "Mac", "café ☕ 𝄞.txt"), b"unicode")
    cs = faire_plan(env)
    assert lancer_copie(env, cs, env.G) == 2
    assert lancer_verif(env, env.G, apres_ejection=True) == 0


def test_controle_a_blanc_n_ecrit_rien(env):
    photo_arbre(env.src)
    cs = faire_plan(env)
    assert copie.controler(cs, env.src, env.G, env.out, afficher=lambda *a: None) == 0
    assert not os.path.exists(env.G)
    rapports = [f for f in os.listdir(env.out) if f.startswith("controle_")]
    assert len(rapports) == 1
    os.utime(os.path.join(env.src, "Sauvegardes", "PC", "Documents", "rapport.docx"), (AN_2019, AN_2019))
    assert copie.controler(cs, env.src, None, env.out, afficher=lambda *a: None) == 2


# ================================================================ refus du plan

@pytest.mark.parametrize("cas,motif", [
    ("tronque", "tronqué"),
    ("incomplet", "INCOMPLET"),
    ("totaux", "totaux"),
    ("pointpoint", "invalide"),
    ("deuxpoints", "invalide"),
    ("point_final", "invalide"),
    ("reserve", "invalide"),
    ("etat", "_TriSauvegardes"),
    ("double", "double"),
    ("champs", "champs"),
    ("apres_fin", "après la ligne de contrôle"),
    ("entete", "en-tête"),
    ("decision", "décision inconnue"),
    ("hex_faux", "hex"),
    ("plus_un", "invalide"),
    ("alias_etat", "_TriSauvegardes"),
])
def test_plan_refuse(env, cas, motif):
    photo_arbre(env.src)
    cs = faire_plan(env)

    def t(rows):
        i = premiere_copier(rows)
        j = next(k for k in range(i + 1, len(rows)) if len(rows[k]) > 6 and rows[k][6] == "copier")
        if cas == "tronque":
            rows.pop()
        elif cas == "incomplet":
            rows[-1][6] = "INCOMPLET"
        elif cas == "totaux":
            rows[-1][2] = str(int(rows[-1][2]) + 1)
        elif cas == "pointpoint":
            rows[i][8] = "Documents\\..\\x.txt"
        elif cas == "deuxpoints":
            rows[i][8] = "Documents\\x.txt:flux"
        elif cas == "point_final":
            rows[i][8] = "Documents\\x.txt."
        elif cas == "reserve":
            rows[i][8] = "Documents\\CON.txt"
        elif cas == "etat":
            rows[i][8] = "_trisauvegardes\\x.txt"
        elif cas == "double":
            rows[j][8] = rows[i][8].upper()
        elif cas == "champs":
            rows[i].append("x")
        elif cas == "apres_fin":
            rows.append(list(rows[i]))
        elif cas == "entete":
            rows[0][0] = "Chemin"
        elif cas == "decision":
            rows[i][6] = "déplacer"
        elif cas == "hex_faux":
            rows[i][1] = "zz"
        elif cas == "plus_un":
            rows[i][2] = "+" + rows[i][2]
        elif cas == "alias_etat":
            rows[i][8] = "_TRISA~1\\x.txt"
        return rows
    reecrire_plan(cs, t)
    with pytest.raises(copie.Refus, match=motif):
        copie.lire_plan(cs)
    with pytest.raises(copie.Refus):
        lancer_copie(env, cs, env.G)
    assert not os.path.exists(env.G)


def test_cible_qui_est_le_dossier_d_une_autre(env):
    photo_arbre(env.src)
    cs = faire_plan(env)

    def t(rows):
        i = premiere_copier(rows)
        j = next(k for k in range(i + 1, len(rows)) if len(rows[k]) > 6 and rows[k][6] == "copier")
        rows[j][8] = rows[i][8] + "\\dessous.txt"
        return rows
    reecrire_plan(cs, t)
    with pytest.raises(copie.Refus, match="dossier d'une autre"):
        copie.lire_plan(cs)


# ================================================================ refus source et destination

def test_source_non_lecture_seule_refusee_sauf_option(env):
    photo_arbre(env.src)
    cs = faire_plan(env)
    env.etat["ro"] = False
    with pytest.raises(copie.Refus, match="lecture seule"):
        lancer_copie(env, cs, env.G)
    assert not os.path.exists(env.G)
    assert lancer_copie(env, cs, env.G, accepter_source_inscriptible=True) == 2


def test_autre_disque_ou_autre_racine_refuse(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    vraie = copie.identite_volume

    def autre(c):
        d = vraie(c)
        if d["serie"] == "AAAA0001":
            d = {**d, "serie": "AAAA9999"}
        return d
    monkeypatch.setattr(copie, "identite_volume", autre)
    with pytest.raises(copie.Refus, match="pas le disque du plan"):
        lancer_copie(env, cs, env.G)
    monkeypatch.setattr(copie, "identite_volume", vraie)
    with pytest.raises(copie.Refus, match="pas la racine du plan"):
        copie.copier(cs, os.path.join(env.src, "Sauvegardes"), env.G, env.out, confirmer=False,
                     afficher=lambda *a: None)


def test_destination_refusee(env):
    photo_arbre(env.src)
    cs = faire_plan(env)
    os.makedirs(env.G)
    fichier(os.path.join(env.G, "deja.txt"))
    with pytest.raises(copie.Refus, match="pas vide"):
        lancer_copie(env, cs, env.G)
    with pytest.raises(copie.Refus, match="se contiennent"):
        lancer_copie(env, cs, os.path.join(env.src, "copie"))
    with pytest.raises(copie.Refus, match="refusé"):
        lancer_copie(env, cs, os.path.join(env.tmp, "F", "dest"))   # FAT32


def test_meme_volume_refuse(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    vraie = copie.identite_volume
    monkeypatch.setattr(copie, "identite_volume",
                        lambda c: {**vraie(c), "serie": "AAAA0001"} if "G" in c else vraie(c))
    with pytest.raises(copie.Refus, match="même volume"):
        lancer_copie(env, cs, env.G)


def test_destination_d_un_autre_plan_refusee(env):
    photo_arbre(env.src)
    cs = faire_plan(env)
    lancer_copie(env, cs, env.G)
    fichier(os.path.join(env.src, "Sauvegardes", "PC", "Documents", "nouveau.txt"))
    cs2 = faire_plan(env)
    with pytest.raises(copie.Refus, match="AUTRE plan"):
        lancer_copie(env, cs2, env.G)


def test_source_changee_avant_copie_rien_n_est_ecrit(env):
    photo_arbre(env.src)
    cs = faire_plan(env)
    fichier(os.path.join(env.src, "Sauvegardes", "PC", "Documents", "rapport.docx"), b"modifie")
    with pytest.raises(copie.Refus, match="changés ou illisibles depuis le plan"):
        lancer_copie(env, cs, env.G)
    assert not os.path.exists(env.G)


def test_place_insuffisante(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    monkeypatch.setattr(copie, "disk_usage", lambda p: shutil._ntuple_diskusage(10, 10, 10))
    with pytest.raises(copie.Refus, match="Place insuffisante"):
        lancer_copie(env, cs, env.G)
    assert not os.path.exists(env.G)


def test_confirmation_refusee(env):
    photo_arbre(env.src)
    cs = faire_plan(env)
    code = copie.copier(cs, env.src, env.G, env.out, afficher=lambda *a: None,
                        entree=lambda q: "non", confirmer=True)
    assert code == 1 and not os.path.exists(env.G)


def test_deux_instances(env):
    photo_arbre(env.src)
    cs = faire_plan(env)
    lancer_copie(env, cs, env.G)
    v = copie.Verrou(os.path.join(env.G, copie.DOSSIER_ETAT, copie.VERROU))
    try:
        with pytest.raises(copie.Refus, match="déjà"):
            lancer_copie(env, cs, env.G)
        with pytest.raises(copie.Refus, match="déjà"):
            lancer_verif(env, env.G)
    finally:
        v.liberer()
    assert lancer_verif(env, env.G, apres_ejection=True) == 0


def test_python_msys_refuse(monkeypatch, capsys):
    monkeypatch.setattr(sys, "platform", "msys")
    assert copie.main(["verifier", "x"]) == 1
    assert "MSYS" in capsys.readouterr().err


# ================================================================ interruptions et reprise

def test_interruption_puis_reprise(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    vrai = copie.Copieur._copier
    compteur = {"n": 0}

    def coupe(self, e, s, d):
        compteur["n"] += 1
        if compteur["n"] == 5:
            raise KeyboardInterrupt
        return vrai(self, e, s, d)
    monkeypatch.setattr(copie.Copieur, "_copier", coupe)
    assert lancer_copie(env, cs, env.G) == 130
    assert os.listdir(os.path.join(env.G, copie.DOSSIER_ETAT, copie.EN_COURS)) == []
    monkeypatch.setattr(copie.Copieur, "_copier", vrai)
    assert lancer_copie(env, cs, env.G) == 2
    assert lancer_verif(env, env.G, apres_ejection=True) == 0


def test_arret_entre_renommage_et_journal_puis_adoption(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    vrai = copie.renommer_sans_ecraser
    compteur = {"n": 0}

    def renomme_puis_meurt(t, f):
        vrai(t, f)
        compteur["n"] += 1
        if compteur["n"] == 3:
            raise KeyboardInterrupt      # comme un arrêt brutal juste après le renommage
    monkeypatch.setattr(copie, "renommer_sans_ecraser", renomme_puis_meurt)
    assert lancer_copie(env, cs, env.G) == 130
    monkeypatch.setattr(copie, "renommer_sans_ecraser", vrai)
    assert lancer_copie(env, cs, env.G) == 2
    rapport = sorted(f for f in os.listdir(env.out) if f.startswith("copie_") and f.endswith(".md"))[-1]
    assert "Adoptés sous preuve (copie présente mais non journalisée) : 1" in \
        open(os.path.join(env.out, rapport), encoding="utf-8").read()
    assert lancer_verif(env, env.G, apres_ejection=True) == 0


def test_fichier_etranger_a_la_place_d_une_cible_mis_a_l_ecart(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    vrai = copie.Copieur._copier
    compteur = {"n": 0}

    def coupe(self, e, s, d):
        compteur["n"] += 1
        if compteur["n"] == 2:
            raise KeyboardInterrupt
        return vrai(self, e, s, d)
    monkeypatch.setattr(copie.Copieur, "_copier", coupe)
    lancer_copie(env, cs, env.G)
    monkeypatch.setattr(copie.Copieur, "_copier", vrai)
    derniere = lignes_copier(cs)[-1]
    intrus = os.path.join(env.G, *derniere["Cible"].split("\\"))
    fichier(intrus, b"intrus")
    assert lancer_copie(env, cs, env.G) == 2
    rejets = os.path.join(env.G, copie.DOSSIER_ETAT, copie.REJETS)
    contenus = [open(os.path.join(rejets, f), "rb").read() for f in os.listdir(rejets)]
    assert contenus == [b"intrus"]
    assert lancer_verif(env, env.G, apres_ejection=True) == 0


def test_journal_queue_abimee_toleree_milieu_refuse(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    vrai = copie.Copieur._copier
    compteur = {"n": 0}

    def coupe(self, e, s, d):
        compteur["n"] += 1
        if compteur["n"] == 6:
            raise KeyboardInterrupt
        return vrai(self, e, s, d)
    monkeypatch.setattr(copie.Copieur, "_copier", coupe)
    lancer_copie(env, cs, env.G)
    monkeypatch.setattr(copie.Copieur, "_copier", vrai)
    j = os.path.join(env.G, copie.DOSSIER_ETAT, copie.JOURNAL)
    sain = open(j, "rb").read()
    with open(j, "ab") as f:
        f.write(b"copie;3;12;45" + b"\x00" * 50)
    assert lancer_copie(env, cs, env.G) == 2
    assert any("_abime_" in f for f in os.listdir(os.path.dirname(j)))
    info = copie.lire_plan(cs)
    jj = copie.Journal(j, info.sha256, info.n_lignes)
    jj.charger()
    assert not jj.queue_abimee
    assert lancer_verif(env, env.G, apres_ejection=True) == 0
    # une ligne invalide au milieu : refus
    lignes = open(j, "rb").read().split(b"\n")
    lignes.insert(2, b"n'importe quoi")
    open(j, "wb").write(b"\n".join(lignes))
    with pytest.raises(copie.Refus, match="milieu"):
        lancer_copie(env, cs, env.G)
    assert sain  # (le journal sain a bien été écrit au départ)


def test_erreur_destination_arrete_tout_puis_reprise(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    vrai = copie.renommer_sans_ecraser
    compteur = {"n": 0}

    def plein(t, f):
        compteur["n"] += 1
        if compteur["n"] == 4:
            raise OSError(28, "No space left on device")
        return vrai(t, f)
    monkeypatch.setattr(copie, "renommer_sans_ecraser", plein)
    assert lancer_copie(env, cs, env.G) == 2
    rapport = sorted(f for f in os.listdir(env.out) if f.startswith("copie_") and f.endswith(".md"))[-1]
    assert "ARRÊTÉE — destination" in open(os.path.join(env.out, rapport), encoding="utf-8").read()
    assert os.listdir(os.path.join(env.G, copie.DOSSIER_ETAT, copie.EN_COURS)) == []
    monkeypatch.setattr(copie, "renommer_sans_ecraser", vrai)
    assert lancer_copie(env, cs, env.G) == 2
    assert lancer_verif(env, env.G, apres_ejection=True) == 0


# ================================================================ erreurs de lecture et exceptions

def _bloquer_lecture(monkeypatch, motif):
    vrai = open

    def faux_open(chemin, mode="r", *a, **k):
        if "r" in mode and "b" in mode and motif in os.fsdecode(chemin):
            raise PermissionError(13, "Accès refusé (simulé)")
        return vrai(chemin, mode, *a, **k)
    monkeypatch.setattr(copie, "open", faux_open, raising=False)


def test_fichier_illisible_puis_exception_acceptee(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    _bloquer_lecture(monkeypatch, "rapport.docx")
    assert lancer_copie(env, cs, env.G) == 2
    rapport = sorted(f for f in os.listdir(env.out) if f.startswith("copie_") and f.endswith(".md"))[-1]
    texte = open(os.path.join(env.out, rapport), encoding="utf-8").read()
    assert "INCOMPLÈTE" in texte and "rapport.docx" in texte
    assert lancer_verif(env, env.G, apres_ejection=True) == 2
    exc = os.path.join(env.tmp, "exceptions.txt")
    rel = next(r["Source"] for r in lignes_copier(cs) if r["Source"].endswith("rapport.docx"))
    with open(exc, "w", encoding="utf-8") as f:
        f.write("# illisible\n" + rel + "\nSauvegardes/inexistant.txt\n")
    assert lancer_copie(env, cs, env.G, exceptions=exc) == 2
    rapport = sorted(f for f in os.listdir(env.out) if f.startswith("copie_") and f.endswith(".md"))[-1]
    texte = open(os.path.join(env.out, rapport), encoding="utf-8").read()
    assert "COPIE TERMINÉE" in texte and "inexistant" in texte     # exception sans effet listée
    assert lancer_verif(env, env.G, apres_ejection=True, exceptions=exc) == 0
    assert copie.lire_marqueur(env.G)["derniere_verification"]["statut"] == "COMPLET AVEC RÉSERVES"
    nc = sorted(f for f in os.listdir(env.out) if f.startswith("non_copie_"))[-1]
    assert "exception acceptée" in open(os.path.join(env.out, nc), encoding="utf-8-sig").read()


def test_trop_d_erreurs_de_lecture_arrete(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    _bloquer_lecture(monkeypatch, os.sep + "lot" + os.sep)
    monkeypatch.setattr(copie, "ERREURS_SOURCE_MAX", 5)
    assert lancer_copie(env, cs, env.G) == 2
    rapport = sorted(f for f in os.listdir(env.out) if f.startswith("copie_") and f.endswith(".md"))[-1]
    assert "erreurs de lecture d'affilée" in open(os.path.join(env.out, rapport), encoding="utf-8").read()


def test_date_non_reposable(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    vrai = os.utime

    def refuse(p, *a, **k):
        if os.fsdecode(p).endswith(copie.TEMPORAIRE):
            raise OSError(22, "date invalide (simulé)")
        return vrai(p, *a, **k)
    monkeypatch.setattr(os, "utime", refuse)
    assert lancer_copie(env, cs, env.G) == 2
    monkeypatch.setattr(os, "utime", vrai)
    assert lancer_verif(env, env.G, apres_ejection=True) == 0


# ================================================================ vérification

def test_verification_detecte_corruption_troncature_absence_et_surplus(env):
    photo_arbre(env.src)
    cs = faire_plan(env)
    lancer_copie(env, cs, env.G)
    lc = lignes_copier(cs)
    cibles = [os.path.join(env.G, *r["Cible"].split("\\")) for r in lc]
    gros = [c for c in cibles if os.path.getsize(c) > 100]
    corrompu, tronque = gros[0], gros[1]
    absent = cibles[-1]
    st = os.stat(corrompu)
    data = bytearray(open(corrompu, "rb").read())
    data[10] ^= 0xFF
    open(corrompu, "wb").write(bytes(data))
    os.utime(corrompu, ns=(st.st_mtime_ns, st.st_mtime_ns))
    with open(tronque, "r+b") as f:
        f.truncate(50)
    os.remove(absent)
    fichier(os.path.join(env.G, "Documents", "ajout_manuel.txt"))
    assert lancer_verif(env, env.G, apres_ejection=True) == 2
    rejets = os.listdir(os.path.join(env.G, copie.DOSSIER_ETAT, copie.REJETS))
    assert len(rejets) == 2
    assert os.path.exists(os.path.join(env.G, "Documents", "ajout_manuel.txt"))   # jamais supprimé
    rapport = sorted(f for f in os.listdir(env.out) if f.startswith("verification_"))[-1]
    texte = open(os.path.join(env.out, rapport), encoding="utf-8").read()
    assert "empreinte" in texte and "En trop (1)" in texte
    # la copie suivante répare, la vérification passe (le surplus reste signalé, sans bloquer)
    assert lancer_copie(env, cs, env.G) == 2
    assert lancer_verif(env, env.G, apres_ejection=True) == 0


def test_comparaison_prouvee_et_refus_d_une_copie_de_copie(env):
    photo_arbre(env.src)
    cs = faire_plan(env)
    lancer_copie(env, cs, env.G)
    lancer_copie(env, cs, env.H)
    assert lancer_verif(env, env.G, apres_ejection=True) == 0
    assert lancer_verif(env, env.H, apres_ejection=True, comparer=env.G) == 0
    rapport = sorted(f for f in os.listdir(env.out) if f.startswith("verification_"))[-1]
    assert "PROUVÉE" in open(os.path.join(env.out, rapport), encoding="utf-8").read()
    # une copie « robocopy » de G vers un autre disque n'est pas une 2ᵉ copie depuis la source
    autre = os.path.join(env.tmp, "H", "copie_de_G")
    shutil.copytree(env.G, autre)
    assert lancer_verif(env, env.G, apres_ejection=True, comparer=autre) == 2


def test_comparaison_refusee_si_autre_non_verifiee(env):
    photo_arbre(env.src)
    cs = faire_plan(env)
    lancer_copie(env, cs, env.G)
    lancer_copie(env, cs, env.H)
    assert lancer_verif(env, env.H, apres_ejection=True, comparer=env.G) == 2


def test_copie_apres_verification_l_invalide(env):
    photo_arbre(env.src)
    cs = faire_plan(env)
    lancer_copie(env, cs, env.G)
    lancer_verif(env, env.G, apres_ejection=True)
    assert copie.lire_marqueur(env.G)["derniere_verification"]["statut"] == "COMPLET"
    lancer_copie(env, cs, env.G)
    assert copie.lire_marqueur(env.G)["derniere_verification"] is None


# ================================================================ interface

def test_menu_et_commandes(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    assert trisauvegardes.main(["controler", cs, env.src, "--sortie", env.out]) == 0
    reponses = iter(["4", cs, env.src, ""])
    monkeypatch.setattr(copie, "_sortie_defaut", lambda: env.out)
    assert trisauvegardes.main([], entree=lambda q: next(reponses)) == 0
    reponses = iter(["5", cs, env.src, env.G, "", "", "", "COPIER"])
    assert trisauvegardes.main([], entree=lambda q: next(reponses)) == 2
    reponses = iter(["6", env.G, "o", ""])
    assert trisauvegardes.main([], entree=lambda q: next(reponses)) == 0


def test_refus_rendu_en_code_1(env, capsys):
    assert copie.main(["controler", os.path.join(env.tmp, "absent.csv"), env.src]) == 1
    assert "Refus" in capsys.readouterr().err


# ================================================================ non-écrasement et collisions

def test_renommer_sans_ecraser_ne_touche_jamais_une_cible_existante(tmp_path):
    t, f = tmp_path / "t", tmp_path / "f"
    t.write_bytes(b"nouveau")
    f.write_bytes(b"ancien")
    with pytest.raises(FileExistsError):
        copie.renommer_sans_ecraser(str(t), str(f))
    assert f.read_bytes() == b"ancien" and t.read_bytes() == b"nouveau"


def test_vers_rejets_n_ecrase_pas_un_rejet_existant(tmp_path, monkeypatch):
    r = tmp_path / "rejets"
    r.mkdir()
    (r / "7_H_1").write_bytes(b"premier rejet")
    a = tmp_path / "a"
    a.write_bytes(b"second")
    cible = copie.vers_rejets(str(a), str(r), 7, "H")
    assert (r / "7_H_1").read_bytes() == b"premier rejet"
    assert open(cible, "rb").read() == b"second" and not a.exists()


def test_dossier_a_la_place_d_une_cible_collision(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    vrai = copie.Copieur._copier
    compteur = {"n": 0}

    def coupe(self, e, s, d):
        compteur["n"] += 1
        if compteur["n"] == 2:
            raise KeyboardInterrupt
        return vrai(self, e, s, d)
    monkeypatch.setattr(copie.Copieur, "_copier", coupe)
    lancer_copie(env, cs, env.G)
    monkeypatch.setattr(copie.Copieur, "_copier", vrai)
    derniere = lignes_copier(cs)[-1]
    os.makedirs(os.path.join(env.G, *derniere["Cible"].split("\\")))
    assert lancer_copie(env, cs, env.G) == 2
    rapport = sorted(f for f in os.listdir(env.out) if f.startswith("copie_") and f.endswith(".md"))[-1]
    assert "collision" in open(os.path.join(env.out, rapport), encoding="utf-8").read()


def test_nom_non_encodable(env):
    if os.name == "nt" or sys.platform == "darwin":
        pytest.skip("noms en octets invalides : Linux seulement")
    photo_arbre(env.src)
    d = os.path.join(env.src, "Sauvegardes", "Vieux").encode()
    os.makedirs(d)
    with open(d + b"/caf\xe9.txt", "wb") as f:
        f.write(b"latin-1")
    cs = faire_plan(env)
    assert any(r["Source exacte (hex)"] for r in lignes_copier(cs))
    assert lancer_copie(env, cs, env.G) == 2
    assert lancer_verif(env, env.G, apres_ejection=True) == 0


# ================================================================ corrections après relectures

def _couper_apres(monkeypatch, n, cible=("Copieur", "_copier")):
    vrai = getattr(copie.Copieur, cible[1])
    compteur = {"n": 0}

    def coupe(self, *a):
        compteur["n"] += 1
        if compteur["n"] == n:
            raise KeyboardInterrupt
        return vrai(self, *a)
    monkeypatch.setattr(copie.Copieur, cible[1], coupe)
    return lambda: monkeypatch.setattr(copie.Copieur, cible[1], vrai)


def _dernier(env, prefixe):
    f = sorted(x for x in os.listdir(env.out) if x.startswith(prefixe) and x.endswith(".md"))[-1]
    return open(os.path.join(env.out, f), encoding="utf-8").read()


def test_identite_du_plan_stable_entre_pc_et_lecture_seule(env, monkeypatch):
    photo_arbre(env.src)
    cs1 = faire_plan(env)
    vraie = plan.identite_volume
    monkeypatch.setattr(plan, "identite_volume",
                        lambda c: {**vraie(c), "lecture_seule": False, "point": "Z:\\", "nom": "autre",
                                   "racine": "Z:\\"})
    cs2 = faire_plan(env)
    assert cs1 != cs2 and copie.sha256_fichier(cs1) == copie.sha256_fichier(cs2)


def test_comparaison_refusee_si_l_autre_a_ete_videe(env):
    photo_arbre(env.src)
    cs = faire_plan(env)
    lancer_copie(env, cs, env.G)
    lancer_copie(env, cs, env.H)
    assert lancer_verif(env, env.G, apres_ejection=True) == 0
    for x in os.listdir(env.G):
        if x != copie.DOSSIER_ETAT:
            shutil.rmtree(os.path.join(env.G, x))
    assert lancer_verif(env, env.H, apres_ejection=True, comparer=env.G) == 2
    assert "disparu ou changé" in _dernier(env, "verification_")


def test_comparaison_discordante(env):
    photo_arbre(env.src)
    cs = faire_plan(env)
    lancer_copie(env, cs, env.G)
    lancer_copie(env, cs, env.H)
    assert lancer_verif(env, env.G, apres_ejection=True) == 0
    j = os.path.join(env.G, copie.DOSSIER_ETAT, copie.JOURNAL)
    lignes = open(j, encoding="utf-8").read().split("\n")
    champs = lignes[1].split(";")
    champs[5] = ("0" if champs[5][0] != "0" else "1") + champs[5][1:]      # même longueur
    lignes[1] = ";".join(champs)
    open(j, "w", encoding="utf-8", newline="\n").write("\n".join(lignes))
    assert lancer_verif(env, env.H, apres_ejection=True, comparer=env.G) == 2
    assert "même empreinte" in _dernier(env, "verification_")


def test_prouvee_avec_reserves(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    exc = os.path.join(env.tmp, "exc.txt")
    rel = next(r["Source"] for r in lignes_copier(cs) if r["Source"].endswith("rapport.docx"))
    open(exc, "w", encoding="utf-8").write(rel + "\n")
    lancer_copie(env, cs, env.G, exceptions=exc)
    lancer_copie(env, cs, env.H, exceptions=exc)
    assert lancer_verif(env, env.G, apres_ejection=True) == 0       # exceptions relues du marqueur
    assert lancer_verif(env, env.H, apres_ejection=True, comparer=env.G) == 0
    assert "PROUVÉE AVEC RÉSERVES" in _dernier(env, "verification_")
    assert copie.lire_marqueur(env.H)["derniere_comparaison"]["statut"] == "PROUVÉE AVEC RÉSERVES"


def test_clone_de_destination_refuse_partout(env):
    photo_arbre(env.src)
    cs = faire_plan(env)
    lancer_copie(env, cs, env.G)
    clone = os.path.join(env.tmp, "H", "clone")
    shutil.copytree(env.G, clone)
    with pytest.raises(copie.Refus, match="AUTRE disque"):
        lancer_copie(env, cs, clone)
    with pytest.raises(copie.Refus, match="autre disque"):
        lancer_verif(env, clone)


def test_date_bornee_en_silence_pas_de_boucle(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    vrai = os.utime
    borne = time.mktime((1980, 1, 1, 0, 0, 0, 0, 0, -1))

    def borne_utime(p, *a, **k):
        if os.fsdecode(p).endswith(copie.TEMPORAIRE):
            return vrai(p, (borne, borne))
        return vrai(p, *a, **k)
    monkeypatch.setattr(os, "utime", borne_utime)
    assert lancer_copie(env, cs, env.G) == 2
    monkeypatch.setattr(os, "utime", vrai)
    assert lancer_verif(env, env.G, apres_ejection=True) == 0
    assert os.listdir(os.path.join(env.G, copie.DOSSIER_ETAT, copie.REJETS)) == []
    texte = _dernier(env, "copie_")
    assert "(la vraie date reste dans le plan) : 0" not in texte
    assert "## Copiés sans leur date d'origine" in texte


def test_date_changee_apres_copie_n_ecarte_pas(env):
    photo_arbre(env.src)
    cs = faire_plan(env)
    lancer_copie(env, cs, env.G)
    c = os.path.join(env.G, *lignes_copier(cs)[0]["Cible"].split("\\"))
    os.utime(c, (AN_2019 + 1000, AN_2019 + 1000))
    assert lancer_verif(env, env.G, apres_ejection=True) == 0
    assert os.listdir(os.path.join(env.G, copie.DOSSIER_ETAT, copie.REJETS)) == []
    assert "date d'origine non conservée : 1" in _dernier(env, "verification_")


def test_copie_illisible_a_la_verification_ne_bloque_pas(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    lancer_copie(env, cs, env.G)
    _bloquer_lecture(monkeypatch, os.path.join("Sauvegarde rangée", ""))
    vrai = open

    def un_seul(chemin, mode="r", *a, **k):
        c = os.fsdecode(chemin)
        if "b" in mode and "r" in mode and c.endswith("rapport.docx") and "Sauvegarde rangée" in c:
            raise PermissionError(13, "bloqué (simulé)")
        return vrai(chemin, mode, *a, **k)
    monkeypatch.setattr(copie, "open", un_seul, raising=False)
    assert lancer_verif(env, env.G, apres_ejection=True) == 2
    assert len(os.listdir(os.path.join(env.G, copie.DOSSIER_ETAT, copie.REJETS))) == 1
    monkeypatch.setattr(copie, "open", vrai, raising=False)
    assert lancer_copie(env, cs, env.G) == 2
    assert lancer_verif(env, env.G, apres_ejection=True) == 0


def test_illisible_au_controle_bloque_sauf_exception(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    vrai_stat = os.stat

    def stat_bloque(p, *a, **k):
        if os.fsdecode(p).endswith("vide.txt"):
            raise PermissionError(13, "refusé (simulé)")
        return vrai_stat(p, *a, **k)
    monkeypatch.setattr(os, "stat", stat_bloque)
    assert copie.controler(cs, env.src, None, env.out, afficher=lambda *a: None) == 2
    with pytest.raises(copie.Refus, match="illisibles"):
        lancer_copie(env, cs, env.G)
    exc = os.path.join(env.tmp, "exc.txt")
    rel = next(r["Source"] for r in lignes_copier(cs) if r["Source"].endswith("vide.txt"))
    open(exc, "w", encoding="utf-8").write(rel + "\n")
    assert copie.controler(cs, env.src, None, env.out, exceptions=exc, afficher=lambda *a: None) == 0
    assert lancer_copie(env, cs, env.G, exceptions=exc) == 2
    monkeypatch.setattr(os, "stat", vrai_stat)
    assert lancer_verif(env, env.G, apres_ejection=True) == 0


def test_compteur_d_erreurs_remis_a_zero_par_les_deja_copies(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    lancer_copie(env, cs, env.G)                    # tout est copié
    j = os.path.join(env.G, copie.DOSSIER_ETAT, copie.JOURNAL)
    info = copie.lire_plan(cs)
    # on « oublie » 9 fichiers du lot (un sur deux), qui deviennent illisibles
    lot = [r for r in lignes_copier(cs) if f"{os.sep}lot{os.sep}" in r["Source"]][::2][:9]
    ns = []
    for e in copie.iterer_copier(cs):
        if any(e.rel == r["Source"] for r in lot):
            ns.append(e.n)
            os.remove(os.path.join(env.G, *e.parts))
    with open(j, "a", encoding="utf-8") as f:
        for n in ns:
            f.write(f"ecarte;{n};;;;;test\n")
    assert info.n_lignes
    _bloquer_lecture(monkeypatch, os.sep + "lot" + os.sep)
    monkeypatch.setattr(copie, "ERREURS_SOURCE_MAX", 3)
    lancer_copie(env, cs, env.G)
    assert "erreurs de lecture d'affilée" not in _dernier(env, "copie_")


def test_interruption_avant_puis_pendant_le_marqueur(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    vrai = copie.ecrire_marqueur
    monkeypatch.setattr(copie, "ecrire_marqueur", lambda *a, **k: (_ for _ in ()).throw(KeyboardInterrupt))
    with pytest.raises(KeyboardInterrupt):
        lancer_copie(env, cs, env.G)
    monkeypatch.setattr(copie, "ecrire_marqueur", vrai)
    vrai_copie = shutil.copyfileobj
    monkeypatch.setattr(shutil, "copyfileobj", lambda *a, **k: (_ for _ in ()).throw(KeyboardInterrupt))
    with pytest.raises(KeyboardInterrupt):
        lancer_copie(env, cs, env.G)
    monkeypatch.setattr(shutil, "copyfileobj", vrai_copie)
    assert lancer_copie(env, cs, env.G) == 2
    assert lancer_verif(env, env.G, apres_ejection=True) == 0


def test_nom_qui_repond_sans_etre_exact_collision_sans_deplacement(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    retablir = _couper_apres(monkeypatch, 2)
    lancer_copie(env, cs, env.G)
    retablir()
    derniere = lignes_copier(cs)[-1]
    intrus = os.path.join(env.G, *derniere["Cible"].split("\\"))
    fichier(intrus, b"autre ligne")
    vrai = copie.Noms.contient
    monkeypatch.setattr(copie.Noms, "contient",
                        lambda self, d, n: False if n == os.path.basename(intrus) else vrai(self, d, n))
    assert lancer_copie(env, cs, env.G) == 2
    assert open(intrus, "rb").read() == b"autre ligne"
    assert os.listdir(os.path.join(env.G, copie.DOSSIER_ETAT, copie.REJETS)) == []
    assert "collision" in _dernier(env, "copie_")


def test_journal_qui_lache_rapport_ecrit_quand_meme(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    vrai = copie.Journal.ecrire
    compteur = {"n": 0}

    def lache(self, *a, **k):
        compteur["n"] += 1
        if compteur["n"] == 4:
            raise OSError(21, "périphérique pas prêt (simulé)")
        return vrai(self, *a, **k)
    monkeypatch.setattr(copie.Journal, "ecrire", lache)
    monkeypatch.setattr(copie.Journal, "fermer",
                        lambda self: (_ for _ in ()).throw(OSError(21, "pas prêt")))
    assert lancer_copie(env, cs, env.G) == 2
    assert "ARRÊTÉE — destination" in _dernier(env, "copie_")


def test_verification_interrompue_ne_laisse_pas_complet(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    lancer_copie(env, cs, env.G)
    assert lancer_verif(env, env.G, apres_ejection=True) == 0
    monkeypatch.setattr(copie, "_parcourir_fichiers",
                        lambda *a: (_ for _ in ()).throw(KeyboardInterrupt))
    assert lancer_verif(env, env.G, apres_ejection=True) == 130
    assert copie.lire_marqueur(env.G)["derniere_verification"]["statut"] == "INTERROMPUE"


def test_exception_sensible_a_la_casse(env):
    if os.name == "nt":
        pytest.skip("deux noms ne différant que par la casse : impossible sous Windows")
    photo_arbre(env.src)
    fichier(os.path.join(env.src, "Sauvegardes", "Casse", "Note.txt"), b"1")
    fichier(os.path.join(env.src, "Sauvegardes", "Casse", "note.txt"), b"2")
    cs = faire_plan(env)
    exc = os.path.join(env.tmp, "exc.txt")
    open(exc, "w", encoding="utf-8").write(os.path.join("Sauvegardes", "Casse", "Note.txt") + "\n")
    lancer_copie(env, cs, env.G, exceptions=exc)
    assert "Exceptions acceptées (non copiées, ménage interdit) : 1" in _dernier(env, "copie_")


def test_entete_de_journal_coupe(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    restaurer = _couper_apres(monkeypatch, 1)
    lancer_copie(env, cs, env.G)
    restaurer()
    j = os.path.join(env.G, copie.DOSSIER_ETAT, copie.JOURNAL)
    open(j, "wb").write(copie.ENTETE_JOURNAL.encode()[:20])
    assert lancer_copie(env, cs, env.G) == 2
    assert lancer_verif(env, env.G, apres_ejection=True) == 0


def test_assistant_saisie_coupee(monkeypatch):
    def fin(q):
        raise EOFError
    assert copie.main([], entree=fin) == 1


def test_verification_morte_en_route_laisse_en_cours(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    lancer_copie(env, cs, env.G)
    assert lancer_verif(env, env.G, apres_ejection=True) == 0
    monkeypatch.setattr(copie, "_verifier_sous_verrou",
                        lambda *a: (_ for _ in ()).throw(RuntimeError("arrêt brutal simulé")))
    with pytest.raises(RuntimeError):
        lancer_verif(env, env.G, apres_ejection=True)
    assert copie.lire_marqueur(env.G)["derniere_verification"]["statut"] == "EN COURS"


# ================================================================ 2ᵉ tour : un test par protection

def _deux_copies_verifiees(env, cs):
    lancer_copie(env, cs, env.G)
    lancer_copie(env, cs, env.H)
    assert lancer_verif(env, env.G, apres_ejection=True) == 0


def _modifier_marqueur(dest, **valeurs):
    m = copie.lire_marqueur(dest)
    for k, v in valeurs.items():
        cle, _, sous = k.partition("__")
        if sous:
            m[cle] = {**m[cle], sous: v}
        else:
            m[cle] = v
    copie.ecrire_marqueur(dest, m)


@pytest.mark.parametrize("cas,motif", [
    ("autre_plan", "autre plan"),
    ("meme_disque", "même disque"),
    ("autre_source", "même disque source"),
    ("journal_change", "modifiée depuis sa vérification"),
    ("taille", "disparu ou changé"),
    ("date", "disparu ou changé"),
    ("un_seul_cote", "que d'un côté"),
    ("locale_non_ejectee", "pas vérifiée COMPLÈTE"),
    ("verrou", "déjà"),
    ("marqueur_illisible", "illisible"),
])
def test_comparaison_chaque_garde(env, cas, motif):
    photo_arbre(env.src)
    cs = faire_plan(env)
    _deux_copies_verifiees(env, cs)
    lc = lignes_copier(cs)
    cible_g = os.path.join(env.G, *lc[3]["Cible"].split("\\"))
    jg = os.path.join(env.G, copie.DOSSIER_ETAT, copie.JOURNAL)
    verrou = None
    ejection = True
    if cas == "autre_plan":
        _modifier_marqueur(env.G, plan_sha256="0" * 64)
    elif cas == "meme_disque":
        _modifier_marqueur(env.G, destination__serie=copie.lire_marqueur(env.H)["destination"]["serie"])
    elif cas == "autre_source":
        _modifier_marqueur(env.G, source__serie="ZZZZ0000")
    elif cas == "journal_change":
        with open(jg, "a", encoding="utf-8") as f:
            f.write("echec;1;;;;;test\n")
    elif cas == "taille":
        with open(cible_g, "ab") as f:
            f.write(b"+")
    elif cas == "date":
        os.utime(cible_g, (AN_2019 + 99, AN_2019 + 99))
    elif cas == "un_seul_cote":
        info = copie.lire_plan(cs)
        n = next(copie.iterer_copier(cs)).n
        with open(jg, "a", encoding="utf-8") as f:
            f.write(f"echec;{n};;;;;test\n")
        lancer_verif(env, env.G, apres_ejection=True)      # G : INCOMPLÈTE → refus attendu côté G
        assert info.n_lignes
        motif = "COMPLÈTE"
    elif cas == "locale_non_ejectee":
        ejection = False
    elif cas == "verrou":
        verrou = copie.Verrou(os.path.join(env.G, copie.DOSSIER_ETAT, copie.VERROU))
    elif cas == "marqueur_illisible":
        open(os.path.join(env.G, copie.DOSSIER_ETAT, copie.MARQUEUR), "w").write("{pas du json")
    try:
        code = lancer_verif(env, env.H, apres_ejection=ejection, comparer=env.G)
    finally:
        if verrou:
            verrou.liberer()
    assert code == 2
    texte = _dernier(env, "verification_")
    assert "NON PROUVÉE" in texte and motif in texte, texte[-800:]
    # la vérification de H, elle, est acquise et enregistrée
    assert copie.lire_marqueur(env.H)["derniere_verification"]["statut"] != "EN COURS"


def test_comparaison_un_seul_cote_journal_concordant_mais_absent(env):
    """Copié d'un côté seulement, les deux vérifiés : discordance."""
    photo_arbre(env.src)
    cs = faire_plan(env)
    exc = os.path.join(env.tmp, "exc.txt")
    rel = next(r["Source"] for r in lignes_copier(cs) if r["Source"].endswith("rapport.docx"))
    open(exc, "w", encoding="utf-8").write(rel + "\n")
    lancer_copie(env, cs, env.G, exceptions=exc)
    lancer_copie(env, cs, env.H)
    assert lancer_verif(env, env.G, apres_ejection=True) == 0
    assert lancer_verif(env, env.H, apres_ejection=True, comparer=env.G) == 2
    assert "que d'un côté" in _dernier(env, "verification_")


def test_prouvee_effacee_par_une_nouvelle_verification(env):
    photo_arbre(env.src)
    cs = faire_plan(env)
    _deux_copies_verifiees(env, cs)
    assert lancer_verif(env, env.H, apres_ejection=True, comparer=env.G) == 0
    assert copie.lire_marqueur(env.H)["derniere_comparaison"]["statut"] == "PROUVÉE"
    lancer_verif(env, env.H, apres_ejection=True)
    assert copie.lire_marqueur(env.H)["derniere_comparaison"] is None
    assert lancer_verif(env, env.H, apres_ejection=True, comparer=env.G) == 0
    lancer_copie(env, cs, env.H)
    assert copie.lire_marqueur(env.H)["derniere_comparaison"] is None


def test_comparaison_interrompue_garde_la_verification(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    _deux_copies_verifiees(env, cs)
    monkeypatch.setattr(copie, "_comparer", lambda *a, **k: (_ for _ in ()).throw(KeyboardInterrupt))
    assert lancer_verif(env, env.H, apres_ejection=True, comparer=env.G) == 130
    assert copie.lire_marqueur(env.H)["derniere_verification"]["statut"] == "COMPLET"


def test_destination_debranchee_pendant_la_copie_rapport_ecrit(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    vrai = copie.renommer_sans_ecraser
    compteur = {"n": 0}

    def debranche(t, f):
        compteur["n"] += 1
        if compteur["n"] == 5 and copie.PLAN_COPIE not in f:
            shutil.rmtree(env.G)
            raise OSError(19, "périphérique débranché (simulé)")
        return vrai(t, f)
    monkeypatch.setattr(copie, "renommer_sans_ecraser", debranche)
    assert lancer_copie(env, cs, env.G) == 2
    assert "ARRÊTÉE — destination" in _dernier(env, "copie_")


def test_etat_etranger_dans_trisauvegardes_refuse(env):
    photo_arbre(env.src)
    cs = faire_plan(env)
    fichier(os.path.join(env.G, copie.DOSSIER_ETAT, "autre_chose.txt"))
    with pytest.raises(copie.Refus, match="pas vide"):
        lancer_copie(env, cs, env.G)
    os.remove(os.path.join(env.G, copie.DOSSIER_ETAT, "autre_chose.txt"))
    fichier(os.path.join(env.G, copie.DOSSIER_ETAT, copie.REJETS, "x"))
    with pytest.raises(copie.Refus, match="pas vide"):
        lancer_copie(env, cs, env.G)


def test_exceptions_du_marqueur_resservent_en_reprise_et_fichier_vide_les_retire(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    exc = os.path.join(env.tmp, "exc.txt")
    rel = next(r["Source"] for r in lignes_copier(cs) if r["Source"].endswith("rapport.docx"))
    open(exc, "w", encoding="utf-8").write(rel + "\n")
    retablir = _couper_apres(monkeypatch, 3)
    lancer_copie(env, cs, env.G, exceptions=exc)
    retablir()
    assert lancer_copie(env, cs, env.G) == 2                  # sans --exceptions
    texte = _dernier(env, "copie_")
    assert "COPIE TERMINÉE" in texte and "ménage interdit) : 1" in texte
    vide = os.path.join(env.tmp, "vide.txt")
    open(vide, "w").close()
    lancer_copie(env, cs, env.G, exceptions=vide)
    assert copie.lire_marqueur(env.G)["exceptions"] == []
    assert lancer_verif(env, env.G, apres_ejection=True) == 0


def test_reprise_depuis_un_autre_disque_source_refusee(env):
    photo_arbre(env.src)
    cs = faire_plan(env)
    retour = lancer_copie(env, cs, env.G)
    assert retour == 2
    _modifier_marqueur(env.G, source__serie="ZZZZ0000")
    with pytest.raises(copie.Refus, match="autre disque source"):
        lancer_copie(env, cs, env.G)


def test_copie_locale_du_plan_modifiee_refusee(env):
    photo_arbre(env.src)
    cs = faire_plan(env)
    lancer_copie(env, cs, env.G)
    with open(os.path.join(env.G, copie.DOSSIER_ETAT, copie.PLAN_COPIE), "ab") as f:
        f.write(b"\n")
    with pytest.raises(copie.Refus, match="a changé"):
        lancer_copie(env, cs, env.G)
    with pytest.raises(copie.Refus, match="manque ou a changé"):
        lancer_verif(env, env.G)


def test_copie_locale_du_plan_absente_recopiee(env):
    photo_arbre(env.src)
    cs = faire_plan(env)
    lancer_copie(env, cs, env.G)
    os.remove(os.path.join(env.G, copie.DOSSIER_ETAT, copie.PLAN_COPIE))
    with pytest.raises(copie.Refus, match="manque"):
        lancer_verif(env, env.G)
    assert lancer_copie(env, cs, env.G) == 2
    assert lancer_verif(env, env.G, apres_ejection=True) == 0


def test_verification_pas_un_fichier_et_tolerance_du_marqueur(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    lancer_copie(env, cs, env.G)
    lc = lignes_copier(cs)
    a = os.path.join(env.G, *lc[0]["Cible"].split("\\"))
    os.remove(a)
    os.makedirs(a)
    b = os.path.join(env.G, *lc[1]["Cible"].split("\\"))
    st = os.stat(b)
    os.utime(b, ns=(st.st_mtime_ns + 5_000_000, st.st_mtime_ns + 5_000_000))   # 5 ms : exFAT
    # le système détecté aujourd'hui serait sans tolérance : c'est celui du marqueur qui compte
    vraie = copie.identite_volume
    monkeypatch.setattr(copie, "identite_volume",
                        lambda c: {**vraie(c), "fs": "ext4"} if "G" in c else vraie(c))
    assert lancer_verif(env, env.G, apres_ejection=True) == 2
    texte = _dernier(env, "verification_")
    assert "pas un fichier" in texte
    assert "relevées cette fois" in texte and "non conservée : 0" in texte


def test_dates_non_conservees_comptees_d_une_verification_a_l_autre(env):
    photo_arbre(env.src)
    cs = faire_plan(env)
    lancer_copie(env, cs, env.G)
    c = os.path.join(env.G, *lignes_copier(cs)[0]["Cible"].split("\\"))
    os.utime(c, (AN_2019 + 1000, AN_2019 + 1000))
    lancer_verif(env, env.G, apres_ejection=True)
    assert lancer_verif(env, env.G, apres_ejection=True) == 0
    assert "date d'origine non conservée : 1 (dont 0" in _dernier(env, "verification_")


def test_rejets_vide_a_la_main_puis_verification(env):
    photo_arbre(env.src)
    cs = faire_plan(env)
    lancer_copie(env, cs, env.G)
    shutil.rmtree(os.path.join(env.G, copie.DOSSIER_ETAT, copie.REJETS))
    c = os.path.join(env.G, *lignes_copier(cs)[0]["Cible"].split("\\"))
    with open(c, "r+b") as f:
        f.write(b"!")
    assert lancer_verif(env, env.G, apres_ejection=True) == 2
    assert "ARRÊTÉE" not in _dernier(env, "verification_")


def test_destination_disparue_pendant_la_verification(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    lancer_copie(env, cs, env.G)
    vrai = copie.Noms.contient
    compteur = {"n": 0}

    def disparait(self, d, n):
        compteur["n"] += 1
        if compteur["n"] == 3:
            shutil.rmtree(os.path.join(env.G, "Documents"), ignore_errors=True)
            for x in os.listdir(env.G):
                if x != copie.DOSSIER_ETAT:
                    shutil.rmtree(os.path.join(env.G, x), ignore_errors=True)
            monkeypatch.setattr(os.path, "isdir", lambda p: False if p == env.G else True)
        return vrai(self, d, n)
    monkeypatch.setattr(copie.Noms, "contient", disparait)
    assert lancer_verif(env, env.G, apres_ejection=True) == 2
    assert "ARRÊTÉE" in _dernier(env, "verification_")


def test_dossier_illisible_a_la_verification_incomplete_sans_arret(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    lancer_copie(env, cs, env.G)
    vrai = os.scandir

    def refuse(p):
        if os.fsdecode(p).endswith("lot"):
            raise PermissionError(13, "refusé (simulé)")
        return vrai(p)
    monkeypatch.setattr(os, "scandir", refuse)
    assert lancer_verif(env, env.G, apres_ejection=True) == 2
    texte = _dernier(env, "verification_")
    assert "INCOMPLÈTE" in texte and "ARRÊTÉE" not in texte
    monkeypatch.setattr(os, "scandir", vrai)
    assert os.listdir(os.path.join(env.G, copie.DOSSIER_ETAT, copie.REJETS)) == []


def test_journal_illisible_a_la_verification_rapport_ecrit(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    lancer_copie(env, cs, env.G)
    c = os.path.join(env.G, *lignes_copier(cs)[0]["Cible"].split("\\"))
    with open(c, "r+b") as f:
        f.write(b"!")
    monkeypatch.setattr(copie.Journal, "ecrire",
                        lambda self, *a, **k: (_ for _ in ()).throw(OSError(28, "plein (simulé)")))
    assert lancer_verif(env, env.G, apres_ejection=True) == 2
    assert "ARRÊTÉE" in _dernier(env, "verification_")
    assert copie.lire_marqueur(env.G)["derniere_verification"]["statut"] == "ARRÊTÉE"


def test_exception_dont_la_copie_est_presente_mise_a_l_ecart(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    retablir = _couper_apres(monkeypatch, 2)
    lancer_copie(env, cs, env.G)
    retablir()
    derniere = lignes_copier(cs)[-1]
    present = os.path.join(env.G, *derniere["Cible"].split("\\"))
    fichier(present, b"non prouve")
    exc = os.path.join(env.tmp, "exc.txt")
    open(exc, "w", encoding="utf-8").write(derniere["Source"] + "\n")
    assert lancer_copie(env, cs, env.G, exceptions=exc) == 2
    assert not os.path.exists(present)
    rejets = os.path.join(env.G, copie.DOSSIER_ETAT, copie.REJETS)
    assert [open(os.path.join(rejets, f), "rb").read() for f in os.listdir(rejets)] == [b"non prouve"]


def test_reprise_sans_rien_a_copier_disque_presque_plein(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    lancer_copie(env, cs, env.G)
    monkeypatch.setattr(copie, "disk_usage", lambda p: shutil._ntuple_diskusage(10**12, 10**12 - 10, 10))
    assert lancer_copie(env, cs, env.G) == 2
    assert "COPIE TERMINÉE" in _dernier(env, "copie_")


def test_place_qui_manque_en_route(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    vrai = copie.disk_usage
    compteur = {"n": 0}

    def fond(p):
        compteur["n"] += 1
        return vrai(p) if compteur["n"] <= 3 else shutil._ntuple_diskusage(10**12, 10**12, 10)
    monkeypatch.setattr(copie, "disk_usage", fond)
    monkeypatch.setattr(copie, "PLACE_MIN", 100)
    assert lancer_copie(env, cs, env.G) == 2
    assert "moins de 1 Go" in _dernier(env, "copie_")


def test_joindre_sans_doublon(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    j = os.path.join(env.tmp, "dossiers.csv")
    open(j, "w").write("x")
    retablir = _couper_apres(monkeypatch, 3)
    lancer_copie(env, cs, env.G, joindre=[j])
    retablir()
    lancer_copie(env, cs, env.G, joindre=[j])
    assert os.listdir(os.path.join(env.G, copie.DOSSIER_ETAT, copie.PIECES)) == ["dossiers.csv"]
    with pytest.raises(copie.Refus, match="joindre introuvable"):
        lancer_copie(env, cs, env.G, joindre=[os.path.join(env.tmp, "absent.csv")])


def test_marqueur_coupe_repli_sur_le_temporaire(env):
    photo_arbre(env.src)
    cs = faire_plan(env)
    lancer_copie(env, cs, env.G)
    m = os.path.join(env.G, copie.DOSSIER_ETAT, copie.MARQUEUR)
    shutil.copyfile(m, m + ".tmp")
    open(m, "w").write('{"coup')
    assert copie.lire_marqueur(env.G)["plan_sha256"]
    assert lancer_verif(env, env.G, apres_ejection=True) == 0


def test_source_changee_entre_controle_et_copie(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    vrai = copie.controler_sources
    cible = os.path.join(env.src, "Sauvegardes", "PC", "Documents", "rapport.docx")

    def puis_modifie(*a, **k):
        r = vrai(*a, **k)
        os.utime(cible, (AN_2019, AN_2019))
        return r
    monkeypatch.setattr(copie, "controler_sources", puis_modifie)
    assert lancer_copie(env, cs, env.G) == 2
    texte = _dernier(env, "copie_")
    assert "source changée depuis le plan" in texte and "rapport.docx" in texte


def test_source_modifiee_pendant_la_lecture(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    vrai = copie.open if hasattr(copie, "open") else open
    cible = "rapport.docx"

    class Lecteur:
        def __init__(self, f, chemin):
            self.f, self.chemin = f, chemin

        def read(self, n=-1):
            b = self.f.read(n)
            if b:
                os.utime(self.chemin, (AN_2019, AN_2019))
            return b

        def __enter__(self):
            return self

        def __exit__(self, *a):
            self.f.close()

    def ouvre(chemin, mode="r", *a, **k):
        f = vrai(chemin, mode, *a, **k)
        if mode == "rb" and os.fsdecode(chemin).endswith(cible) and env.src in os.fsdecode(chemin):
            return Lecteur(f, chemin)
        return f
    monkeypatch.setattr(copie, "open", ouvre, raising=False)
    assert lancer_copie(env, cs, env.G) == 2
    assert "source modifiée pendant la copie" in _dernier(env, "copie_")
    assert os.listdir(os.path.join(env.G, copie.DOSSIER_ETAT, copie.EN_COURS)) == []


def test_erreur_de_lecture_en_cours_de_fichier(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    vrai = open

    class Casse:
        def __init__(self, f):
            self.f = f

        def read(self, n=-1):
            raise OSError(5, "erreur d'entrée/sortie (simulé)")

        def __enter__(self):
            return self

        def __exit__(self, *a):
            self.f.close()

    def ouvre(chemin, mode="r", *a, **k):
        f = vrai(chemin, mode, *a, **k)
        if mode == "rb" and os.fsdecode(chemin).endswith("IMG_0001.jpg") and env.src in os.fsdecode(chemin):
            return Casse(f)
        return f
    monkeypatch.setattr(copie, "open", ouvre, raising=False)
    assert lancer_copie(env, cs, env.G) == 2
    texte = _dernier(env, "copie_")
    assert "IMG_0001.jpg" in texte and "INCOMPLÈTE" in texte
    assert os.listdir(os.path.join(env.G, copie.DOSSIER_ETAT, copie.EN_COURS)) == []


def test_disque_source_qui_disparait_arrete(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    _bloquer_lecture(monkeypatch, "rapport.docx")
    vraie = copie.identite_volume
    etat = {"apres": False}
    vrai_erreur = copie.Copieur._erreur_source

    def erreur(self, e, ex):
        etat["apres"] = True
        return vrai_erreur(self, e, ex)
    monkeypatch.setattr(copie.Copieur, "_erreur_source", erreur)
    monkeypatch.setattr(copie, "identite_volume",
                        lambda c: {**vraie(c), "serie": "0000"} if etat["apres"] and "src" in c else vraie(c))
    assert lancer_copie(env, cs, env.G) == 2
    assert "ne répond plus" in _dernier(env, "copie_")


@pytest.mark.parametrize("cas,motif", [
    ("sep", "autre système"),
    ("fs_source", "pas le disque du plan"),
])
def test_identite_source_refusee(env, monkeypatch, cas, motif):
    photo_arbre(env.src)
    cs = faire_plan(env)
    vraie = copie.identite_volume
    if cas == "sep":
        reecrire_plan(cs, lambda rows: rows[:-1] + [rows[-1][:5] + [rows[-1][5].replace(
            json.dumps(os.sep)[1:-1] if os.sep != "\\" else "\\\\", "#")] + rows[-1][6:]])
    else:
        monkeypatch.setattr(copie, "identite_volume",
                            lambda c: {**vraie(c), "fs": "FAT32"} if "src" in c else vraie(c))
    with pytest.raises(copie.Refus, match=motif):
        lancer_copie(env, cs, env.G)


@pytest.mark.parametrize("cas,motif", [
    ("hex_encodable", "encodable"),
    ("absolue", "absolue"),
    ("fichiers", "1 fichier"),
    ("cible_hors_copier", "cible remplie"),
])
def test_plan_refuse_bis(env, cas, motif):
    photo_arbre(env.src)
    cs = faire_plan(env)

    def t(rows):
        i = premiere_copier(rows)
        k = next(j for j, r in enumerate(rows) if len(r) > 6 and r[6] not in ("copier", "Décision")
                 and r[0] != plan.LIGNE_FIN) if cas == "cible_hors_copier" else None
        if cas == "hex_encodable":
            rows[i][1] = rows[i][0].encode().hex()
        elif cas == "absolue":
            rows[i][0] = os.sep + rows[i][0]
        elif cas == "fichiers":
            rows[i][9] = "2"
            rows[-1][9] = str(int(rows[-1][9]) + 1)
        elif cas == "cible_hors_copier":
            rows[k][8] = "Perso\\x.txt"
        return rows
    fichier(os.path.join(env.src, "node_modules", "a", "index.js"))   # une ligne « régénérable »
    cs = faire_plan(env)
    reecrire_plan(cs, t)
    with pytest.raises(copie.Refus, match=motif):
        copie.lire_plan(cs)


def test_rapports_sur_la_source_et_destination_fichier_refuses(env):
    photo_arbre(env.src)
    cs = faire_plan(env)
    with pytest.raises(copie.Refus, match="rapports est sur le disque source"):
        copie.copier(cs, env.src, env.G, os.path.join(env.src, "r"), confirmer=False, afficher=lambda *a: None)
    with pytest.raises(copie.Refus, match="rapports est sur le disque source"):
        copie.controler(cs, env.src, None, os.path.join(env.src, "r"), afficher=lambda *a: None)
    fichier(env.G, b"je suis un fichier")
    with pytest.raises(copie.Refus, match="pas un dossier"):
        lancer_copie(env, cs, env.G)


# ================================================================ mutations survivantes : tests ciblés

@pytest.mark.parametrize("cas,motif", [
    ("negatif", "négatif"),
    ("pointpoint_source", "composant vide"),
    ("sans_cible", "sans cible"),
    ("trop_longue", "trop longue"),
])
def test_plan_refuse_ter(env, cas, motif):
    photo_arbre(env.src)
    cs = faire_plan(env)

    def t(rows):
        i = premiere_copier(rows)
        if cas == "negatif":
            rows[i][2] = "-1"
        elif cas == "pointpoint_source":
            rows[i][0] = os.path.join("Sauvegardes", "..", "x.txt")
        elif cas == "sans_cible":
            rows[i][8] = ""
        elif cas == "trop_longue":
            rows[i][8] = "\\".join(["d" * 250] * 130)
        return rows
    reecrire_plan(cs, t)
    with pytest.raises(copie.Refus, match=motif):
        copie.lire_plan(cs)


def test_hex_incoherent_avec_la_source(env):
    if os.name == "nt" or sys.platform == "darwin":
        pytest.skip("noms en octets invalides : Linux seulement")
    photo_arbre(env.src)
    d = os.path.join(env.src, "Sauvegardes", "Vieux").encode()
    os.makedirs(d)
    open(d + b"/caf\xe9.txt", "wb").write(b"1")
    cs = faire_plan(env)

    def t(rows):
        i = next(k for k, r in enumerate(rows) if k > 0 and len(r) > 6 and r[1] and r[0] != plan.LIGNE_FIN)
        autre = rows[i][0].replace("caf", "cof").encode("utf-8", "surrogateescape")
        rows[i][1] = os.path.join("Sauvegardes", "Vieux", "cof\udce9.txt").encode(
            "utf-8", "surrogatepass").hex()
        assert autre
        return rows
    reecrire_plan(cs, t)
    with pytest.raises(copie.Refus, match="incohérente"):
        copie.lire_plan(cs)


def test_journal_d_un_autre_plan_ou_sans_entete_refuse(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    retablir = _couper_apres(monkeypatch, 3)
    lancer_copie(env, cs, env.G)
    retablir()
    j = os.path.join(env.G, copie.DOSSIER_ETAT, copie.JOURNAL)
    contenu = open(j, encoding="utf-8").read()
    open(j, "w", encoding="utf-8").write(contenu.replace(copie.ENTETE_JOURNAL, copie.ENTETE_JOURNAL + "f", 1))
    with pytest.raises(copie.Refus, match="autre plan"):
        lancer_copie(env, cs, env.G)
    open(j, "wb").write(b"n'importe quoi")
    with pytest.raises(copie.Refus, match="sans en-tête"):
        lancer_copie(env, cs, env.G)


def test_marqueur_invalide_et_dossier_sans_marqueur(env):
    photo_arbre(env.src)
    cs = faire_plan(env)
    lancer_copie(env, cs, env.G)
    m = os.path.join(env.G, copie.DOSSIER_ETAT, copie.MARQUEUR)
    open(m, "w").write("[1, 2]")
    with pytest.raises(copie.Refus, match="invalide"):
        lancer_verif(env, env.G)
    with pytest.raises(copie.Refus, match="pas une destination"):
        lancer_verif(env, os.path.join(env.tmp, "H"))


def test_source_absente_ou_non_identifiee(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    with pytest.raises(copie.Refus, match="introuvable"):
        copie.copier(cs, os.path.join(env.tmp, "absent"), env.G, env.out, confirmer=False,
                     afficher=lambda *a: None)
    monkeypatch.setattr(copie, "identite_volume", lambda c: {"erreur": "test", "sep": os.sep, "racine": c})
    with pytest.raises(copie.Refus, match="non identifié"):
        lancer_copie(env, cs, env.G)


def test_destination_parent_absent_ou_non_identifiee(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    with pytest.raises(copie.Refus, match="parent"):
        lancer_copie(env, cs, os.path.join(env.tmp, "G", "absent", "dest"))
    vraie = copie.identite_volume
    monkeypatch.setattr(copie, "identite_volume",
                        lambda c: {"erreur": "test", "sep": os.sep, "racine": c} if "G" in c else vraie(c))
    with pytest.raises(copie.Refus, match="destination non identifié"):
        lancer_copie(env, cs, env.G)


def test_source_remplacee_par_un_lien(env):
    if os.name == "nt":
        pytest.skip("liens symboliques : droits particuliers sous Windows")
    photo_arbre(env.src)
    cs = faire_plan(env)
    p = os.path.join(env.src, "Sauvegardes", "PC", "Documents", "rapport.docx")
    os.rename(p, p + ".bak")
    os.symlink(p + ".bak", p)
    with pytest.raises(copie.Refus, match="changés ou illisibles"):
        lancer_copie(env, cs, env.G)


def test_temporaire_tenu_par_l_antivirus(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    vrai = os.remove
    monkeypatch.setattr(copie, "dormir", lambda s: None)

    def tenu(p, *a, **k):
        if os.fsdecode(p).endswith(copie.TEMPORAIRE):
            raise PermissionError(32, "utilisé par un autre processus (simulé)")
        return vrai(p, *a, **k)
    monkeypatch.setattr(os, "remove", tenu)
    assert lancer_copie(env, cs, env.G) == 2
    monkeypatch.setattr(os, "remove", vrai)
    texte = _dernier(env, "copie_")
    assert "ARRÊTÉE — destination" in texte and "temporaire" in texte


def test_reprise_deja_copie_nom_non_exact_et_dossier(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    lancer_copie(env, cs, env.G)
    lc = lignes_copier(cs)
    a = os.path.join(env.G, *lc[0]["Cible"].split("\\"))
    b = os.path.join(env.G, *lc[1]["Cible"].split("\\"))
    os.remove(b)
    os.makedirs(b)
    vrai = copie.Noms.contient
    monkeypatch.setattr(copie.Noms, "contient",
                        lambda self, d, n: False if n == os.path.basename(a) else vrai(self, d, n))
    assert lancer_copie(env, cs, env.G) == 2
    texte = _dernier(env, "copie_")
    assert "répond à ce nom" in texte and "un dossier ou un lien" in texte
    assert os.listdir(os.path.join(env.G, copie.DOSSIER_ETAT, copie.REJETS)) == []


def test_adoption_avec_source_changee(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    vrai = copie.renommer_sans_ecraser
    compteur = {"n": 0}

    def renomme_puis_meurt(t, f):
        vrai(t, f)
        compteur["n"] += 1
        if compteur["n"] == 2:
            raise KeyboardInterrupt
    monkeypatch.setattr(copie, "renommer_sans_ecraser", renomme_puis_meurt)
    lancer_copie(env, cs, env.G)
    monkeypatch.setattr(copie, "renommer_sans_ecraser", vrai)
    info = copie.lire_plan(cs)
    j = copie.Journal(os.path.join(env.G, copie.DOSSIER_ETAT, copie.JOURNAL), info.sha256, info.n_lignes)
    j.charger()
    orphelin = [e for e in copie.iterer_copier(cs)
                if j.etat(e.n) == 0 and os.path.exists(os.path.join(env.G, *e.parts))][0]
    src = os.path.join(env.src, orphelin.rel)
    vrai_ctl = copie.controler_sources

    def puis_modifie(*a, **k):
        r = vrai_ctl(*a, **k)
        os.utime(src, (AN_2019 + 5, AN_2019 + 5))
        return r
    monkeypatch.setattr(copie, "controler_sources", puis_modifie)
    assert lancer_copie(env, cs, env.G) == 2
    assert "source changée depuis le plan" in _dernier(env, "copie_")


def test_chemin_de_destination_trop_long(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    vraie = plan.longueur16
    monkeypatch.setattr(plan, "longueur16",
                        lambda t: 10 ** 6 if t.startswith(str(env.tmp)) or t.startswith("\\\\?\\") else vraie(t))
    assert lancer_copie(env, cs, env.G) == 2
    assert "trop long" in _dernier(env, "copie_")


def test_etat_vierge_en_cours_qui_est_un_fichier(env):
    photo_arbre(env.src)
    cs = faire_plan(env)
    fichier(os.path.join(env.G, copie.DOSSIER_ETAT, copie.EN_COURS), b"x")
    with pytest.raises(copie.Refus, match="pas vide"):
        lancer_copie(env, cs, env.G)


def test_copie_du_plan_fausse_arret_avant_la_premiere_copie(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    vrai = shutil.copyfileobj

    def faux(fi, fo, *a):
        vrai(fi, fo, *a)
        fo.write(b"!")
    monkeypatch.setattr(shutil, "copyfileobj", faux)
    with pytest.raises(copie.Refus, match="Arrêt avant la première copie"):
        lancer_copie(env, cs, env.G)


def test_verification_volume_qui_ne_repond_plus(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    lancer_copie(env, cs, env.G)
    vrai = open
    vraie = copie.identite_volume
    etat = {"casse": False}

    def ouvre(chemin, mode="r", *a, **k):
        if mode == "rb" and "Sauvegarde rangée" in os.fsdecode(chemin) and copie.DOSSIER_ETAT not in os.fsdecode(chemin):
            etat["casse"] = True
            raise OSError(5, "erreur d'E/S (simulé)")
        return vrai(chemin, mode, *a, **k)
    monkeypatch.setattr(copie, "open", ouvre, raising=False)
    monkeypatch.setattr(copie, "identite_volume",
                        lambda c: {**vraie(c), "serie": "0"} if etat["casse"] and "G" in c else vraie(c))
    assert lancer_verif(env, env.G, apres_ejection=True) == 2
    assert "ARRÊTÉE" in _dernier(env, "verification_")
    assert os.listdir(os.path.join(env.G, copie.DOSSIER_ETAT, copie.REJETS)) == []


def test_comparaison_avec_un_clone_motif_exact(env):
    photo_arbre(env.src)
    cs = faire_plan(env)
    lancer_copie(env, cs, env.G)
    assert lancer_verif(env, env.G, apres_ejection=True) == 0
    autre = os.path.join(env.tmp, "H", "copie_de_G")
    shutil.copytree(env.G, autre)
    assert lancer_verif(env, env.G, apres_ejection=True, comparer=autre) == 2
    assert "copié depuis un autre disque" in _dernier(env, "verification_")


def test_controle_destination_sur_disque_absent(env):
    photo_arbre(env.src)
    cs = faire_plan(env)
    with pytest.raises(copie.Refus, match="introuvable"):
        copie.controler(cs, env.src, os.path.join(env.tmp, "Z_absent", "dest"), env.out,
                        afficher=lambda *a: None)


def test_erreur_systeme_imprevue_indique_le_lieu(env, monkeypatch, capsys):
    photo_arbre(env.src)
    cs = faire_plan(env)
    monkeypatch.setattr(copie, "taille_bloc", lambda c: (_ for _ in ()).throw(OSError(3, "introuvable")))
    assert copie.main(["controler", cs, env.src, env.G, "--sortie", env.out]) == 1
    assert "copie.py, ligne" in capsys.readouterr().err


# ================================================================ essai réel du 16/11 : exFAT et progression

def test_exfat_arrondi_a_la_seconde_paire_n_est_pas_une_perte_de_date(env, monkeypatch):
    """Mesuré sous Windows : exFAT arrondit la date à la seconde paire suivante (écart < 2 s)."""
    photo_arbre(env.src)
    cs = faire_plan(env)
    vrai = os.utime

    def arrondi(p, *a, ns=None, **k):
        if ns is not None and os.fsdecode(p).endswith(copie.TEMPORAIRE):
            s = -(-ns[1] // 1_000_000_000)
            s += s % 2
            return vrai(p, ns=(s * 10**9, s * 10**9))
        return vrai(p, *a, ns=ns, **k) if ns is not None else vrai(p, *a, **k)
    monkeypatch.setattr(os, "utime", arrondi)
    assert lancer_copie(env, cs, env.G) == 2
    assert "(la vraie date reste dans le plan) : 0" in _dernier(env, "copie_")
    monkeypatch.setattr(os, "utime", vrai)
    assert lancer_verif(env, env.G, apres_ejection=True) == 0
    assert "non conservée : 0" in _dernier(env, "verification_")


def test_progression_pendant_un_gros_fichier(env, monkeypatch):
    photo_arbre(env.src)
    fichier(os.path.join(env.src, "Sauvegardes", "PC", "Vidéos", "gros.bin"), os.urandom(3 * 1024 * 1024))
    cs = faire_plan(env)
    monkeypatch.setattr(copie, "BLOC", 1024 * 1024)
    monkeypatch.setattr(copie, "INTERVALLE_AFFICHAGE", 0)
    lignes = []
    assert lancer_copie(env, cs, env.G, afficher=lignes.append) == 2
    assert any("fichier en cours" in l for l in lignes)
    assert any("fichiers/s" in l for l in lignes)


# ================================================================ performance : opérations retirées, chrono

def test_temps_par_etape_dans_le_rapport(env):
    photo_arbre(env.src)
    cs = faire_plan(env)
    lancer_copie(env, cs, env.G)
    texte = _dernier(env, "copie_")
    assert "## Temps par étape" in texte and "| renommage |" in texte and "ms par fichier" in texte


def test_dossier_de_destination_disparu_en_route_recree(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    vrai = copie.renommer_sans_ecraser
    etat = {"fait": False}

    def supprime_le_dossier(t, f):
        if not etat["fait"] and os.sep + "lot" + os.sep in f:
            etat["fait"] = True
            shutil.rmtree(os.path.dirname(f))
        return vrai(t, f)
    monkeypatch.setattr(copie, "renommer_sans_ecraser", supprime_le_dossier)
    vrai_md = os.makedirs
    lot = []

    def compte(p, *a, **k):
        if os.path.basename(os.path.normpath(p)) == "lot":
            lot.append(p)
        return vrai_md(p, *a, **k)
    monkeypatch.setattr(copie.os, "makedirs", compte)
    assert lancer_copie(env, cs, env.G) == 2
    assert "COPIE TERMINÉE" in _dernier(env, "copie_")
    assert len(lot) == 2          # création, puis une seule recréation : remis en cache ensuite
    monkeypatch.setattr(copie.os, "makedirs", vrai_md)
    monkeypatch.setattr(copie, "renommer_sans_ecraser", vrai)
    # les copies supprimées avec le dossier sont signalées absentes, puis recopiées
    lancer_verif(env, env.G, apres_ejection=True)
    lancer_copie(env, cs, env.G)
    assert lancer_verif(env, env.G, apres_ejection=True) == 0


def test_temporaire_inattendu_supprime_puis_reessai(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    vrai = copie.Copieur._copier
    etat = {"n": 0}

    def plante_un_temporaire(self, e, s, d):
        etat["n"] += 1
        if etat["n"] == 3:
            open(self.temp, "wb").write(b"reste d'un autre passage")
        return vrai(self, e, s, d)
    monkeypatch.setattr(copie.Copieur, "_copier", plante_un_temporaire)
    assert lancer_copie(env, cs, env.G) == 2
    assert "COPIE TERMINÉE" in _dernier(env, "copie_")
    monkeypatch.setattr(copie.Copieur, "_copier", vrai)
    assert lancer_verif(env, env.G, apres_ejection=True) == 0


# ================================================================ cycle 4d : cache des dossiers, temporaire, chrono

def test_un_seul_makedirs_par_dossier_de_destination(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    vrai = os.makedirs
    appels = []

    def espion(p, *a, **k):
        sans = p[4:] if isinstance(p, str) and p.startswith("\\\\?\\") else p   # préfixe \\?\ (Windows)
        if os.path.abspath(sans).startswith(os.path.abspath(env.G)):
            appels.append(os.path.abspath(sans))
        return vrai(p, *a, **k)
    monkeypatch.setattr(copie.os, "makedirs", espion)
    assert lancer_copie(env, cs, env.G) == 2
    dossiers_cibles = [a for a in appels if copie.DOSSIER_ETAT not in a]
    assert dossiers_cibles and len(dossiers_cibles) == len(set(dossiers_cibles))
    assert any(a.endswith("lot") for a in dossiers_cibles)          # 30 fichiers, 1 seul makedirs
    monkeypatch.setattr(copie.os, "makedirs", vrai)
    assert lancer_verif(env, env.G, apres_ejection=True) == 0


def test_temporaire_supprime_une_seule_fois(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    vrai = copie.Copieur._supprimer_temp
    compte = {"n": 0}

    def espion(self):
        compte["n"] += 1
        return vrai(self)
    monkeypatch.setattr(copie.Copieur, "_supprimer_temp", espion)
    assert lancer_copie(env, cs, env.G) == 2
    assert compte["n"] == 1                       # au démarrage seulement, plus à chaque fichier
    monkeypatch.setattr(copie.Copieur, "_supprimer_temp", vrai)
    assert lancer_verif(env, env.G, apres_ejection=True) == 0


def test_temporaire_disparu_avant_le_renommage_arret(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    vrai = copie.renommer_sans_ecraser
    vu = {"cible": None}

    def efface_le_temporaire(t, f):
        if vu["cible"] is None and copie.DOSSIER_ETAT not in f:
            vu["cible"] = f
            os.remove(t)                           # antivirus qui met le temporaire en quarantaine
        return vrai(t, f)
    monkeypatch.setattr(copie, "renommer_sans_ecraser", efface_le_temporaire)
    lancer_copie(env, cs, env.G)
    assert not os.path.exists(vu["cible"])
    texte = _dernier(env, "copie_")
    assert "ARRÊTÉE — destination : renommage vers" in texte
    monkeypatch.setattr(copie, "renommer_sans_ecraser", vrai)
    assert lancer_copie(env, cs, env.G) == 2       # la reprise termine
    assert lancer_verif(env, env.G, apres_ejection=True) == 0


def test_dossier_et_temporaire_disparus_arret(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    vrai = copie.renommer_sans_ecraser
    vu = {"fait": False}

    def efface_tout(t, f):
        if not vu["fait"] and os.sep + "lot" + os.sep in f:
            vu["fait"] = os.path.dirname(f)
            os.remove(t)
            shutil.rmtree(os.path.dirname(f))
        return vrai(t, f)
    monkeypatch.setattr(copie, "renommer_sans_ecraser", efface_tout)
    lancer_copie(env, cs, env.G)
    assert vu["fait"] and "ARRÊTÉE — destination : renommage vers" in _dernier(env, "copie_")
    # temporaire disparu : on s'arrête sans recréer le dossier (pas de dossier vide pour rien)
    assert not os.path.exists(vu["fait"])
    monkeypatch.setattr(copie, "renommer_sans_ecraser", vrai)
    lancer_verif(env, env.G, apres_ejection=True)  # signale les copies perdues avec le dossier
    assert lancer_copie(env, cs, env.G) == 2
    assert lancer_verif(env, env.G, apres_ejection=True) == 0


def test_fichier_a_la_place_d_un_dossier_en_route_collision_sans_ecrasement(env, monkeypatch):
    photo_arbre(env.src)
    cs = faire_plan(env)
    vrai = copie.renommer_sans_ecraser
    vu = {"bouchon": None}

    def bouche_le_dossier(t, f):
        if vu["bouchon"] is None and os.sep + "lot" + os.sep in f:
            d = os.path.dirname(f)
            shutil.rmtree(d)
            with open(d, "wb") as g:               # un fichier prend la place du dossier
                g.write(b"bouchon")
            vu["bouchon"] = d
        return vrai(t, f)
    monkeypatch.setattr(copie, "renommer_sans_ecraser", bouche_le_dossier)
    lancer_copie(env, cs, env.G)
    with open(vu["bouchon"], "rb") as g:
        assert g.read() == b"bouchon"              # jamais écrasé
    texte = _dernier(env, "copie_")
    assert "un fichier occupe la place d'un dossier de la cible" in texte
    assert not os.path.exists(os.path.join(env.G, copie.DOSSIER_ETAT, copie.EN_COURS, copie.TEMPORAIRE))


def test_chrono_petits_et_gros_et_coherence(env, monkeypatch):
    photo_arbre(env.src)
    fichier(os.path.join(env.src, "Sauvegardes", "PC", "Vidéos", "gros.mp4"), os.urandom(copie.SEUIL_GROS + 10))
    cs = faire_plan(env)
    vu = {}
    vrai = copie._section_chrono

    def garde(copieur):
        vu["c"] = copieur
        return vrai(copieur)
    monkeypatch.setattr(copie, "_section_chrono", garde)
    debut = time.perf_counter()
    assert lancer_copie(env, cs, env.G) == 2
    duree = time.perf_counter() - debut
    c = vu["c"]
    assert c.n_gros == 1 and c.n_petits == c.b.copies - 1
    for chrono in (c.chrono_petits, c.chrono_gros):
        etapes = sum(v for k, v in chrono.items() if k not in ("lecture", "écriture"))
        assert 0 < etapes <= duree
        assert chrono["lecture"] + chrono["écriture"] <= chrono["lecture, empreinte, écriture et fermeture"] + 1e-6
    texte = _dernier(env, "copie_")
    assert "### Petits fichiers (moins de 1 Mo)" in texte and "### Gros fichiers (1 Mo et plus)" in texte


def test_pas_de_section_chrono_quand_rien_n_est_copie(env):
    photo_arbre(env.src)
    cs = faire_plan(env)
    assert lancer_copie(env, cs, env.G) == 2
    assert lancer_copie(env, cs, env.G) == 2       # tout est déjà copié
    assert "## Temps par étape" not in _dernier(env, "copie_")


def test_disque_debranche_detecte_malgre_le_cache(env, monkeypatch):
    """Avant le cache, le makedirs de chaque fichier révélait un disque débranché ; c'est
    maintenant la création du temporaire, qui a lieu pour chaque fichier."""
    photo_arbre(env.src)
    cs = faire_plan(env)
    vrai = open
    compte = {"n": 0}

    def debranche(p, mode="r", *a, **k):
        if isinstance(p, str) and p.endswith(copie.TEMPORAIRE) and "x" in mode:
            compte["n"] += 1
            if compte["n"] == 5:
                raise OSError(errno.ENODEV if hasattr(errno, "ENODEV") else 19, "périphérique absent")
        return vrai(p, mode, *a, **k)
    monkeypatch.setattr(builtins, "open", debranche)
    lancer_copie(env, cs, env.G)
    monkeypatch.setattr(builtins, "open", vrai)
    assert compte["n"] == 5
    assert "ARRÊTÉE — destination : création du fichier temporaire" in _dernier(env, "copie_")
