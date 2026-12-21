"""Tests de copie.py 1.2 (cycle 5b) : plusieurs plans (un par disque) dans une même destination."""
import json
import os
import sys

import pytest

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(ICI))
sys.path.insert(0, ICI)
import assembler  # noqa: E402
import copie  # noqa: E402
from multi import deux_disques, env2, faire_plan, fichier  # noqa: E402,F401

RIEN = lambda *a: None  # noqa: E731


def assemblage(env, plans):
    md, cs = assembler.ecrire(assembler.assembler(plans), env.out)
    return cs


def copier(env, p, source, dest, ass, **kw):
    kw.setdefault("afficher", RIEN)
    return copie.copier(p, source, dest, env.out, confirmer=False, assemblage=ass, **kw)


def verifier(env, dest, **kw):
    kw.setdefault("afficher", RIEN)
    return copie.verifier(dest, env.out, **kw)


def m_ass(dest):
    return copie.lire_marqueur_assemblage(dest)


@pytest.fixture
def base(env2):
    p1, p2 = deux_disques(env2)
    return env2, p1, p2, assemblage(env2, [p1, p2])


def test_nominal_deux_plans_une_destination(base):
    env, p1, p2, a = base
    assert copier(env, p1, env.S1, env.G, a) == 2
    assert verifier(env, env.G, apres_ejection=True) == 2
    assert m_ass(env.G)["derniere_verification"]["statut"] == "INCOMPLÈTE"
    assert copier(env, p2, env.S2, env.G, a) == 2
    assert m_ass(env.G)["derniere_verification"] is None      # une copie invalide la vérification
    assert verifier(env, env.G, apres_ejection=True) == 0
    v = m_ass(env.G)["derniere_verification"]
    assert v["statut"] == "COMPLET" and v["en_trop"] == 0 and len(v["plans"]) == 2
    assert os.path.isfile(os.path.join(env.G, "Travail", "EntrepriseA", "Poste", "Documents", "cv.docx"))
    assert os.path.isfile(os.path.join(env.G, "Perso", "Vidéos", "Animés", "ep1.mkv"))
    assert not os.path.exists(os.path.join(env.G, "Perso", "Jeux"))     # jeu retiré : non copié
    etats = os.listdir(os.path.join(env.G, copie.DOSSIER_ETAT, copie.PLANS))
    assert len(etats) == 2
    for e in etats:
        assert os.path.isfile(os.path.join(env.G, copie.DOSSIER_ETAT, copie.PLANS, e, copie.JOURNAL))
    assert not os.path.exists(os.path.join(env.G, copie.DOSSIER_ETAT, copie.MARQUEUR))


def test_verification_sans_ejection(base):
    env, p1, p2, a = base
    copier(env, p1, env.S1, env.G, a)
    copier(env, p2, env.S2, env.G, a)
    assert verifier(env, env.G) == 2
    assert m_ass(env.G)["derniere_verification"]["statut"] == "VÉRIFIÉE (CACHE POSSIBLE)"


def test_comparaison_de_deux_destinations(base):
    env, p1, p2, a = base
    for d in (env.G, env.H):
        copier(env, p1, env.S1, d, a)
        copier(env, p2, env.S2, d, a)
    assert verifier(env, env.H, apres_ejection=True) == 0
    assert verifier(env, env.G, apres_ejection=True, comparer=env.H) == 0
    assert m_ass(env.G)["derniere_comparaison"]["statut"] == "PROUVÉE"


def test_comparaison_refusee_si_l_autre_est_incomplete(base):
    env, p1, p2, a = base
    copier(env, p1, env.S1, env.G, a)
    copier(env, p2, env.S2, env.G, a)
    copier(env, p1, env.S1, env.H, a)
    verifier(env, env.H, apres_ejection=True)
    assert verifier(env, env.G, apres_ejection=True, comparer=env.H) == 2
    assert m_ass(env.G)["derniere_comparaison"]["statut"] == "NON PROUVÉE"


