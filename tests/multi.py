"""Outils de test du cycle 5b : deux disques sources simulés (S1, S2) et deux destinations (G, H),
avec des plans à règles et un assemblage."""
import csv
import os
import time

import pytest

import copie
import plan
import scan

AN_2015 = time.mktime((2015, 6, 1, 12, 0, 0, 0, 0, -1))
SERIES = (("S1", "AAAA0001"), ("S2", "AAAA0002"), ("G", "BBBB0002"), ("H", "CCCC0003"))


def fichier(chemin, contenu=b"x" * 10, mtime=AN_2015):
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    with open(chemin, "wb") as f:
        f.write(contenu)
    os.utime(chemin, (mtime, mtime))


@pytest.fixture
def env2(tmp_path, monkeypatch):
    for d, _ in SERIES:
        (tmp_path / d).mkdir()
    etat = {"ro": True, "fs_dest": "NTFS"}

    def ident(chemin):
        chemin = os.path.abspath(chemin)
        for nom, serie in SERIES:
            point = str(tmp_path / nom)
            if chemin == point or chemin.startswith(point + os.sep):
                source = nom.startswith("S")
                return {"serie": serie, "fs": "NTFS" if source else etat["fs_dest"], "nom": nom,
                        "point": point, "lecture_seule": etat["ro"] if source else False,
                        "dans_volume": os.path.relpath(chemin, point), "sep": os.sep, "racine": chemin}
        return {"serie": "EEEE0005", "fs": "ext4", "nom": "", "point": os.sep, "lecture_seule": False,
                "dans_volume": os.path.relpath(chemin, os.sep), "sep": os.sep, "racine": chemin}

    monkeypatch.setattr(plan, "identite_volume", ident)
    monkeypatch.setattr(copie, "identite_volume", ident)

    class Env:
        pass
    e = Env()
    e.tmp, e.etat = tmp_path, etat
    e.S1, e.S2 = str(tmp_path / "S1"), str(tmp_path / "S2")
    e.G, e.H = str(tmp_path / "G" / "Rangé"), str(tmp_path / "H" / "Rangé")
    e.out = str(tmp_path / "out")
    return e


def faire_plan(env, racine, regles, nom):
    """Plan d'un disque simulé avec règles [(source, destination[, récupérer])] ; renvoie le CSV."""
    chemin = os.path.join(str(env.tmp), f"regles_{nom}.csv")
    with open(chemin, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["Source", "Destination", "Récupérer"])
        for r in regles:
            w.writerow(list(r) + [""] * (3 - len(r)))
    res = scan.scanner(racine)
    rs = plan.resoudre_regles(res, plan.lire_fichier_regles(chemin))
    md, cs, bilan = plan.faire_plan(res, os.path.join(env.out, nom), regles=rs, nom_regles=chemin)
    return cs


def deux_disques(env):
    """S1 = disque de 1 To, S2 = MyBook ; destinations disjointes."""
    fichier(os.path.join(env.S1, "PC Travail", "Documents", "cv.docx"), b"cv" * 50)
    fichier(os.path.join(env.S1, "PC Travail", "Documents", "lettre.docx"), b"lettre")
    fichier(os.path.join(env.S1, "PC Travail", "Projets", "app", "Main.java"), b"class M{}")
    fichier(os.path.join(env.S2, "Trié", "Vidéos", "Animés", "ep1.mkv"), os.urandom(3000))
    fichier(os.path.join(env.S2, "Trié", "Documents", "impots.pdf"), b"pdf" * 30)
    fichier(os.path.join(env.S2, "Trié", "Jeux", "SteamLibrary", "jeu.pak"), b"j" * 99)
    p1 = faire_plan(env, env.S1, [("PC Travail", "Travail\\EntrepriseA\\Poste")], "S1")
    p2 = faire_plan(env, env.S2, [("Trié\\Vidéos", "Perso\\Vidéos"),
                                  ("Trié\\Documents", "Perso\\Documents"),
                                  ("Trié\\Jeux", "Perso\\Jeux")], "S2")
    return p1, p2
