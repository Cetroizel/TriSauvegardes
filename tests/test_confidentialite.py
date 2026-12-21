"""Garde-fou de confidentialité : aucun terme personnel dans ce qui est (ou sera) versionné.

La liste des termes interdits est locale et n'est jamais versionnée :
`perso/termes_interdits.txt`, un terme par ligne (casse et accents NFC/NFD indifférents,
lignes vides et lignes commençant par `#` ignorées). Sans ce fichier, le contrôle des
termes est ignoré (cas d'un clone neuf) ; les contrôles sur le dossier `perso/` restent actifs.
"""
import os
import subprocess
import unicodedata

import pytest

ICI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LISTE = os.path.join(ICI, "perso", "termes_interdits.txt")


def _git(*args):
    try:
        r = subprocess.run(["git", "-C", ICI, *args], capture_output=True, check=False)
    except OSError:
        pytest.skip("git introuvable")
    if r.returncode != 0:
        pytest.skip("pas un dépôt git : " + r.stderr.decode("utf-8", "replace").strip())
    return r.stdout


def _fichiers_versionnables():
    """Fichiers suivis, plus les nouveaux fichiers non ignorés (ceux qu'un `git add .` prendrait)."""
    suivis = _git("ls-files", "-z").split(b"\0")
    nouveaux = _git("ls-files", "-z", "--others", "--exclude-standard").split(b"\0")
    noms = {n.decode("utf-8", "surrogateescape") for n in suivis + nouveaux if n}
    return sorted(n for n in noms if os.path.isfile(os.path.join(ICI, n)))


def _norm(texte):
    return unicodedata.normalize("NFC", texte).casefold()


def lire_termes(chemin):
    with open(chemin, encoding="utf-8-sig") as f:
        termes = [_norm(l.strip()) for l in f]
    return [t for t in termes if t and not t.startswith("#")]


def chercher(termes, fichiers, racine):
    """Liste des (fichier, numéro de ligne, terme) trouvés, nom du fichier compris (ligne 0)."""
    trouves = []
    for nom in fichiers:
        for t in termes:
            if t in _norm(nom):
                trouves.append((nom, 0, t))
        with open(os.path.join(racine, nom), "rb") as f:
            texte = f.read().decode("utf-8", "replace")
        for i, ligne in enumerate(texte.splitlines(), 1):
            l = _norm(ligne)
            for t in termes:
                if t in l:
                    trouves.append((nom, i, t))
    return trouves


def test_aucun_terme_interdit_dans_le_depot():
    if not os.path.isfile(LISTE):
        pytest.skip("pas de liste locale perso/termes_interdits.txt")
    termes = lire_termes(LISTE)
    assert termes, "la liste perso/termes_interdits.txt est vide"
    trouves = chercher(termes, _fichiers_versionnables(), ICI)
    assert not trouves, "termes interdits dans des fichiers versionnables :\n" + "\n".join(
        f"  {n}:{i} : {t}" for n, i, t in trouves)


def test_dossier_perso_jamais_versionne():
    assert not [n for n in _fichiers_versionnables() if n.replace("\\", "/").startswith("perso/")]
    # Ignoré même pour un fichier qu'une future règle de la liste blanche autoriserait.
    for essai in ("perso/termes_interdits.txt", "perso/docs/notes.md", "perso/regles.csv"):
        r = subprocess.run(["git", "-C", ICI, "check-ignore", "-q", "--no-index", essai],
                           capture_output=True, check=False)
        assert r.returncode == 0, f"{essai} n'est pas ignoré par .gitignore"


def test_recherche_casse_accents_et_nom_de_fichier(tmp_path):
    (tmp_path / "a.md").write_text("ligne\nChez DUPONT-Électrique\n", encoding="utf-8")
    (tmp_path / "dupont.txt").write_text("rien", encoding="utf-8")
    (tmp_path / "b.md").write_text("e\u0301lectrique en NFD\n", encoding="utf-8")
    (tmp_path / "c.md").write_bytes(b"\xff\xfe octets non UTF-8\n")
    liste = tmp_path / "liste.txt"
    liste.write_text("\ufeff# commentaire\n\nDupont\n  ÉLECTRIQUE  \n", encoding="utf-8")
    termes = lire_termes(liste)
    assert termes == ["dupont", "électrique"]
    trouves = chercher(termes, ["a.md", "b.md", "c.md", "dupont.txt"], str(tmp_path))
    assert sorted(trouves) == [("a.md", 2, "dupont"), ("a.md", 2, "électrique"),
                               ("b.md", 1, "électrique"), ("dupont.txt", 0, "dupont")]