def test_comparaison_avec_un_autre_assemblage(base):
    env, p1, p2, a = base
    fichier(os.path.join(env.S2, "Trié", "Musique", "x.mp3"), b"m" * 20)
    p2b = faire_plan(env, env.S2, [("Trié\\Vidéos", "Perso\\Vidéos"), ("Trié\\Documents", "Perso\\Documents"),
                                   ("Trié\\Jeux", "Perso\\Jeux"), ("Trié\\Musique", "Perso\\Musique")], "S2b")
    a2 = assemblage(env, [p1, p2b])
    for p, s in ((p1, env.S1), (p2, env.S2)):
        copier(env, p, s, env.G, a)
    for p, s in ((p1, env.S1), (p2b, env.S2)):
        copier(env, p, s, env.H, a2)
    verifier(env, env.H, apres_ejection=True)
    assert verifier(env, env.G, apres_ejection=True, comparer=env.H) == 2


def test_plan_hors_assemblage_refuse(base):
    env, p1, p2, a = base
    fichier(os.path.join(env.S1, "autre", "z.txt"), b"z")
    p1b = faire_plan(env, env.S1, [("PC Travail", "Travail\\EntrepriseA\\Poste"), ("autre", "Perso\\Z")], "S1b")
    with pytest.raises(copie.Refus, match="ne fait pas partie"):
        copier(env, p1b, env.S1, env.G, a)
    assert not os.path.exists(env.G)


def test_assemblage_incomplet_refuse(env2):
    fichier(os.path.join(env2.S1, "A", "a.txt"), b"1")
    fichier(os.path.join(env2.S2, "B", "b.txt"), b"2")
    p1 = faire_plan(env2, env2.S1, [("A", "Perso\\Docs")], "S1")
    p2 = faire_plan(env2, env2.S2, [("B", "Perso\\Docs")], "S2")
    a = assemblage(env2, [p1, p2])
    with pytest.raises(copie.Refus, match="INCOMPLET"):
        copier(env2, p1, env2.S1, env2.G, a)


def test_mauvaise_source_pour_le_plan(base):
    env, p1, p2, a = base
    with pytest.raises(copie.Refus):
        copier(env, p1, env.S2, env.G, a)
    assert not os.path.exists(env.G)


def test_autre_assemblage_sur_destination_commencee(base):
    env, p1, p2, a = base
    copier(env, p1, env.S1, env.G, a)
    fichier(os.path.join(env.S2, "Trié", "Musique", "x.mp3"), b"m" * 20)
    p2b = faire_plan(env, env.S2, [("Trié\\Vidéos", "Perso\\Vidéos"), ("Trié\\Documents", "Perso\\Documents"),
                                   ("Trié\\Jeux", "Perso\\Jeux"), ("Trié\\Musique", "Perso\\Musique")], "S2b")
    a2 = assemblage(env, [p1, p2b])
    with pytest.raises(copie.Refus, match="AUTRE assemblage"):
        copier(env, p1, env.S1, env.G, a2)


def test_melange_simple_et_assemblage_refuse(base):
    env, p1, p2, a = base
    copie.copier(p1, env.S1, env.G, env.out, confirmer=False, afficher=RIEN)       # sans assemblage
    with pytest.raises(copie.Refus, match="seul plan"):
        copier(env, p2, env.S2, env.G, a)
    copier(env, p1, env.S1, env.H, a)
    with pytest.raises(copie.Refus, match="--assemblage"):
        copie.copier(p1, env.S1, env.H, env.out, confirmer=False, afficher=RIEN)
    with pytest.raises(copie.Refus, match="exceptions"):
        verifier(env, env.H, exceptions=os.path.join(str(env.tmp), "x.txt"))


def test_destination_non_vide_refusee(base):
    env, p1, p2, a = base
    fichier(os.path.join(env.G, "perso.txt"), b"a moi")
    with pytest.raises(copie.Refus, match="pas vide"):
        copier(env, p1, env.S1, env.G, a)


def test_reprise_apres_coupure_pendant_le_second_plan(base, monkeypatch):
    env, p1, p2, a = base
    copier(env, p1, env.S1, env.G, a)
    vrai = copie.Copieur._copier
    n = {"k": 0}

    def coupe(self, *args, **kw):
        n["k"] += 1
        if n["k"] == 2:
            raise KeyboardInterrupt
        return vrai(self, *args, **kw)
    monkeypatch.setattr(copie.Copieur, "_copier", coupe)
    assert copier(env, p2, env.S2, env.G, a) == 130
    monkeypatch.setattr(copie.Copieur, "_copier", vrai)
    assert copier(env, p2, env.S2, env.G, a) == 2
    assert verifier(env, env.G, apres_ejection=True) == 0


