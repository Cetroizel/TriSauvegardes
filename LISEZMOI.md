# TriSauvegardes

Remettre de l'ordre dans les « sauvegardes de sauvegardes » : plusieurs copies d'anciens ordinateurs accumulées au fil des années sur des disques externes, parfois les unes dans les autres. But final : une seule sauvegarde, rangée comme un profil Windows (Documents, Images, Vidéos, Téléchargements…).

Le travail se fait par cycles : **scanner → lire le rapport → affiner le scan**. Ce dépôt ne contient pour l'instant que l'étape 1 : `scan.py`, l'analyse de structure (version 2.0, cycle 2). Les photos et vidéos seront aussi traitées par la photothèque (TriPhotos) ; elles restent comptées ici pour le rangement.

## Prérequis

- Python 3.10 ou plus récent. Bibliothèque standard uniquement : rien à installer.
- Pour les tests seulement : `pytest` (`python -m pip install pytest`).

## Lancer un scan

Un seul point d'entrée. Sans argument, un assistant pose les questions une par une :

```
python scan.py
```

1. le disque ou dossier à analyser (les lecteurs présents sont affichés), par ex. `E:\` ;
2. le dossier des rapports (par défaut `rapports\` à côté de `scan.py`) ;
3. la profondeur de l'arbre dans le rapport (par défaut 3) ;
4. une confirmation (`o`).

En direct, sans questions :

```
python scan.py E:\ --sortie C:\Users\...\Perso\TriSauvegardes\rapports --profondeur 3
```

Depuis un terminal bash (MSYS2, Git Bash), `\` suivi d'un espace n'est pas un séparateur : écrire `D:/` ou `'D:\'`, par exemple `python scan.py D:/ --profondeur 4`. Dans PowerShell ou l'invite de commandes, `D:\` fonctionne tel quel.

| Option | Rôle |
|---|---|
| `racine` | disque ou dossier à analyser. `E:` est compris comme `E:\` |
| `--sortie DOSSIER` | où écrire les rapports. **Refusé s'il est sur le disque analysé** |
| `--profondeur N` | nombre de niveaux de l'arbre dans le rapport (≥ 1, défaut 3). L'arbre est de toute façon plafonné à 2 000 lignes |
| `--version` | affiche la version |

La progression s'affiche toutes les 2 secondes environ. **Ctrl+C** arrête le scan : un rapport partiel est quand même écrit, marqué « SCAN INTERROMPU ».

Codes de sortie : `0` terminé, `1` refus ou erreur (rien n'a été scanné, ou les rapports n'ont pas pu être écrits), `130` interrompu (rapport partiel écrit).

## Garanties

- **Lecture seule stricte.** Le script liste les dossiers et lit la taille et la date de chaque fichier (`os.scandir` + `stat`). Il n'ouvre **aucun** fichier du disque : ni contenu, ni EXIF, ni vignette, ni empreinte de contenu. Un test automatique le vérifie en interdisant toute ouverture sous la racine.
- **Rien n'est créé ni modifié sur le disque analysé.** Le dossier de sortie est refusé s'il se trouve dessous (liens et jonctions résolus, casse ignorée). Seule réserve, hors de notre contrôle : si le réglage Windows « date de dernier accès » est actif (il est désactivé par défaut), Windows peut mettre à jour cette date sur les dossiers parcourus. Aucun contenu ni aucune date de modification ne change.
- **Liens non suivis.** Liens symboliques, jonctions et points de montage ne sont pas parcourus (pas de boucle, pas de double comptage) ; ils sont comptés et listés. Les dossiers OneDrive « en ligne seulement » sont parcourus sans rien télécharger ; un point d'analyse de type inconnu n'est pas suivi.
- **Rapports jamais écrasés.** Noms horodatés ; si le nom existe déjà, un suffixe `_1`, `_2`… est ajouté. Écriture dans un fichier `.partiel` renommé à la fin : jamais de rapport à moitié écrit.
- **Le scan ne s'arrête pas sur une erreur.** Dossier refusé, chemin trop long, fichier disparu : l'erreur est notée et le scan continue. Les chemins de plus de 260 caractères sont gérés (préfixe `\\?\`). Les noms contenant des caractères invalides sont écrits sous une forme lisible (`\udcxx`).

## Ce que produit le scan

Deux fichiers dans le dossier de sortie, avec la date et l'heure du scan dans le nom :

### `scan_AAAAMMJJ_HHMMSS.md` — le rapport

1. **Résumé** : fichiers, dossiers, volume, période, liens, erreurs, volume régénérable (sûr / à confirmer), **volume utile**, estimation du volume redondant.
2. **Types de fichiers** : par catégorie (Photos, Vidéos, Audio, Documents, Archives, Images disque / sauvegardes, Code / développement, Programmes / système, Autres) et les 25 premières extensions, en nombre et en volume. Un `.ts` est du TypeScript (Code), sauf au-delà de 5 Mo où c'est une vidéo MPEG-TS.
3. **Volume par année** de modification, tous fichiers confondus. Les dates avant 1980 ou après l'an prochain sont regroupées en « date aberrante ». Un gros pic en 1985 vient de npm, qui date tous ses paquets du 26 octobre 1985 : ce sont des `node_modules`, pas des fichiers de 1985.
4. **Arborescence** jusqu'à la profondeur choisie : pour chaque dossier, volume, nombre de fichiers, période et catégorie dominante. Au plus 15 sous-dossiers par niveau (les plus gros), le reste regroupé en « … n autres dossiers ». Au plus 2 000 lignes (avis « Arbre tronqué » au-delà). `[incomplet]` signale un dossier dont une partie n'a pas pu être lue ; `[régénérable]` et `[à confirmer]` marquent le premier dossier d'un ensemble régénérable (section 5).
5. **Régénérable ou inutile** : volume, fichiers et nombre de dossiers par catégorie, puis les 5 principaux dossiers de chaque catégorie. Rien n'est supprimé par le script. Règles (noms sans tenir compte de la casse) :

   | Catégorie | Niveau | Règle |
   |---|---|---|
   | Dépendances JS | sûr | `node_modules`, `bower_components` |
   | Caches de build web | sûr | `.angular`, `.next`, `.nuxt`, `.parcel-cache`, `.svelte-kit` |
   | Sorties de compilation | sûr | `target`, `build`, `dist`, `out`, `bin`, `obj` **seulement si le dossier parent contient un fichier de projet** (`pom.xml`, `package.json`, `build.gradle(.kts)`, `settings.gradle`, `angular.json`, `build.xml`, `.project`, `.classpath`, `Makefile`, `CMakeLists.txt`, `setup.py`, `pyproject.toml`, `Cargo.toml`, `go.mod`, `composer.json`, ou un `.csproj`/`.sln`/`.vbproj`/`.vcxproj`/`.fsproj`) |
   | Python | sûr | `__pycache__`, `.pytest_cache`, `.mypy_cache`, `.tox`, `.ruff_cache` ; `venv`, `.venv`, `env` **seulement s'ils contiennent `pyvenv.cfg`** |
   | Caches d'outils de dev | sûr | `.gradle`, `.m2`, `.sonarlint`, `.npm`, `.yarn`, `.pnpm-store`, `.nuget`, `npm-cache` |
   | SDK Android et émulateurs | sûr | `…\Local\Android\Sdk`, `.android\avd` |
   | Caches d'applications | sûr | **sous un dossier `AppData`** : `Cache`, `Cache2`, `Code Cache`, `GPUCache`, `Service Worker`, `CacheStorage`, `INetCache`, `Temporary Internet Files`, `ShaderCache`, `D3DSCache`, `Crashpad`, `CrashDumps`, `GrShaderCache`, `DawnCache`, et `Local\Temp` |
   | Vignettes | sûr | `.thumbnails` |
   | Corbeilles et dossiers système de disque | sûr | `$RECYCLE.BIN`, `RECYCLER`, `System Volume Information`, `FOUND.000` |
   | Windows et programmes d'une copie système | sûr | `Windows`, `Program Files`, `Program Files (x86)` **dans un dossier repéré comme copie de disque système** |
   | Fichiers système | sûr | fichiers `pagefile.sys`, `hiberfil.sys`, `swapfile.sys` et vidages `.dmp`, où qu'ils soient |
   | Métadonnées SVN | à confirmer | `.svn` (copies de référence de SVN ; les fichiers de travail restent à côté) |
   | Réglages d'IDE | à confirmer | `.idea`, `.vscode`, `.vs`, `.metadata`, `.settings` |
   | Reste des AppData | à confirmer | `AppData` (hors parties « sûres » ci-dessus) |
   | ProgramData d'une copie système | à confirmer | `ProgramData` dans une copie de disque système (peut contenir des licences) |

   Héritage : tout ce qui est sous un dossier *sûr* est *sûr* ; sous un dossier *à confirmer*, un sous-dossier peut devenir *sûr* (par ex. un cache dans AppData). **Jamais régénérables**, quel que soit le dossier au-dessus : `.git` (historique des projets) et `Windows.old` (contient l'ancien profil utilisateur). Chaque fichier compte pour l'étiquette de son propre dossier : pas de double comptage.
6. **Sauvegardes repérées**, avec la colonne « Dans » qui montre l'imbrication (sauvegarde dans une sauvegarde). Indices utilisés :
   - *Profil utilisateur* : au moins 2 sous-dossiers typiques (Bureau/Desktop, Documents/Mes documents, Téléchargements/Downloads, Images/Pictures, Musique/Music, Vidéos/Videos, AppData, Favoris, Contacts, Saved Games, NTUSER.DAT) ;
   - *Copie de disque système* : au moins 2 parmi Windows, Program Files, Program Files (x86), Users, Documents and Settings, ProgramData, $Recycle.Bin, System Volume Information, pagefile.sys, hiberfil.sys, boot.ini, bootmgr, **dont au moins un parmi les 5 premiers** (une racine de disque avec seulement sa corbeille et `System Volume Information` n'est pas une copie système) ;
   - *Image système Windows* (`WindowsImageBackup`), *Historique des fichiers Windows* (`FileHistory`) ;
   - *Nom évocateur* : sauvegarde, backup, save, svg, copie, archive, ancien, old, bkp, bak (mots entiers pour les mots courts), dossiers de plus de 10 Mo ;
   - *Année dans le nom* (1980–2049) : seulement aux deux premiers niveaux, dossiers de plus de 10 Mo (plus bas, ce sont souvent des dossiers de photos).
   
   Puis la liste des fichiers d'image disque ou de logiciel de sauvegarde (`.tib`, `.tibx`, `.vhd`, `.vhdx`, `.wim`, `.gho`, `.mrimg`, `.bkf`, `.iso`), les 100 plus gros.
7. **Recouvrement entre sauvegardes**. Les *unités* sont les sauvegardes du disque, trouvées ainsi : on part de la racine ; un dossier est un *conteneur* s'il est la racine, s'il a un nom évocateur (voir ci-dessus) ou s'il a au moins 2 sous-dossiers nommés par une date (`2020-10-20`, `2023_04`, `202304`…) ; les sous-dossiers d'un conteneur qui ne sont pas eux-mêmes des conteneurs, ni régénérables, sont des unités. Par exemple `Sauvegardes\PC Travail\2020-10-20` et `…\2022-09-26` sont deux unités. Pour chaque unité (≥ 1 Go affichées) : volume utile **distinct** (chaque couple nom + taille compté une fois, hors régénérable), nombre de fichiers distincts, part présente dans **une autre** unité (un doublon à l'intérieur d'une même unité ne compte pas), et l'unité qui la recouvre le plus. Puis les couples d'unités dont l'une est recouverte à au moins 10 % par l'autre, l'une des deux faisant au moins 1 Go (100 couples au plus), avec le volume commun et le pourcentage de chacune. « Présent » veut dire même nom et même taille : **le contenu n'est pas comparé**. Un fichier présent dans plus de 50 unités (`desktop.ini`, `Thumbs.db`…) compte dans « présent ailleurs » mais pas dans les couples. Non calculé si le scan a été interrompu.
8. **Arborescences probablement identiques** : dossiers qui ont exactement les mêmes noms (casse ignorée) et les mêmes tailles de fichiers à tous les niveaux. **Le contenu n'est pas comparé.** Seuls les dossiers complets (aucune erreur de lecture dessous), non vides, de plus de 10 Mo et non régénérables sont pris en compte. Quand deux dossiers sont identiques, leurs sous-dossiers le sont aussi : seul le niveau le plus haut est montré. 50 groupes au plus, triés par volume en trop. Non calculé si le scan a été interrompu.
9. **Les 30 plus gros fichiers.**
10. **Erreurs et liens** : nombre par type, les 200 premières en détail, puis les liens non suivis. Les refus sur `System Volume Information`, `$RECYCLE.BIN`… sont normaux et classés « Dossier système (refus attendu) ».

L'**estimation du volume redondant** (résumé) compte, pour chaque couple (nom en minuscules, taille) vu plusieurs fois, les exemplaires en trop. C'est une indication, pas une preuve : deux fichiers peuvent avoir même nom et même taille sans être identiques. Les fichiers vides et le régénérable (sûr ou à confirmer) sont ignorés.

### `dossiers_AAAAMMJJ_HHMMSS.csv` — tous les dossiers, pour Excel

Séparateur `;`, encodage UTF-8 avec BOM (Excel l'ouvre directement). Colonnes : chemin relatif, profondeur, fichiers et octets du dossier seul, fichiers et octets avec les sous-dossiers, nombre de sous-dossiers, première et dernière année, catégorie dominante, incomplet, régénérable (« sûr : catégorie », « à confirmer : catégorie » ou vide). Un chemin qui commence par `=`, `+`, `-` ou `@` est préfixé d'une apostrophe pour qu'Excel ne l'exécute pas comme une formule.

## Confidentialité

Les rapports contiennent des **noms de dossiers et de fichiers** (jamais de contenu, d'EXIF ni de position GPS). Ils restent sur le PC : le `.gitignore` fonctionne en liste blanche et ne laisse versionner que le code et la doc. Pour demander de l'aide, coller les sections chiffrées du rapport (1 à 8) suffit en général.

## Limites connues (prochains cycles)

- Aucune empreinte de contenu : « identique » ou « présent ailleurs » veut dire « même nom et même taille ».
- Un fichier renommé entre deux sauvegardes n'est pas reconnu comme présent ailleurs.
- Un disque avec des milliers d'unités (par exemple des centaines de dossiers datés sous un même conteneur) rend la liste des couples longue et l'analyse plus lente.
- Mémoire : une entrée d'environ 20 octets par fichier pendant le scan, puis, pour l'analyse, environ 100 octets par couple (nom, taille) utile distinct. Pour 7 millions de fichiers dont 1,5 million utiles : quelques centaines de Mo.
- Les indices de sauvegarde, d'unité et de régénérable sont des heuristiques : à confirmer à la lecture du rapport.
- Ctrl+C pendant l'analyse qui suit le parcours : le rapport est écrit sans le recouvrement ni les arborescences identiques, marqué « SCAN INTERROMPU ».

## Tests

```
python -m pytest -q
```

Les tests fabriquent des arborescences dans un dossier temporaire. Ils couvrent les cas nominaux (comptes, volumes, catégories, années, arbre, CSV, régénérable, unités et recouvrement), alternatifs (sauvegardes imbriquées, profils, copies système, racine avec seulement sa corbeille, arborescences identiques, casse, noms Unicode ou invalides, dates aberrantes, points d'analyse Windows simulés, `.ts` TypeScript ou vidéo, faux amis « Target », « build », « Cache », « venv » hors contexte, `.git` et `Windows.old` jamais régénérables, doublon interne à une unité, arbre tronqué) et d'erreur (dossier illisible, erreur en cours de lecture, liens et boucles, sortie dans la racine, racine absente, Ctrl+C pendant le parcours ou l'analyse, échec d'écriture, rapports jamais écrasés, aucune ouverture de fichier sous la racine, aucun changement sur le disque). Quelques tests sont propres à Linux ou à Windows et sont ignorés sur l'autre système.

## Contenu du dépôt

| Fichier | Rôle |
|---|---|
| `scan.py` | le scan (point d'entrée unique) |
| `tests/test_scan.py` | tests automatisés |
| `docs/PLAN_scan.md` | plan de la v1 et sa relecture hostile |
| `LISEZMOI.md` | ce document |
| `.gitignore` | liste blanche : seuls le code et la doc sont versionnés |
