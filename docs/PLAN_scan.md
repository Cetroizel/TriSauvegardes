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