def test_copie_fausse_dans_le_second_plan(base):
    env, p1, p2, a = base
    copier(env, p1, env.S1, env.G, a)
    copier(env, p2, env.S2, env.G, a)
    cible = os.path.join(env.G, "Perso", "Documents", "impots.pdf")
    with open(cible, "r+b") as f:
        f.write(b"X")
    assert verifier(env, env.G, apres_ejection=True) == 2
    assert m_ass(env.G)["derniere_verification"]["statut"] == "INCOMPLÈTE"
    sha2 = copie.sha256_fichier(p2)
    rejets = os.path.join(copie.etat_plan(env.G, sha2), copie.REJETS)
    assert os.listdir(rejets)                               # mise à l'écart, jamais supprimée
    copier(env, p2, env.S2, env.G, a)                       # recopiée depuis la source
    assert verifier(env, env.G, apres_ejection=True) == 0


def test_fichier_en_trop_signale_sans_etre_touche(base):
    env, p1, p2, a = base
    copier(env, p1, env.S1, env.G, a)
    copier(env, p2, env.S2, env.G, a)
    intrus = os.path.join(env.G, "Perso", "intrus.txt")
    fichier(intrus, b"?")
    assert verifier(env, env.G, apres_ejection=True) == 0
    assert m_ass(env.G)["derniere_verification"]["en_trop"] == 1
    assert os.path.isfile(intrus)


def test_controler_compte_la_place_de_tous_les_plans(base, capsys):
    env, p1, p2, a = base
    import glob
    assert copie.controler(p1, env.S1, env.G, env.out, afficher=RIEN, assemblage=a) == 0
    rapport = sorted(glob.glob(os.path.join(env.out, "controle_*.md")))[-1]
    texte = open(rapport, encoding="utf-8").read()
    assert "Assemblage" in texte and "Autre plan de l'assemblage" in texte
    os.remove(p2)
    with pytest.raises(copie.Refus, match="introuvable"):
        copie.controler(p1, env.S1, env.G, env.out, afficher=RIEN, assemblage=a)


def test_assemblage_change_dans_la_destination(base):
    env, p1, p2, a = base
    copier(env, p1, env.S1, env.G, a)
    local = os.path.join(env.G, copie.DOSSIER_ETAT, copie.ASSEMBLAGE_COPIE)
    with open(local, "a", encoding="utf-8") as f:
        f.write("x\n")
    with pytest.raises(copie.Refus):
        verifier(env, env.G)


def test_main_avec_assemblage(base):
    env, p1, p2, a = base
    assert copie.main(["controler", p1, env.S1, env.G, "--sortie", env.out, "--assemblage", a]) == 0
    reponses = iter(["COPIER"])
    assert copie.main(["copier", p1, env.S1, env.G, "--sortie", env.out, "--assemblage", a],
                      entree=lambda q: next(reponses)) == 2
    assert json.load(open(os.path.join(env.G, copie.DOSSIER_ETAT, copie.MARQUEUR_ASSEMBLAGE),
                          encoding="utf-8"))["version"] == 2


def _autre_assemblage(env, p1):
    fichier(os.path.join(env.S2, "Trié", "Musique", "x.mp3"), b"m" * 20)
    p2b = faire_plan(env, env.S2, [("Trié\\Vidéos", "Perso\\Vidéos"), ("Trié\\Documents", "Perso\\Documents"),
                                   ("Trié\\Jeux", "Perso\\Jeux"), ("Trié\\Musique", "Perso\\Musique")], "S2b")
    return p2b, assemblage(env, [p1, p2b])


