"""Tests de journal_cmd.py : un journal par commande."""
import os
import subprocess
import sys

import pytest

ICI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ICI)
import journal_cmd  # noqa: E402
import scan  # noqa: E402


@pytest.fixture
def dossier(tmp_path, monkeypatch):
    d = tmp_path / "journaux"
    monkeypatch.setattr(journal_cmd, "DOSSIER", str(d))
    return d


def _journaux(d):
    return sorted(os.listdir(d)) if os.path.isdir(d) else []


def _lire(d):
    noms = _journaux(d)
    assert len(noms) == 1, noms
    return open(os.path.join(d, noms[0]), encoding="utf-8").read()


def test_ecran_et_issue_notes(dossier, capsys):
    def f(**k):
        print("Bonjour")
        print("Erreur : quelque chose", file=sys.stderr)
        return 2
    assert journal_cmd.executer("essai", f, ["--x", "y"]) == 2
    texte = _lire(dossier)
    assert "--x y" in texte and "Bonjour" in texte and "Erreur : quelque chose" in texte
    assert "Issue : terminé (code 2)" in texte
    assert _journaux(dossier)[0].endswith("_essai.log")
    assert "Bonjour" in capsys.readouterr().out          # l'écran reste inchangé


def test_erreur_inattendue_trace_complete(dossier, capsys):
    def f(**k):
        raise ValueError("boum")
    assert journal_cmd.executer("essai", f, []) == 1
    texte = _lire(dossier)
    assert "ERREUR INATTENDUE" in texte and "Traceback" in texte and "ValueError: boum" in texte
    err = capsys.readouterr().err
    assert "Erreur inattendue : ValueError: boum" in err and "Détail dans le journal" in err


def test_interruption(dossier):
    def f(**k):
        raise KeyboardInterrupt
    assert journal_cmd.executer("essai", f, []) == 130
    assert "INTERROMPU" in _lire(dossier)


def test_progression_regroupee(dossier, monkeypatch):
    def f(**k):
        for i in range(50):
            journal_cmd.progression(print, f"  {i} fichiers analysés")
        print("Fin.")
        return 0
    journal_cmd.executer("essai", f, [])
    texte = _lire(dossier)
    assert "  49 fichiers analysés" in texte and "  3 fichiers analysés" not in texte and "Fin." in texte


def test_point_d_etape_par_minute(dossier, monkeypatch):
    t = [1000.0]
    monkeypatch.setattr(journal_cmd.time, "monotonic", lambda: t[0])

    def f(**k):
        for i in range(5):
            journal_cmd.progression(print, f"  {i} fichiers analysés")
            t[0] += 40
        return 0
    journal_cmd.executer("essai", f, [])
    texte = _lire(dossier)
    assert texte.count("[point d'étape]") == 2 and "  4 fichiers analysés" in texte
    assert "  1 fichiers analysés   [point d'étape]" in texte


def test_jamais_sur_le_disque_analyse(tmp_path, monkeypatch):
    racine = tmp_path / "disque"
    (racine / "outil" / "journaux").mkdir(parents=True)
    monkeypatch.setattr(journal_cmd, "DOSSIER", str(racine / "outil" / "journaux"))

    def f(**k):
        scan.scanner(str(racine))
        print("fini")
        return 0
    assert journal_cmd.executer("scan", f, []) == 0
    assert os.listdir(racine / "outil" / "journaux") == []


def test_journal_cree_des_que_la_racine_est_connue(dossier, tmp_path):
    racine = tmp_path / "disque"
    racine.mkdir()
    vu = {}

    def f(**k):
        scan.scanner(str(racine))
        vu["pendant"] = _journaux(dossier)
        return 0
    journal_cmd.executer("scan", f, [])
    assert len(vu["pendant"]) == 1          # présent pendant la commande (coupure de courant)


def test_garde_les_200_derniers(dossier):
    os.makedirs(dossier)
    for i in range(205):
        open(os.path.join(dossier, f"2000-01-01_{i:06d}_vieux.log"), "w").close()
    journal_cmd.executer("essai", lambda **k: 0, [])
    noms = _journaux(dossier)
    assert len(noms) == journal_cmd.GARDER and noms[-1].endswith("_essai.log")
    assert "2000-01-01_000000_vieux.log" not in noms


def test_pas_de_journal_imbrique_ni_hors_commande(dossier):
    journal_cmd.consigner("rien")              # hors commande : sans effet
    journal_cmd.proteger(None)
    assert _journaux(dossier) == []
    assert journal_cmd.executer("a", lambda **k: journal_cmd.executer("b", lambda: 0, []), []) == 0
    assert len(_journaux(dossier)) == 1


def test_dossier_impossible_la_commande_continue(tmp_path, monkeypatch):
    bloque = tmp_path / "fichier"
    bloque.write_text("x")
    monkeypatch.setattr(journal_cmd, "DOSSIER", str(bloque / "journaux"))
    assert journal_cmd.executer("essai", lambda **k: print("ok") or 0, []) == 0


