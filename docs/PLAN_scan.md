# Plan — scan.py (v1), analyse de structure d'un disque de sauvegardes

## Objectif
Comprendre ce que contient le disque de 1 To (plusieurs sauvegardes d'ordinateurs au fil des années, parfois imbriquées) **avant** de décider comment les regrouper. Premier cycle : un rapport, pas de base, pas de modification.

## Garde-fous (non négociables)
1. **Lecture seule stricte** : uniquement `os.scandir` + `stat`. Aucun fichier du disque n'est ouvert (ni lu, ni haché, ni EXIF). Testé automatiquement : `open` est interdit sur la racine scannée pendant les tests.
2. **Aucune écriture sur le disque scanné** : le dossier de sortie est refusé s'il est dans la racine scannée (comparaison après `realpath` + `normcase`).
3. **Pas de liens** : liens symboliques, jonctions et points d'analyse Windows ne sont pas suivis ; ils sont comptés et listés.
4. **Rapports jamais écrasés** : nom horodaté, écriture dans un fichier temporaire puis renommage, création exclusive.
5. **Robustesse** : une erreur d'accès (dossier refusé, chemin trop long, nom illisible) est notée et le scan continue. Chemins longs Windows gérés (`\\?\`). Noms non encodables remplacés à l'affichage, jamais d'arrêt pour ça.
6. **Ctrl+C** : le rapport partiel est écrit, avec un bandeau « SCAN INTERROMPU ».

## Utilisation
- Un seul point d'entrée : `python scan.py`. Sans argument → assistant pas à pas (racine, dossier de sortie, profondeur, confirmation). Avec arguments → direct : `python scan.py E:\ --sortie rapports --profondeur 3`.
- Progression à l'écran toutes les ~2 s (fichiers, volume, dossier en cours).

## Sorties (dans `--sortie`, par défaut `rapports\` à côté de scan.py)
- `scan_AAAAMMJJ_HHMMSS.md` — rapport lisible :
  1. Résumé : racine, durée, fichiers, dossiers, volume, erreurs, liens ignorés.
  2. Catégories (photos, vidéos, audio, documents, archives, images disque/sauvegarde, programmes/système, autres) et 25 premières extensions, en nombre et volume.
  3. Volume par année de modification.
  4. Arbre jusqu'à la profondeur demandée : taille, fichiers, années, catégorie dominante ; enfants triés par taille, les petits regroupés en « … n autres ».
  5. **Sauvegardes repérées** (heuristiques ci-dessous), avec l'imbrication (« sauvegarde dans une sauvegarde »).
  6. **Arborescences probablement identiques** (même empreinte noms+tailles, contenu non vérifié), groupes maximaux seulement, triés par volume.
  7. Estimation du volume redondant (fichiers même nom + même taille).
  8. 30 plus gros fichiers.
  9. Erreurs (200 premières + total).
- `dossiers_AAAAMMJJ_HHMMSS.csv` — tous les dossiers (séparateur `;`, UTF-8 avec BOM, formules neutralisées) pour Excel.

## Heuristiques
- **Profil utilisateur** : ≥ 2 sous-dossiers parmi Desktop/Bureau, Documents/Mes documents/My Documents, Downloads/Téléchargements, Pictures/Images/Mes images, Music/Musique, Videos/Vidéos, AppData, Favorites/Favoris, Contacts, Saved Games.
- **Copie de disque système** : ≥ 2 parmi Windows, Program Files, Program Files (x86), Users, Documents and Settings, ProgramData, $Recycle.Bin, System Volume Information.
- **Outil de sauvegarde** : WindowsImageBackup, FileHistory, fichiers .tib/.tibx (Acronis), .vhd/.vhdx, .wim, .gho, .mrimg, .bkf, .iso.
- **Nom évocateur** : sauvegarde, backup, save, svg, copie, archive, ancien, old, bkp, ou une année 19xx/20xx dans le nom.
- **Empreinte d'arborescence** : hachage des (nom en minuscules, taille) des fichiers et des empreintes des sous-dossiers. Deux dossiers de même empreinte ont les mêmes noms et tailles partout. Dossiers sans fichier exclus ; seuil minimal 10 Mo.

## Relecture hostile du plan — failles trouvées et corrections
1. **Fichiers OneDrive « en ligne seulement »** : ce sont aussi des points d'analyse. Règle précisée : seuls les **dossiers** points d'analyse ne sont pas parcourus ; un fichier point d'analyse est compté normalement (on ne l'ouvre jamais de toute façon).
2. **Faux doublons** : un dossier dont une partie est illisible, ou un scan interrompu, a une empreinte incomplète. → Les dossiers « incomplets » (erreur dans leur sous-arbre) sont exclus des groupes de doublons ; en cas d'interruption, la section doublons n'est pas produite.
3. **Liens dans l'empreinte** : exclus de l'empreinte et des volumes (sinon deux copies différaient par un raccourci).
4. **`E:` sans barre** désigne le dossier courant de E: sous Windows. → Normalisé en `E:\`.
5. **Dates aberrantes** (avant 1980, après demain) : rangées dans « date aberrante » au lieu de fausser l'histogramme.
6. **Arbre illisible** sur un disque à plusieurs sauvegardes : au plus 15 enfants par dossier, le reste regroupé avec son volume.
7. **Mémoire** : l'estimation « même nom + même taille » garde un compteur par clé hachée (≈ 100 octets par fichier distinct, soit ≈ 300 Mo pour 3 millions de fichiers) ; acceptable, signalé dans le LISEZMOI.
8. **Dossiers système** (`System Volume Information`, `$RECYCLE.BIN`) : refus d'accès attendus, signalés comme tels pour ne pas inquiéter.
9. **Rapport et vie privée** : le rapport contient des noms de dossiers et de fichiers ; il reste sur le PC (le `.gitignore` en liste blanche empêche de le versionner). Aucun EXIF, aucune vignette, aucun contenu.
10. **Python** : 3.10 minimum, bibliothèque standard uniquement (rien à installer).

## Tests (pytest, arborescences fabriquées)
- Nominaux : comptes, volumes, catégories, années, arbre, CSV.
- Alternatifs : sauvegarde imbriquée, doublons d'arborescence, profil + disque système, dossier vide, racine vide, noms Unicode/accents, noms de fichier commençant par `=`.
- Erreurs : dossier illisible, lien symbolique (boucle), sortie dans la racine refusée, racine inexistante, Ctrl+C simulé, rapport jamais écrasé, aucun `open` sur la racine.

## Hors périmètre de ce cycle
Base de données, empreintes de contenu, recouvrements partiels entre sauvegardes, déplacement/copie. Prochains cycles selon ce que montrera le premier rapport.

---

# Cycle 2 — après le premier scan réel de D: (14 novembre 2026)

## Constats du premier rapport
7,1 M fichiers / 812 Go, dont ≈ 5,7 M fichiers et ≈ 200 Go de régénérable (node_modules, .angular, copie de Windows…). Défauts : `.ts` (TypeScript) classé en vidéo ; racine vue comme « copie de disque système » à cause de `$RECYCLE.BIN` + `System Volume Information` ; doublons pollués par le bruit de développement ; arbre de 130 000 lignes en profondeur 15 ; pas de comparaison entre les copies successives d'un même PC.

## Changements
1. **Catégorie « Code / développement »** (js, ts, map, json, java, class, jar, war, py, svn-base, pack…). Un `.ts` de plus de 5 Mo reste une vidéo (MPEG-TS de caméscope).
2. **Copie de disque système** : au moins 2 marqueurs **dont un fort** (Windows, Program Files, Program Files (x86), Users, Documents and Settings).
3. **Régénérable ou inutile** : chaque dossier reçoit après le scan une étiquette, de la racine vers les feuilles.
   - *Sûr* : node_modules ; caches .angular/.next/.nuxt/.parcel-cache ; target/build/dist/out/bin/obj **seulement à côté d'un fichier de projet** (pom.xml, package.json, build.gradle, *.csproj, .project…) ; __pycache__ et caches Python, venv **seulement s'il contient pyvenv.cfg** ; .gradle, .m2, .sonarlint, .npm, .yarn, .pnpm-store, .nuget ; SDK Android (`AppData\Local\Android\Sdk`, `.android\avd`) ; caches d'applications **sous un AppData** (Cache, Code Cache, GPUCache, Service Worker, INetCache, `Local\Temp`…) ; .thumbnails ; corbeilles et dossiers système de disque ; Windows, Program Files, Program Files (x86) **dans une copie de disque système**. Fichiers : pagefile.sys, hiberfil.sys, swapfile.sys, vidages .dmp.
   - *À confirmer* : .svn ; réglages d'IDE (.idea, .vscode, .vs, .metadata, .settings) ; le reste des AppData ; ProgramData d'une copie système.
   - Un enfant d'un dossier *sûr* est *sûr* ; un enfant d'un dossier *à confirmer* peut devenir *sûr*.
   - Nouvelle section du rapport (volume, fichiers, dossiers, principaux chemins par catégorie), colonne dans le CSV, volume utile dans le résumé, étiquette dans l'arbre.
4. **Le régénérable est exclu** de l'estimation de redondance, des arborescences identiques et des recouvrements.
5. **Arbre plafonné** à 2 000 lignes, avec un avis de troncature.
6. **Recouvrement entre sauvegardes** :
   - *Unités* : on part de la racine ; un dossier est un *conteneur* s'il est la racine, s'il a un nom évocateur (sauvegarde, backup…) ou s'il a au moins 2 sous-dossiers nommés par une date (2020-10-20…). Les enfants non conteneurs d'un conteneur sont des *unités* (≥ 1 Go utile, hors régénérable).
   - Pour chaque unité : volume utile distinct (couples nom+taille distincts), part présente dans **une autre** unité, et l'unité qui la recouvre le plus. Puis la liste des couples « A est contenu à x % dans B » (≥ 10 %).
   - Toujours sans lire le contenu : « présent » veut dire même nom et même taille.
7. **Mémoire** : une entrée compacte par fichier (empreinte nom+taille, taille, dossier : ≈ 20 octets), traitée après le scan ; le dictionnaire global de la v1 disparaît.

## Relecture hostile du plan
- *Faux « sûr »* : un dossier « Target », « build » ou « Cache » d'utilisateur → exigence de contexte (fichier de projet à côté, AppData au-dessus). ProgramData peut contenir des licences → *à confirmer*. `Windows.old` contient l'ancien profil utilisateur → **jamais** régénérable. `.git` = historique → jamais régénérable.
- *Double comptage* : chaque fichier compte pour l'étiquette de son dossier ; les totaux par catégorie additionnent les volumes propres des dossiers.
- *Unités imbriquées* : une unité n'est jamais découpée ; un fichier compte pour une seule unité.
- *Dates de 1985* (npm) : expliquées dans le LISEZMOI ; elles disparaissent du volume utile puisqu'elles sont dans node_modules.
- *Disque sans dossier « Sauvegardes »* : la racine reste un conteneur, ses enfants sont les unités.
- *Grand nombre d'unités* : couples limités aux 100 plus forts.