def test_assemblage_qui_note_un_autre_disque_refuse(base):
    import csv
    env, p1, p2, a = base
    rows = list(csv.reader(open(a, encoding="utf-8-sig", newline=""), delimiter=";"))
    sha1 = copie.sha256_fichier(p1)
    for r in rows[1:-1]:
        if r[1] == sha1:
            ident = json.loads(r[3])
            ident["serie"] = "FFFF9999"
            r[3] = json.dumps(ident, sort_keys=True)
    faux = os.path.join(str(env.tmp), "faux.csv")
    with open(faux, "w", encoding="utf-8-sig", newline="") as f:
        csv.writer(f, delimiter=";").writerows(rows)
    with pytest.raises(copie.Refus, match="même disque"):
        copier(env, p1, env.S1, env.G, faux)


def test_comparaison_autre_assemblage_dit_pourquoi(base):
    import glob
    env, p1, p2, a = base
    p2b, a2 = _autre_assemblage(env, p1)
    for p, s in ((p1, env.S1), (p2, env.S2)):
        copier(env, p, s, env.G, a)
    for p, s in ((p1, env.S1), (p2b, env.S2)):
        copier(env, p, s, env.H, a2)
    verifier(env, env.H, apres_ejection=True)
    verifier(env, env.G, apres_ejection=True, comparer=env.H)
    md = sorted(glob.glob(os.path.join(env.out, "verification_ensemble_*.md")))[-1]
    assert "autre assemblage" in open(md, encoding="utf-8").read()


def test_copie_locale_de_l_assemblage_remplacee(base):
    import shutil
    env, p1, p2, a = base
    p2b, a2 = _autre_assemblage(env, p1)
    copier(env, p1, env.S1, env.G, a)
    local = os.path.join(env.G, copie.DOSSIER_ETAT, copie.ASSEMBLAGE_COPIE)
    os.remove(local)
    shutil.copy(a2, local)
    with pytest.raises(copie.Refus, match="a changé"):
        verifier(env, env.G)
    with pytest.raises(copie.Refus, match="assemblage"):
        copier(env, p2, env.S2, env.G, a)


def test_controler_plan_de_l_assemblage_change(base):
    env, p1, p2, a = base
    with open(p2, "a", encoding="utf-8") as f:
        f.write("\n")
    with pytest.raises(copie.Refus, match="changé"):
        copie.controler(p1, env.S1, env.G, env.out, afficher=RIEN, assemblage=a)


def test_controler_place_insuffisante_pour_l_ensemble(base, monkeypatch):
    import glob
    import shutil
    env, p1, p2, a = base
    os.makedirs(env.G)
    bloc = copie.taille_bloc(env.G)
    n1 = copie.lire_plan(p1).n_copier
    libre = copie.PLACE_MIN + int(n1 * bloc * (1 + copie.MARGE_PLACE)) + bloc   # assez pour p1 seul
    monkeypatch.setattr(copie, "disk_usage", lambda p: shutil._ntuple_diskusage(10 ** 12, 0, libre))
    copie.controler(p1, env.S1, env.G, env.out, afficher=RIEN)
    seul = open(sorted(glob.glob(os.path.join(env.out, "controle_*.md")))[-1], encoding="utf-8").read()
    assert "ça passe" in seul
    copie.controler(p1, env.S1, env.G, env.out, afficher=RIEN, assemblage=a)
    tout = open(sorted(glob.glob(os.path.join(env.out, "controle_*.md")))[-1], encoding="utf-8").read()
    assert "PLACE INSUFFISANTE" in tout


def test_assemblage_falsifie_rattrape_a_la_copie(env2):
    """Relecture hostile n° 1 : statut forcé à COMPLET et ligne de contrôle recalculée à la main.
    La copie du 2e plan refait le contrôle avec le plan déjà présent et refuse, sans rien toucher."""
    import csv
    fichier(os.path.join(env2.S1, "A", "x.txt"), b"disque 1")
    fichier(os.path.join(env2.S2, "B", "x.txt"), b"disque 2")
    p1 = faire_plan(env2, env2.S1, [("A", "Perso\\Commun")], "S1")
    p2 = faire_plan(env2, env2.S2, [("B", "Perso\\Commun")], "S2")
    md, cs = assembler.ecrire(assembler.assembler([p1, p2]), env2.out)
    rows = list(csv.reader(open(cs, encoding="utf-8-sig", newline=""), delimiter=";"))
    rows[-1][2] = "COMPLET"
    info = json.loads(rows[-1][6])
    info["collisions"] = 0
    rows[-1][6] = json.dumps(info, sort_keys=True)
    faux = os.path.join(str(env2.tmp), "faux.csv")
    with open(faux, "w", encoding="utf-8-sig", newline="") as f:
        csv.writer(f, delimiter=";", lineterminator="\r\n").writerows(rows)
    copier(env2, p1, env2.S1, env2.G, faux)
    cible = os.path.join(env2.G, "Perso", "Commun", "x.txt")
    with pytest.raises(copie.Refus, match="recouvre"):
        copier(env2, p2, env2.S2, env2.G, faux)
    assert open(cible, "rb").read() == b"disque 1"


