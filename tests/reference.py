"""Arborescence de référence figée : sert au test de non-régression « sans --regles, le plan
est identique à celui de plan.py v1.2 » (tests/donnees/reference_v12.csv)."""
import os

AN = 1433152800  # 1er juin 2015, fixe (indépendant du fuseau horaire)


def _f(chemin, taille):
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    with open(chemin, "wb") as h:
        h.write(b"x" * taille)
    os.utime(chemin, (AN, AN))


def construire(racine):
    sv = os.path.join(racine, "Sauvegardes")
    for date in ("2020-10-20", "2023-04-27"):
        u = os.path.join(sv, "PC Travail", date)
        for d in ("Desktop", "Documents", "Pictures", "Downloads", "Music", "Videos"):
            _f(os.path.join(u, "Users", "moi", d, "a.txt"), 10)
        _f(os.path.join(u, "Users", "moi", "NTUSER.DAT"), 30)
        _f(os.path.join(u, "Users", "moi", "AppData", "Local", "Temp", "t.tmp"), 100)
        _f(os.path.join(u, "Users", "moi", "AppData", "Roaming", "app", "conf.ini"), 20)
        _f(os.path.join(u, "Users", "moi", "Pictures", "Vacances", "p.jpg"), 5000)
        _f(os.path.join(u, "Users", "moi", "Documents", "Perso", "banque", "releve.pdf"), 70)
        _f(os.path.join(u, "Users", "desktop.ini"), 1)
        _f(os.path.join(u, "projets", "site", "package.json"), 2)
        _f(os.path.join(u, "projets", "site", "node_modules", "x", "i.js"), 500)
        _f(os.path.join(u, "projets", "site", "src", "app.ts"), 40)
        _f(os.path.join(u, "projets", "site", ".svn", "p.svn-base"), 7)
        _f(os.path.join(u, "projets", "site-api", "pom.xml"), 3)
        _f(os.path.join(u, "projets", "site-api", "src", "A.java"), 60)
        _f(os.path.join(u, "Windows", "System32", "k.dll"), 900)
        _f(os.path.join(u, "Program Files", "a.exe"), 9)
        _f(os.path.join(u, "pagefile.sys"), 777)
    _f(os.path.join(sv, "Photos famille", "IMG1.jpg"), 3000)
    _f(os.path.join(sv, "Photos famille", "2019", "IMG2.jpg"), 3000)
    _f(os.path.join(sv, "PC Proche", "Desktop", "film.mp4"), 4000)
    _f(os.path.join(sv, "PC Proche", "Documents", "lettre.doc"), 30)
    _f(os.path.join(sv, "PC Proche", "Pictures", "x.jpg"), 300)
    _f(os.path.join(sv, "PC Proche", "AppData", "Roaming", "y.ini"), 3)
    _f(os.path.join(sv, "notes.txt"), 3)
    _f(os.path.join(racine, "$RECYCLE.BIN", "z"), 44)


def construire_aleatoire(racine, graine):
    """Arborescence pseudo-aléatoire portable (noms valides sous Windows et Linux, sans
    collision de casse ; un fichier qui tomberait sur un dossier existant est sauté de la
    même façon partout) : profils, projets, régénérable, îles .git / Windows.old, copies
    système, accents, dossier au nom long."""
    import random
    rnd = random.Random(graine)
    noms = ["Users", "moi", "Desktop", "Documents", "Pictures", "AppData", "Local", "Temp",
            "Cache", "node_modules", ".git", "Windows.old", "Windows", "Program Files",
            "ProgramData", "target", "build", "src", ".svn", ".idea", "Sauvegardes",
            "2020-01-02", "2021-03-04", "Photos", "Vacances", "$RECYCLE.BIN", "proj",
            "Mes documents", "Ma musique", "x", "Été", "dossier long " + "y" * 15]
    fichiers = ["a.jpg", "b.mp4", "c.txt", "package.json", "pom.xml", "NTUSER.DAT",
                "pagefile.sys", "d.dmp", "e.js", "f.TXT", "g.ts", "h i.doc"]
    for _ in range(rnd.randint(30, 70)):
        chemin = os.path.join(racine, *[rnd.choice(noms) for _ in range(rnd.randint(0, 4))])
        f = os.path.join(chemin, rnd.choice(fichiers))
        if os.path.exists(f):
            continue
        try:
            _f(f, rnd.randint(0, 3000))
        except OSError:
            continue
    os.makedirs(racine, exist_ok=True)