def test_bout_en_bout_copie_refus_avec_journal(tmp_path):
    """Lancement réel en ligne de commande : le refus indique le journal, qui contient la cause."""
    env = dict(os.environ, PYTHONIOENCODING="utf-8")   # Windows : console en cp1252 sinon
    copie_outil = tmp_path / "outil"
    subprocess.run([sys.executable, "-c", "import shutil,sys; shutil.copytree(sys.argv[1], sys.argv[2], "
                    "ignore=shutil.ignore_patterns('journaux','rapports','__pycache__','.git'))",
                    ICI, str(copie_outil)], check=True)
    (tmp_path / "src").mkdir()
    r = subprocess.run([sys.executable, str(copie_outil / "trisauvegardes.py"), "controler",
                        str(tmp_path / "absent.csv"), str(tmp_path / "src")], capture_output=True, text=True,
                       env=env, encoding="utf-8", errors="replace")
    assert r.returncode == 1 and "Refus" in r.stderr and "Détail dans le journal" in r.stderr
    d = copie_outil / "journaux"
    texte = open(os.path.join(d, _journaux(d)[0]), encoding="utf-8").read()
    assert "Refus" in texte and "Issue : terminé (code 1)" in texte


def _outil_copie(tmp_path, ou):
    subprocess.run([sys.executable, "-c", "import shutil,sys; shutil.copytree(sys.argv[1], sys.argv[2], "
                    "ignore=shutil.ignore_patterns('journaux','rapports','__pycache__','.git'))",
                    ICI, str(ou)], check=True)


@pytest.mark.parametrize("args", [
    ["scan", "{D}"],                                   # scan refusé (sortie par défaut sur le disque)
    ["plan", "{D}", "--regles", "{D}/absent.csv"],
    ["controler", "{D}/absent.csv", "{D}"],
    ["scan", "{D}", "--profondeur", "0"],
])
def test_refus_precoces_rien_sur_le_disque_analyse(tmp_path, args):
    disque = tmp_path / "disque"
    _outil_copie(tmp_path, disque / "outil")
    argv = [a.replace("{D}", str(disque)) for a in args]
    subprocess.run([sys.executable, str(disque / "outil" / "trisauvegardes.py"), *argv],
                   capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert not (disque / "outil" / "journaux").exists()


def test_assistant_abandonne_rien_sur_le_disque_analyse(tmp_path):
    disque = tmp_path / "disque"
    _outil_copie(tmp_path, disque / "outil")
    r = subprocess.run([sys.executable, str(disque / "outil" / "scan.py")],
                       input=f"{disque}\n\n\nn\n", capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    assert r.returncode in (0, 1)
    assert not (disque / "outil" / "journaux").exists()


def test_liste_d_erreurs_conservee(dossier):
    def f(**k):
        for n in (3, 12, 40):
            print(f"  - ligne {n} : source absente du scan")
        return 1
    journal_cmd.executer("essai", f, [])
    texte = _lire(dossier)
    assert all(f"ligne {n} : source absente" in texte for n in (3, 12, 40))


def test_saisies_notees_et_garde_sur_saisie(dossier, tmp_path, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda q="": "oui")

    def f(entree=input):
        entree("Lancer ? ")
        return 0
    journal_cmd.executer("essai", f, [])
    assert "[saisie] Lancer ? → oui" in _lire(dossier)
    # une réponse qui désigne le disque contenant les journaux désactive le journal
    parent = os.path.dirname(str(dossier))
    monkeypatch.setattr("builtins.input", lambda q="": parent)
    os.remove(os.path.join(dossier, _journaux(dossier)[0]))
    journal_cmd.executer("essai", f, [])
    assert _journaux(dossier) == []


def test_panne_du_journal_ne_fait_pas_echouer(dossier, monkeypatch):
    def f(**k):
        journal_cmd.proteger(None)
        journal_cmd._session.f.close()          # toute écriture suivante échoue
        print("suite")
        journal_cmd.consigner("incident")
        journal_cmd.trace(ValueError("x"))
        return 0
    assert journal_cmd.executer("essai", f, []) == 0


def test_trace_a_l_ecran_si_journal_desactive(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(journal_cmd, "DOSSIER", str(tmp_path / "journaux"))

    def f(**k):
        journal_cmd.proteger(str(tmp_path))      # journal sur le « disque analysé » : désactivé
        raise RuntimeError("boum")
    assert journal_cmd.executer("essai", f, []) == 1
    err = capsys.readouterr().err
    assert "Traceback" in err and "RuntimeError: boum" in err
    assert not (tmp_path / "journaux").exists()


def test_rotation_ne_touche_pas_aux_fichiers_etrangers(dossier):
    os.makedirs(dossier)
    for i in range(199):
        open(os.path.join(dossier, f"2000-01-01_{i:06d}_vieux.log"), "w").close()
    for n in ("0_notes_perso.log", "installation.log"):
        open(os.path.join(dossier, n), "w").close()
    journal_cmd.executer("essai", lambda **k: 0, [])
    noms = _journaux(dossier)
    assert "0_notes_perso.log" in noms and "installation.log" in noms
    assert len([n for n in noms if journal_cmd.MOTIF_NOM.match(n)]) == 200


def test_flux_restaures_et_systemexit_texte(dossier, capsys):
    avant = (sys.stdout, sys.stderr)

    def f(**k):
        raise SystemExit("message de sortie")
    assert journal_cmd.executer("essai", f, []) == 1
    assert (sys.stdout, sys.stderr) == avant
    assert "message de sortie" in capsys.readouterr().err