def test_fichier_inconnu_jamais_deplace_en_assemblage(base):
    """Un fichier présent à une cible, non journalisé, au contenu différent : échec, jamais déplacé."""
    env, p1, p2, a = base
    copier(env, p1, env.S1, env.G, a)
    intrus = os.path.join(env.G, "Perso", "Documents", "impots.pdf")
    fichier(intrus, b"autre contenu")
    assert copier(env, p2, env.S2, env.G, a) == 2
    assert open(intrus, "rb").read() == b"autre contenu"
    sha2 = copie.sha256_fichier(p2)
    assert not os.listdir(os.path.join(copie.etat_plan(env.G, sha2), copie.REJETS))
    assert verifier(env, env.G, apres_ejection=True) == 2


def test_dossier_d_etat_incoherent_refuse(base):
    env, p1, p2, a = base
    copier(env, p1, env.S1, env.G, a)
    etat = copie.etat_plan(env.G, copie.sha256_fichier(p1))
    m = copie.lire_marqueur(env.G, etat=etat)
    m["assemblage"] = "0" * 64
    copie.ecrire_marqueur(env.G, m, etat=etat)
    with pytest.raises(copie.Refus, match="ne correspond pas"):
        verifier(env, env.G)


def test_comparaison_tient_le_verrou_de_l_autre(base, monkeypatch):
    env, p1, p2, a = base
    for d in (env.G, env.H):
        copier(env, p1, env.S1, d, a)
        copier(env, p2, env.S2, d, a)
    verifier(env, env.H, apres_ejection=True)
    pris = []
    vrai = copie.Verrou.prendre.__func__

    def espion(cls, chemin):
        pris.append(chemin)
        return vrai(cls, chemin)
    monkeypatch.setattr(copie.Verrou, "prendre", classmethod(espion))
    assert verifier(env, env.G, apres_ejection=True, comparer=env.H) == 0
    autre = [c for c in pris if c.startswith(env.H)]
    assert len(autre) == 1


# ================================================================ relecture hostile n° 2

def test_exception_en_assemblage_laisse_le_fichier_present(base, monkeypatch):
    """Constat 1 : en assemblage, une exception ne met jamais à l'écart un fichier présent à sa
    cible (il peut appartenir à un autre plan) ; il est laissé en place et consigné."""
    env, p1, p2, a = base
    copier(env, p1, env.S1, env.G, a)
    intrus = os.path.join(env.G, "Perso", "Documents", "impots.pdf")
    fichier(intrus, b"autre contenu")
    exc = os.path.join(str(env.tmp), "exceptions.txt")
    with open(exc, "w", encoding="utf-8") as f:
        f.write(os.path.join("Trié", "Documents", "impots.pdf") + "\n")
    copier(env, p2, env.S2, env.G, a, exceptions=exc)
    assert open(intrus, "rb").read() == b"autre contenu"
    sha2 = copie.sha256_fichier(p2)
    assert not os.listdir(os.path.join(copie.etat_plan(env.G, sha2), copie.REJETS))


def _sans_plan_local(env, p):
    etat = copie.etat_plan(env.G, copie.sha256_fichier(p))
    os.remove(os.path.join(etat, copie.PLAN_COPIE))


def test_recontrole_avec_le_plan_du_pc_si_la_copie_locale_manque(base):
    """Constat 3 : la copie locale du plan déjà commencé manque : le plan du PC, à la bonne
    empreinte, sert au contrôle des collisions."""
    env, p1, p2, a = base
    copier(env, p1, env.S1, env.G, a)
    _sans_plan_local(env, p1)
    assert copier(env, p2, env.S2, env.G, a) == 2       # comme en nominal : vérification à faire
    assert os.path.isfile(os.path.join(env.G, "Perso", "Documents", "impots.pdf"))


def test_recontrole_refuse_sans_aucun_plan_a_la_bonne_empreinte(base):
    env, p1, p2, a = base
    copier(env, p1, env.S1, env.G, a)
    _sans_plan_local(env, p1)
    with open(p1, "a", encoding="utf-8") as f:
        f.write("\n")
    with pytest.raises(copie.Refus, match="introuvable"):
        copier(env, p2, env.S2, env.G, a)
    assert not os.path.exists(os.path.join(env.G, "Perso"))


def test_recontrole_refuse_un_dossier_d_etat_inconnu(base):
    env, p1, p2, a = base
    copier(env, p1, env.S1, env.G, a)
    os.makedirs(os.path.join(env.G, copie.DOSSIER_ETAT, copie.PLANS, "0123456789abcdef"))
    with pytest.raises(copie.Refus, match="inconnu"):
        copier(env, p2, env.S2, env.G, a)


def test_destination_debranchee_pendant_la_verification_d_ensemble(base, monkeypatch):
    """Constat 5 : la destination disparaît après le premier plan : ARRÊTÉE, pas d'exception
    non rattrapée, rapport écrit sur le PC."""
    import glob
    env, p1, p2, a = base
    copier(env, p1, env.S1, env.G, a)
    copier(env, p2, env.S2, env.G, a)
    vrai = copie._verifier_sous_verrou
    debranche = os.path.join(str(env.tmp), "G_debranche")
    etat = {"debranche": False}

    def puis_debrancher(*args, **kw):
        code = vrai(*args, **kw)
        etat["debranche"] = True
        # Sous Windows, le dossier ne se renomme pas tant que le verrou y est ouvert : le
        # débranchement y est seulement simulé par les deux fonctions ci-dessous.
        if os.name != "nt":
            os.rename(os.path.join(str(env.tmp), "G"), debranche)
        return code

    def hors_ligne(vraie):
        def f(dest, *a, **k):
            if etat["debranche"] and os.path.abspath(dest) == os.path.abspath(env.G):
                raise OSError(19, "périphérique débranché (simulé)")
            return vraie(dest, *a, **k)
        return f
    monkeypatch.setattr(copie, "_verifier_sous_verrou", puis_debrancher)
    monkeypatch.setattr(copie, "lire_marqueur", hors_ligne(copie.lire_marqueur))
    monkeypatch.setattr(copie, "ecrire_marqueur", hors_ligne(copie.ecrire_marqueur))
    code = verifier(env, env.G, apres_ejection=True)
    assert code != 0
    md = sorted(glob.glob(os.path.join(env.out, "verification_ensemble_*.md")))[-1]
    assert "ARRÊTÉE" in open(md, encoding="utf-8").read()


def test_copie_locale_de_l_assemblage_avec_une_autre_empreinte_refusee(base):
    """Constat 8 : la copie locale de l'assemblage est recontrôlée à la vérification."""
    env, p1, p2, a = base
    copier(env, p1, env.S1, env.G, a)
    local = os.path.join(env.G, copie.DOSSIER_ETAT, copie.ASSEMBLAGE_COPIE)
    with open(local, "a", encoding="utf-8") as f:
        f.write("\n")
    with pytest.raises(copie.Refus):
        verifier(env, env.G)


def test_recontrole_ignore_une_copie_locale_du_plan_remplacee(base):
    """La copie locale d'un plan déjà commencé n'est prise qu'à la bonne empreinte."""
    import shutil
    env, p1, p2, a = base
    copier(env, p1, env.S1, env.G, a)
    etat = copie.etat_plan(env.G, copie.sha256_fichier(p1))
    shutil.copy(p2, os.path.join(etat, copie.PLAN_COPIE))
    assert copier(env, p2, env.S2, env.G, a) == 2       # plan du PC pris à la place
