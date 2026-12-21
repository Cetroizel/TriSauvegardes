# TriSauvegardes

Remettre de l'ordre dans les « sauvegardes de sauvegardes » : plusieurs copies d'anciens ordinateurs accumulées au fil des années sur des disques externes, parfois les unes dans les autres. But final : une seule sauvegarde, rangée comme un profil Windows (Documents, Images, Vidéos, Téléchargements…).

Le travail se fait par cycles. Étapes disponibles :

1. **Analyser** (`scan.py`, v2.4) : structure, régénérable, recouvrement entre sauvegardes, et inventaire de tous les fichiers (cycle 5a). Depuis le cycle 5b, les jeux retirés sont du régénérable « sûr » (non copiés). Lecture seule.
2. **Préparer le plan de rangement** (`plan.py`, v1.6, cycles 3, 4a, 4b, 5a et 5b) : où irait chaque fichier dans une seule sauvegarde rangée comme un profil Windows. Lecture seule : **rien n'est copié, déplacé ni supprimé.**
3. **Copier selon le plan, et le prouver** (`copie.py`, v1.2, cycles 4b, 4d et 5b) : contrôle à blanc, copie vérifiée vers un autre disque, vérification relue, comparaison de deux copies ; depuis le cycle 5b, plusieurs plans (un par disque) dans une même destination, grâce à un assemblage. La source n'est **qu'ouverte en lecture** ; seule la destination est écrite. Voir « La copie vérifiée ».
4. **Comparer deux disques** (`comparer.py`, v1.1, cycles 5a et 5b) : à partir des inventaires de deux scans, ce qui est présent sur l'un et absent de l'autre, par nature et par sauvegarde, et le volume estimé de la structure finale. **Ne lit aucun disque.** Voir « Comparer deux disques ».
5. **Assembler les plans de plusieurs disques** (`assembler.py`, v1.0, cycle 5b) : vérifie que les plans de plusieurs disques (le disque de 1 To et le MyBook) peuvent être copiés dans **une seule** destination sans se marcher dessus. **Ne lit aucun disque** : seulement les plans. Voir « Assembler plusieurs plans ».

Le ménage du disque d'origine viendra au cycle 4c. Règle intraitable du projet : **aucune perte définitive d'un document d'origine, aucune régression**. Les photos et vidéos seront aussi traitées par la photothèque (TriPhotos) ; elles sont incluses ici pour le rangement.

## Point d'entrée unique

```
python trisauvegardes.py               # assistant : 1. Analyser, 2. Plan de rangement, 3. Squelette de règles,
                                       #   4. Contrôler avant copie, 5. Copier, 6. Vérifier,
                                       #   7. Comparer deux disques, 8. Assembler des plans, q. Quitter
python trisauvegardes.py scan …        # mêmes options que scan.py
python trisauvegardes.py plan …        # mêmes options que plan.py
python trisauvegardes.py controler …   # = copie.py controler …
python trisauvegardes.py copier …      # = copie.py copier …
python trisauvegardes.py verifier …    # = copie.py verifier …
python trisauvegardes.py comparer …    # = comparer.py …
python trisauvegardes.py assembler …   # = assembler.py …
```

`scan.py`, `plan.py`, `copie.py`, `comparer.py` et `assembler.py` restent lançables directement, avec les mêmes options.

### Journal de chaque commande
Chaque commande lancée en ligne de commande (`trisauvegardes.py`, `scan.py`, `plan.py`, `copie.py`, `comparer.py`, `assembler.py`) écrit un journal dans `journaux\` à côté de l'outil, nommé `AAAA-MM-JJ_HHMMSS_<commande>.log` (`journal_cmd.py`). Il contient la commande et la version de Python, **les réponses données aux assistants** (`[saisie] invite → réponse`), la copie horodatée de l'écran (les lignes de progression, marquées comme telles par les outils, n'y figurent qu'à leur dernier état, avec un point d'étape par minute ; toutes les autres lignes, listes d'erreurs comprises, sont gardées), les incidents notés par la copie (échecs de lecture, collisions, mises à l'écart, arrêts, avec leur trace), l'issue (« terminé (code N) », « INTERROMPU (Ctrl+C) », « ERREUR INATTENDUE ») et, pour toute erreur inattendue, **la trace Python complète**. À l'écran, seulement la cause et « Détail dans le journal : … ».

- **Lecture seule du disque analysé** : rien n'est écrit tant que ce n'est pas tranché, et le journal est **désactivé** (« Aucun journal : … ») si `journaux\` se trouve sous un chemin donné sur la ligne de commande, sous la racine analysée ou la source de la copie, ou sous un dossier répondu à un assistant. Dans ce cas, une erreur inattendue affiche sa trace complète à l'écran.
- **Le journal ne fait jamais échouer une commande** : à la moindre erreur d'écriture (disque plein…), il se désactive et la commande continue.
- Les 200 derniers journaux sont gardés : seuls les fichiers de `journaux\` nommés comme un journal sont supprimés, rien d'autre.
- Les journaux contiennent des noms de fichiers : ils restent sur le PC (non versionnés). Pour un souci : coller le journal de la commande.

## Prérequis

- Python 3.10 ou plus récent. Bibliothèque standard uniquement : rien à installer.
- Pour les tests seulement : `pytest` (`python -m pip install pytest`).

## Lancer un scan

Sans argument, un assistant pose les questions une par une :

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

La progression s'affiche toutes les 2 secondes environ. **Ctrl+C** arrête le scan : un rapport partiel est quand même écrit, marqué « SCAN INTERROMPU ». Depuis la v2.3, le premier Ctrl+C attend la fin du fichier en cours (une fraction de seconde), pour que l'inventaire ne contienne jamais une ligne coupée ; un **deuxième Ctrl+C** arrête tout de suite (l'inventaire peut alors être refusé, le rapport reste écrit).

Codes de sortie : `0` terminé, `1` refus ou erreur (rien n'a été scanné, ou les rapports n'ont pas pu être écrits, ou l'inventaire n'a pas pu être écrit — le rapport et le tableau des dossiers, écrits avant, restent bons), `130` interrompu (rapport partiel écrit).

## Garanties

Ces garanties sont celles du **scan** et du **plan**. Celles de la copie, qui lit le contenu des fichiers (en local seulement) et écrit sur le disque de destination, sont dans « La copie vérifiée ».

- **Lecture seule stricte.** Le script liste les dossiers et lit la taille et la date de chaque fichier (`os.scandir` + `stat`). Il n'ouvre **aucun** fichier du disque : ni contenu, ni EXIF, ni vignette, ni empreinte de contenu. Un test automatique le vérifie en interdisant toute ouverture sous la racine.
- **Rien n'est créé ni modifié sur le disque analysé.** Le dossier de sortie est refusé s'il se trouve dessous (liens et jonctions résolus, casse ignorée). L'inventaire et son fichier temporaire (`fichiers_<n>_<n>.brut.partiel`, effacé à la fin, même en cas d'erreur ou de Ctrl+C) vont dans ce dossier de sortie, sur le PC. Seule réserve, hors de notre contrôle : si le réglage Windows « date de dernier accès » est actif (il est désactivé par défaut), Windows peut mettre à jour cette date sur les dossiers parcourus. Aucun contenu ni aucune date de modification ne change.
- **Liens non suivis.** Liens symboliques, jonctions et points de montage ne sont pas parcourus (pas de boucle, pas de double comptage) ; ils sont comptés et listés. Les dossiers OneDrive « en ligne seulement » sont parcourus sans rien télécharger ; un point d'analyse de type inconnu n'est pas suivi.
- **Rapports jamais écrasés.** Noms horodatés ; si le nom existe déjà, un suffixe `_1`, `_2`… est ajouté. Écriture dans un fichier `.partiel` renommé à la fin : jamais de rapport à moitié écrit.
- **Le scan ne s'arrête pas sur une erreur.** Dossier refusé, chemin trop long, fichier disparu : l'erreur est notée et le scan continue. Les chemins de plus de 260 caractères sont gérés (préfixe `\\?\`). Les noms contenant des caractères invalides sont écrits sous une forme lisible (`\udcxx`).

## Ce que produit le scan

Trois fichiers dans le dossier de sortie, avec la date et l'heure du scan dans le nom : le rapport, le tableau des dossiers et l'inventaire de tous les fichiers.

### `scan_AAAAMMJJ_HHMMSS.md` — le rapport

1. **Résumé** : fichiers, dossiers, volume, période, liens, erreurs, volume régénérable (sûr / à confirmer), **volume utile**, estimation du volume redondant.
2. **Types de fichiers** : par catégorie (Photos, Vidéos, Audio, Documents, Archives, Images disque / sauvegardes, Code / développement, Programmes / système, Autres) et les 25 premières extensions, en nombre et en volume. Un `.ts` est du TypeScript (Code), sauf au-delà de 5 Mo où c'est une vidéo MPEG-TS.
3. **Volume par année** de modification, tous fichiers confondus. Les dates avant 1980 ou après l'an prochain sont regroupées en « date aberrante ». Un gros pic en 1985 vient de npm, qui date tous ses paquets du 26 octobre 1985 : ce sont des `node_modules`, pas des fichiers de 1985.
4. **Arborescence** jusqu'à la profondeur choisie : pour chaque dossier, volume, nombre de fichiers, période et catégorie dominante. Au plus 15 sous-dossiers par niveau (les plus gros), le reste regroupé en « … n autres dossiers ». Au plus 2 000 lignes (avis « Arbre tronqué » au-delà). `[incomplet]` signale un dossier qui n'a pas pu être lu entièrement lui-même, `[incomplet : sous-dossier]` un dossier qui n'est incomplet qu'à cause d'un de ses sous-dossiers ; `[régénérable]` et `[à confirmer]` marquent le premier dossier d'un ensemble régénérable (section 5).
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
   | Jeux installés (cycle 5a ; « sûr » depuis scan 2.4) | sûr | `SteamLibrary`, `steamapps`, `Battle.net`, `Riot Games`, `League of Legends`, `GalaxyClient`, `Total_War_Arena`, `osu!`, `Ubisoft Game Launcher`, `EDLaunch`, `Paradox Interactive` ; `Steam` **seulement s'il contient `steamapps`** ; `Frontier` **seulement s'il contient `EDLaunch` ou `Elite Dangerous…`** (noms trop banals seuls). Décisions du 18-19/11 et du 21/12 : ces jeux se réinstallent, ils ne sont **pas copiés** (jusqu'à scan 2.3, ils étaient « à confirmer », donc copiés). Les jeux gardés (`jeuGameJam2017`, `Jeux GameCube`, `cdimages`, `PlayStation`, `Pokémon Gemme`, `Pokemon prism`, `BeebEm`, `PeterPan`, `Jurassic Park Operation Genesis`, `GarryTopper`, et, décision du 21/12, `Lichdom - Battlemage`, `THQ\Dawn of War - Soulstorm`, `Infestation Survivor Stories`) ne sont jamais étiquetés ; installés **sous** un jeu retiré (par exemple dans `SteamLibrary\steamapps\common\`), ils en sortent comme une île et restent copiés |
   | Données de joueur sous un jeu installé (cycle 5b) | à confirmer | sous un jeu retiré, les dossiers `userdata`, `Screenshots`, `screenshot`, `Replays`, `Saves`, `save`, `SaveGames`, `Save Games`, `Saved Games` : sauvegardes, captures et replays ne se réinstallent pas. Ils sortent du « sûr » de leur jeu (comme une île) et **restent copiés**. Exception : sous une copie de disque système (`Program Files…`), tout reste « sûr », comme avant |

   Héritage : tout ce qui est sous un dossier *sûr* est *sûr* (sauf les données de joueur sous un jeu retiré, ci-dessus) ; sous un dossier *à confirmer*, un sous-dossier peut devenir *sûr* (par ex. un cache dans AppData). **Jamais régénérables**, quel que soit le dossier au-dessus : `.git` (historique des projets) et `Windows.old` (contient l'ancien profil utilisateur). Chaque fichier compte pour l'étiquette de son propre dossier : pas de double comptage.
6. **Sauvegardes repérées**, avec la colonne « Dans » qui montre l'imbrication (sauvegarde dans une sauvegarde). Indices utilisés :
   - *Profil utilisateur* : au moins 2 entrées typiques parmi Bureau/Desktop, Documents/Mes documents/My Documents, Téléchargements/Downloads, Images/Pictures/Mes images/My Pictures, Musique/Music/Ma musique/My Music, Vidéos/Videos/Mes vidéos/My Videos, AppData, Favoris/Favorites, Contacts, Saved Games, et le fichier NTUSER.DAT (un lien ou un dossier de ce nom ne compte pas) ;
   - *Copie de disque système* : au moins 2 parmi Windows, Program Files, Program Files (x86), Users, Documents and Settings, ProgramData, $Recycle.Bin, System Volume Information, pagefile.sys, hiberfil.sys, boot.ini, bootmgr, **dont au moins un parmi les 5 premiers** (une racine de disque avec seulement sa corbeille et `System Volume Information` n'est pas une copie système) ;
   - *Image système Windows* (`WindowsImageBackup`), *Historique des fichiers Windows* (`FileHistory`) ;
   - *Nom évocateur* : sauvegarde, backup, save, svg, copie, archive, ancien, old, bkp, bak (mots entiers pour les mots courts), dossiers de plus de 10 Mo ;
   - *Année dans le nom* (1980–2049) : seulement aux deux premiers niveaux, dossiers de plus de 10 Mo (plus bas, ce sont souvent des dossiers de photos).
   
   Puis la liste des fichiers d'image disque ou de logiciel de sauvegarde (`.tib`, `.tibx`, `.vhd`, `.vhdx`, `.wim`, `.gho`, `.mrimg`, `.bkf`, `.iso`), les 100 plus gros.
7. **Recouvrement entre sauvegardes**. Les *unités* sont les sauvegardes du disque, trouvées ainsi : on part de la racine ; un dossier est un *conteneur* s'il est la racine, ou bien, **s'il n'est pas un profil prouvé** (profil strict, voir le plan de rangement, qui contient le fichier `NTUSER.DAT` ou un dossier `AppData` ; des copies « Bureau », « Documents », « Images » posées en vrac dans `Sauvegardes\` ne lui retirent donc pas son rôle de conteneur), s'il a un nom évocateur (voir ci-dessus), au moins 2 sous-dossiers nommés par une date (`2020-10-20`, `2023_04`, `202304`…), **depuis le cycle 5a** s'il s'appelle `Trié`, `Trie`, `À trier` ou `A trier` (casse et accents ignorés, nom exact), si son nom finit par `.swstor` (sauvegarde WD SmartWare), ou s'il contient lui-même un `Trié` ou un `A trier` (racine d'un rangement fait à la main, par exemple `WD SmartWare.swstor\<nom du PC>`) ; les sous-dossiers d'un conteneur qui ne sont pas eux-mêmes des conteneurs, ni régénérables, sont des unités. Par exemple `Sauvegardes\PC Travail\2020-10-20` et `…\2022-09-26` sont deux unités. Pour chaque unité (≥ 1 Go affichées) : volume utile **distinct** (chaque couple nom + taille compté une fois, hors régénérable), nombre de fichiers distincts, part présente dans **une autre** unité (un doublon à l'intérieur d'une même unité ne compte pas), et l'unité qui la recouvre le plus (« — » si le pourcentage arrondi est inférieur à 1 %). Puis les couples d'unités dont l'une est recouverte à au moins 10 % par l'autre, l'une des deux faisant au moins 1 Go (100 couples au plus), avec le volume commun et le pourcentage de chacune. « Présent » veut dire même nom et même taille : **le contenu n'est pas comparé**. Un fichier présent dans plus de 50 unités (`desktop.ini`, `Thumbs.db`…) compte dans « présent ailleurs » mais pas dans les couples. Non calculé si le scan a été interrompu.
8. **Arborescences probablement identiques** : dossiers qui ont exactement les mêmes noms (casse ignorée) et les mêmes tailles de fichiers à tous les niveaux. **Le contenu n'est pas comparé.** Seuls les dossiers complets (aucune erreur de lecture dessous), non vides, non régénérables et de plus de 10 Mo **utiles** sont pris en compte. Le seuil, le tri et le volume « en trop » se calculent sur le volume utile (hors dossiers régénérables et fichiers système), le plus petit des membres du groupe par prudence ; la part régénérable est indiquée à part (« dont … régénérable non compté ») et le nombre de fichiers l'inclut (« régénérable compris »). Quand deux dossiers sont identiques, leurs sous-dossiers le sont aussi : seul le niveau le plus haut est montré. 50 groupes au plus, triés par volume en trop. Non calculé si le scan a été interrompu.
9. **Les 30 plus gros fichiers.**
10. **Erreurs et liens** : nombre par type, les 200 premières en détail, puis les liens non suivis. Les refus sur `System Volume Information`, `$RECYCLE.BIN`… sont normaux et classés « Dossier système (refus attendu) ».

L'**estimation du volume redondant** (résumé) compte, pour chaque couple (nom en minuscules, taille) vu plusieurs fois, les exemplaires en trop. C'est une indication, pas une preuve : deux fichiers peuvent avoir même nom et même taille sans être identiques. Les fichiers vides et le régénérable (sûr ou à confirmer) sont ignorés.

### `dossiers_AAAAMMJJ_HHMMSS.csv` — tous les dossiers, pour Excel

Séparateur `;`, encodage UTF-8 avec BOM (Excel l'ouvre directement). Colonnes : chemin relatif, profondeur, fichiers et octets du dossier seul, fichiers et octets avec les sous-dossiers, nombre de sous-dossiers, première et dernière année, catégorie dominante, incomplet (`oui` : le dossier lui-même n'a pas pu être lu entièrement ; `hérité` : il n'est incomplet qu'à cause d'un sous-dossier ; vide : complet), régénérable (« sûr : catégorie », « à confirmer : catégorie » ou vide). Un chemin qui commence par `=`, `+`, `-` ou `@` est préfixé d'une apostrophe pour qu'Excel ne l'exécute pas comme une formule.

### `fichiers_AAAAMMJJ_HHMMSS.csv.gz` — l'inventaire de tous les fichiers (cycle 5a)

Une ligne par fichier du disque, pour `comparer.py` et les cycles suivants. **Fichier machine** : compressé (gzip), UTF-8 sans BOM, séparateur `;`, guillemets CSV standard (un nom qui contient `;`, des guillemets ou un retour à la ligne reste intact). Les noms ne sont **pas** neutralisés pour Excel, pour ne pas les fausser. Environ 21 Mo pour 1,6 million de fichiers, 84 Mo pour 6,7 millions.

| Colonne | Contenu |
|---|---|
| Dossier | chemin du dossier relatif à la racine, séparateur `\` (vide pour la racine) |
| Nom | nom du fichier (forme lisible si caractères invalides) |
| Taille | octets |
| Modifié (ns) | date de modification en nanosecondes |
| Catégorie | catégorie du rapport (Photos, Vidéos…) |
| Régénérable | `sûr : <catégorie>`, `à confirmer : <catégorie>` ou vide ; un fichier système isolé (pagefile, `.dmp`) vaut `sûr : Fichiers système…` |
| Unité | chemin relatif de l'unité (section 7) qui contient le fichier, ou vide |

Dernière ligne, **ligne de contrôle** : `# FIN DE L'INVENTAIRE;FIN;<fichiers>;<octets>;<JSON>;<statut>;`. Le JSON donne le format (1), la version du scan, la racine, l'heure du début du scan, l'identité stable du disque (numéro de série, système de fichiers, chemin dans le volume, séparateur), le nombre et la liste (200 au plus) des dossiers illisibles, et le nombre de refus attendus (`System Volume Information`, `$RECYCLE.BIN`…). Statut : `COMPLET`, `AVEC ERREURS (n dossiers illisibles)` (les refus attendus ne comptent pas) ou `INTERROMPU` (nom suffixé `_PARTIEL`, colonne Unité vide). Les fichiers vides sont inventoriés.

Fabrication : pendant le parcours, une ligne brute par fichier est écrite dans un temporaire compressé du dossier de sortie ; après l'analyse, ce temporaire est relu pour écrire l'inventaire avec les étiquettes et les unités, puis effacé. Le nombre de lignes et le volume sont recomptés : un inventaire incohérent n'est jamais écrit. Mémoire : rien de plus que le scan.

Pour regarder un inventaire dans Excel, le décompresser d'abord (7-Zip) ; prudence avec les noms qui commencent par `=`.

## Le plan de rangement (`plan.py`)

```
python plan.py                                   # assistant
python plan.py E:\ [--sortie DOSSIER] [--avec-regenerable] [--exceptions FICHIER] [--regles FICHIER]
python plan.py E:\ --squelette [--sortie DOSSIER] [--profondeur N]
```

| Option | Rôle |
|---|---|
| `racine` | disque ou dossier de sauvegardes (`E:` compris comme `E:\` ; depuis bash, écrire `E:/`) |
| `--sortie DOSSIER` | où écrire le plan (défaut `rapports\` à côté du script). **Refusé s'il est sur le disque analysé** |
| `--avec-regenerable` | planifie aussi le régénérable « sûr » dans `Régénérable\` (par défaut il n'est pas planifié) |
| `--exceptions FICHIER` | fichier texte (UTF-8) : un chemin de dossier illisible accepté par ligne, relatif à la racine ; lignes vides et commençant par `#` ignorées ; seule la fin de ligne est retirée (un espace final compte) ; casse, forme Unicode et sens des barres (`\` ou `/`) indifférents. **Refusé s'il est sur le disque analysé** |
| `--regles FICHIER` | fichier CSV de **règles de rangement** (voir « Les règles de rangement »). **Refusé s'il est sur le disque analysé** |
| `--squelette` | n'écrit qu'un **squelette de règles** à remplir (passage 1 seul, aucun plan). Ne se combine pas avec `--regles`, `--exceptions` ni `--avec-regenerable` |
| `--profondeur N` | squelette : profondeur listée sous chaque unité (défaut 5, 0 accepté) ; sans effet sans `--squelette` |

L'assistant pose les mêmes questions (racine, sortie, régénérable, exceptions, fichier de règles), puis rappelle que **le disque est lu deux fois** (durée ≈ 2 × celle du scan).

Codes de sortie : `0` plan complet (ou complet avec réserves), `1` refus ou erreur (aucun plan), `2` plan écrit mais **INCOMPLET**, `130` interrompu (passage 1 : aucun plan ; passage 2 : plan INCOMPLET). Avec `--squelette` : `0` squelette écrit, `1` refus ou erreur, `130` interrompu.

Sans argument, l'assistant pose les questions. Une option donnée **sans** le disque à planifier est refusée (code 1), sauf `--squelette` seul, qui lance l'assistant du squelette.

### Fonctionnement
1. **Passage 1** : le scan de `scan.py` (dossiers, étiquettes régénérables, unités). **S'il est interrompu, aucun plan n'est produit.**
2. **Passage 2** : tous les dossiers sont relus, entrées triées par nom (deux plans du même disque sont identiques). Pour chaque dossier, les sous-dossiers, le nombre de fichiers et leur volume doivent être ceux du passage 1 ; **tout écart rend le plan INCOMPLET**. Le plan est écrit au fil de l'eau (rien n'est gardé en mémoire fichier par fichier, sauf une empreinte de 8 octets par cible pour détecter les collisions).
3. **Contrôle final** : le nombre de fichiers et le volume du plan doivent être exactement ceux du scan, sinon INCOMPLET.

### Où va chaque fichier
**Cible = `<Type>\<Origine>\<chemin relatif à l'ancre>`**, où `<Type>` est l'un de : `Bureau`, `Documents`, `Images`, `Vidéos`, `Musique`, `Téléchargements`, `Projets`, `Logiciels`, `Images disque`, `Divers`, `À confirmer` (et `Régénérable` avec l'option). Le chemin sous l'ancre est **conservé tel quel**, nom des dossiers standard compris (`Images\PC Travail - 2023-04-27 - moi\Pictures\Vacances\p.jpg`) : deux fichiers d'une même ancre ne peuvent pas se rencontrer. La cible est un chemin Windows (séparateur `\`), relatif : l'emplacement réel de la future sauvegarde sera choisi au cycle de copie.

- **Unités** : celles du scan (section 7 du rapport).
- **Profil strict** (pour le rangement) : dossier qui contient le fichier `NTUSER.DAT` ou un dossier `AppData`, ou au moins 3 dossiers standard de rôles différents (Bureau/Desktop, Documents/Mes documents/My Documents, Téléchargements/Downloads, Images/Pictures/Mes images/My Pictures, Musique/Music/Ma musique/My Music, Vidéos/Videos/Mes vidéos/My Videos) ; sans fichier de projet à sa racine ; dont le nom n'est pas lui-même un nom de dossier standard ; jamais la racine du disque. Noms comparés sans casse, après normalisation Unicode NFC.
- **Ancre** d'un fichier : le profil strict le plus proche au-dessus de lui dans son unité (sans autre profil-ancre au-dessus, hors régénérable et pas sous un dossier régénérable « sûr » comme une corbeille, et pas sous un dossier qui contient un fichier de projet : un profil de test dans un projet n'éclate pas le projet), sinon l'unité ; pour un fichier hors de toute unité, la racine.
- **Origine** : le chemin de l'unité (séparateurs remplacés par ` - `), sans les conteneurs au nom purement générique (`Sauvegardes`, `Sauvegarde`, `Backup(s)`, `Save(s)`, `SVG`, `Archive(s)`, `Old`, `Anciens`, `Copies`, `Bak`, sans casse), plus ` - <nom du profil>` pour un profil sous l'unité. Racine : `Hors sauvegarde`. Deux origines identiques (sans casse) sont départagées par le chemin complet, puis par ` (2)`, ` (3)`… ; les ancres les moins profondes sont servies d'abord (puis ordre alphabétique), si bien que le nom court revient au profil le plus direct.
- **Type**, dans l'ordre :
  1. régénérable « sûr » ou fichier système isolé (pagefile, hiberfil, swapfile, `.dmp`) → décision `régénérable`, **pas de cible** (une seule ligne par dossier de tête pour le régénérable « sûr ») ;
  2. sous un profil, ses **dossiers standard** → leur rôle (Bureau, Documents, Téléchargements, Images, Musique, Vidéos) ; Favorites/Favoris, Contacts, Links/Liens, Searches/Recherches, Saved Games/Jeux enregistrés → Divers ;
  3. **dossier de passage** (ancêtre d'une ancre, ex. `Users`, ou tout conteneur, même sans unité dessous) → on descend ; un fichier posé dedans suit la règle 6 ;
  4. dossier régénérable « sûr » de premier niveau (avec l'option) → `Régénérable` ; dossier **à confirmer** de premier niveau (AppData, ProgramData d'une copie système…) → `À confirmer` ;
  5. sinon c'est une **branche**, rangée **en entier** au même endroit : `Projets` si elle contient un fichier de projet à sa racine, sinon selon la catégorie dominante de son **volume utile** (hors régénérable et fichiers système) : Photos → Images, Vidéos → Vidéos, Audio → Musique, Code → Projets, Programmes/système → Logiciels, Images disque → Images disque, Documents/Archives/Autres (ou volume utile nul) → Documents ;
  6. fichier posé directement sous l'ancre ou dans un dossier de passage → selon sa propre catégorie (même table).
- **Île non régénérable sous du régénérable** (`.git` ou `Windows.old` sous une corbeille ou un `node_modules`…) : elle n'est jamais rangée dans `Régénérable\` ; si elle n'est pas déjà dans une branche, elle est décidée comme une branche (règle 5). Ses fichiers ne sont pas comptés dans la ligne agrégée du régénérable au-dessus.
- Le « à confirmer » **à l'intérieur** d'une branche (`.svn`, `.idea` d'un projet) reste dans sa branche (détail `à confirmer`), pour ne pas casser le projet.

### Noms et collisions
- **Nom invalide sous Windows** (caractères `<>:"/\|?*` ou de contrôle, caractère non encodable, espace ou point final, nom réservé `CON`, `PRN`, `AUX`, `NUL`, `CONIN$`, `CONOUT$`, `COM1`–`COM9`, `COM¹`–`COM³`, `LPT1`–`LPT9`, `LPT¹`–`LPT³`, nom de plus de 255 unités UTF-16, la limite de NTFS) : la cible est **assainie de façon déterministe** (caractère fautif → `_`, préfixe `_` pour un nom réservé, troncature), suivie de `~` et de 6 caractères hexadécimaux tirés du nom d'origine, avant l'extension ; 255 unités UTF-16 au plus, extension comprise (tronquée à 50), sans jamais couper un caractère en deux. Détail `renommé`, listé dans le rapport. Le plan reste complet.
- **Collision sans casse** (deux sources vers la même cible, possible depuis une source sensible à la casse) : la seconde est renommée `~` + empreinte du chemin source (6, puis 8, puis 12 caractères, puis un compteur), détail `renommé`. Les cibles et leurs dossiers parents sont réservés (comparaison NFC + `casefold`). Si un **dossier** cible tombait sur un fichier déjà planifié : décision `non planifié`, plan **INCOMPLET**.
- Chemins cibles relatifs de plus de 200 unités UTF-16 : comptés et listés (avertissement).

### Dossiers illisibles
Un dossier illisible (au passage 1 ou 2), hors régénérable « sûr », donne une ligne `non planifié` (détail `dossier illisible`) et rend le plan **INCOMPLET** : son contenu est inconnu. Seule sortie : le fichier `--exceptions`, qui l'accepte nommément ; la ligne devient `non planifié (accepté)` et le plan « **COMPLET AVEC RÉSERVES** ». Le rapport rappelle ces dossiers : **le ménage ne devra jamais y toucher**. Une exception qui ne correspond à aucun dossier illisible est signalée (« Exceptions sans effet »).

### Sorties
- `plan_AAAAMMJJ_HHMMSS.csv` (ou `…_INCOMPLET.csv`) — **fichier machine**, pour le futur script de copie. **Ne pas l'ouvrir dans Excel** (plusieurs millions de lignes possibles, chemins non neutralisés). Séparateur `;`, UTF-8 avec BOM. Colonnes :

  | Colonne | Contenu |
  |---|---|
  | Source | chemin relatif à la racine (séparateur du système), forme lisible |
  | Source exacte (hex) | rempli seulement si le nom n'est pas encodable : `chemin.encode("utf-8", "surrogatepass").hex()`, réversible (`bytes.fromhex(h).decode("utf-8", "surrogatepass")`) |
  | Taille | octets (somme pour une ligne agrégée) |
  | Modifié (ns) | date de modification en nanosecondes (vide pour une ligne agrégée) |
  | Catégorie | catégorie du fichier |
  | Origine | origine (voir plus haut) |
  | Décision | `copier`, `régénérable`, `non planifié`, `non planifié (accepté)` |
  | Détail | `à confirmer`, `renommé`, `fichier système`, `dossier agrégé : <catégorie>`, `dossier illisible`, `conflit de cible`, `conflit entre règles` |
  | Cible | chemin cible relatif (vide si pas de copie) |
  | Fichiers | 1, ou le nombre de fichiers d'une ligne agrégée |
  | Règle | chemin réel du dossier source de la règle appliquée (toutes les lignes sous une règle, y compris agrégées, fichiers système et dossiers illisibles) ; vide sans règle ou sans `--regles` |
- `plan_AAAAMMJJ_HHMMSS.md` (ou `…_INCOMPLET.md`) — statut (COMPLET, COMPLET AVEC RÉSERVES, INCOMPLET + raisons), décisions (fichiers, volume, couverture exacte du scan), répartition par type et origine, branches mixtes (catégories secondaires de plus de 1 Go), fichiers renommés, chemins longs, dossiers illisibles et exceptions, écarts entre passages et conflits.
- **Dernière ligne du CSV : ligne de contrôle** `# FIN DU PLAN`, colonne « Source exacte (hex) » = `FIN`, colonne Origine = **identité du disque** (plan.py 1.4, JSON : numéro de série du volume, système de fichiers, chemin de la racine dans le volume, séparateur de chemins ; seulement ces champs, qui ne changent ni avec la lettre du lecteur ni avec la lecture seule : deux plans du même disque restent identiques octet pour octet ; le nom du volume est dans le rapport). La copie refuse un plan sans identité (plan.py ≤ 1.3) ou un autre disque. (ce n'est pas de l'hexadécimal : un vrai fichier de ce nom ne peut pas l'imiter) — colonne Décision = statut (`COMPLET`, `COMPLET AVEC RÉSERVES` ou `INCOMPLET`), Taille et Fichiers = totaux du plan, Détail = totaux du scan, versions (depuis plan.py 1.5 : `scan.py <version> ; plan.py <version>`) et, avec `--regles`, nombre de règles et empreinte canonique des règles (indépendante de l'ordre des lignes et de la mise en forme du fichier). 11 champs. Le statut voyage ainsi avec le fichier, même renommé ; un CSV sans cette ligne est tronqué et doit être refusé.
- Écriture via des fichiers `.partiel` renommés à la fin, **le rapport d'abord, le CSV en dernier** (jamais de CSV sans rapport) ; **jamais d'écrasement** (suffixe `_1`, `_2`… si le nom existe). En cas d'échec d'écriture, aucun fichier n'est laissé ; en cas de Ctrl+C pendant l'écriture, aucun CSV n'est laissé (un rapport seul a pu l'être).
- Les liens et jonctions non suivis ne sont ni planifiés ni comptés comme fichiers ; leur nombre est rappelé dans le rapport (section 7).

### Les règles de rangement (`--regles`, cycle 4a)
Sans `--regles`, le plan est celui décrit plus haut (identique à la v1.2 sur les 10 premières colonnes et dans le rapport ; testé contre une référence figée). Avec `--regles`, les dossiers reçoivent la destination choisie par Alex ; le reste va dans `Non classé\<rangement automatique>`. Le tableau réel des destinations (rangement cible v5) est une note locale non versionnée, dans `perso/` (voir « Confidentialité ») ; le plan du cycle et ses relectures dans `docs/PLAN_regles.md`.

**Format du fichier** : CSV `;`, UTF-8 avec ou sans BOM (« CSV UTF-8 » d'Excel ; un autre encodage est refusé). Première ligne = en-tête, avec exactement une colonne `Source` et une colonne `Destination` (les autres colonnes sont ignorées : volume, remarque…). Les noms de colonnes de l'en-tête sont débarrassés de leurs espaces. Lignes ignorées : entièrement vides, ou dont la Destination est vide ou faite d'espaces (un squelette non rempli). Une ligne dont la Source commence par `#` est un **commentaire seulement si sa Destination est vide** ; avec une Destination, c'est une erreur (pour ne jamais ignorer une règle en silence). Rien d'autre n'est retiré des cellules (un espace dans un chemin compte). Les numéros de ligne cités dans les erreurs sont ceux du fichier (lignes physiques). Attention : Excel peut transformer une cellule purement numérique (`000123` → `123`) ; si un dossier de ce nouveau nom existe, la règle s'appliquerait à lui — à vérifier dans la section 8.

- **Source** : chemin **exact** d'un dossier, relatif à la racine du disque (`\` ou `/`), comparé sans casse et après normalisation Unicode NFC, résolu **composant par composant** dans l'arbre du scan.
- **Destination** : chemin relatif dont le premier composant est **exactement** `Travail`, `Études`, `Perso` ou `Famille` ; chaque composant doit être un nom Windows valide.

**Sémantique** : une règle donne un **nouveau nom** au dossier source ; un fichier suit la règle de son dossier ou du **plus proche dossier ancêtre** qui en a une (héritage par dossier : la règle de `facture` ne capte jamais `facture-api`). Cible = `Destination\<chemin du fichier sous le dossier source>`. La décision reste celle du scan : le régénérable « sûr » reste une ligne agrégée non copiée (avec `--avec-regenerable`, il prend la cible de sa règle, à sa place) ; le « à confirmer » est copié avec le détail `à confirmer`. Les destinations peuvent s'imbriquer (`Career` et `Career\Bonita, again !`).

**Récupérer dans une corbeille** (plan.py 1.6, cycle 5b) : colonne facultative `Récupérer` (au plus une). Avec `oui` (casse et espaces autour ignorés ; vide = non ; toute autre valeur est une erreur, détectée avant le passage 1), la règle s'applique à un dossier **sous une corbeille** (`$RECYCLE.BIN` ou `RECYCLER`, à n'importe quelle profondeur, par exemple `$RECYCLE.BIN\S-1-5-21-…\$R1AB2CD`) : ce dossier et son contenu sont copiés vers la destination, comme s'ils n'étaient pas dans la corbeille. Seule l'étiquette en mémoire du scan change : rien n'est écrit ni déplacé sur le disque, qui reste gelé. Dans le dossier récupéré, un régénérable propre (`node_modules`…) le reste ; une règle ordinaire peut s'appliquer à un de ses sous-dossiers. **Erreurs** : `Récupérer` hors d'une corbeille (y compris sur `System Volume Information` ou sur la corbeille elle-même), sur une île déjà copiée (`.git` dans la corbeille), ou une récupération comprise dans une autre. Le rapport le signale en tête et dans la section 8 (« récupéré d'une corbeille ») ; l'empreinte des règles en tient compte (inchangée sans récupération). Comme pour toute règle, la destination ne peut pas tomber dans un dossier rempli par une autre règle : pour ranger une récupération dans `Perso\Vidéos\Animés\…`, il faut une règle sur le dossier source qui devient `Perso\Vidéos\Animés`.

**Erreurs : aucun plan, code 1, toutes listées en une fois.** Sont détectées **avant** le passage 1 (aucune lecture du disque pour une faute de frappe) : les erreurs de format, toutes les destinations, les sources mal formées, les destinations en double et les composants qui ne diffèrent que par la casse. Les erreurs qui dépendent du disque (source absente, ambiguë, régénérable, en double) le sont après, pour toutes les lignes à la fois. Si **plus de la moitié** des sources sont absentes, la première erreur le dit : « la racine … est probablement fausse » (fichier de règles écrit pour une autre racine, comme `D:\` au lieu de `D:\Sauvegardes\`, ou pour un autre disque). Liste : fichier de règles introuvable, illisible, vide, mal encodé ou CSV cassé (guillemet non fermé), séparateur `,`, en-tête sans exactement une colonne `Source` et une `Destination` ; ligne commentée avec une destination ; aucune règle active ; source vide, `.`, `..`, lecteur (`D:\`), séparateur en tête, en fin ou doublé ; source absente (avec le plus long début existant) ou **ambiguë** (deux dossiers qui ne diffèrent que par la casse ou la forme Unicode) ; source régénérable « sûre » ou sous un régénérable « sûr » (une **île** sous du « sûr » — jeu gardé ou données de joueur sous un jeu retiré, `.git`… — est copiée comme une branche : une règle peut la ranger ailleurs ; un « sûr » dans cette île reste refusé) ; destination mal formée (vide, absolue, lecteur, `.`, `..`, séparateur en trop), hors des quatre premiers niveaux, ou avec un nom invalide (les composants sont normalisés en NFC) ; même source deux fois ; même destination pour deux règles ; deux destinations dont un composant ne diffère que par la casse ou la forme Unicode.

**INCOMPLET** (plan écrit, refusé par la future copie) : une règle qui ne capte **aucune ligne** (par exemple une règle « reste » dont tous les sous-dossiers ont leur propre règle) ; un **conflit entre règles** : un dossier ou un fichier d'une règle tomberait sur la destination d'une autre (ou sur un dossier ancêtre de celle-ci) — jamais de renommage entre deux règles.

**Rapport** : en tête, le nombre de règles, le nom du fichier et l'empreinte ; section 2 regroupée par premier et deuxième niveaux de destination ; section 5 rappelle que 200 unités relatives ≈ 240 avec une racine de 40 caractères ; section 7 liste les conflits entre règles ; **section 8 « Couverture des règles »** : par règle, fichiers et volume copiés et régénérable (« (vide) » si elle ne capte rien), règles imbriquées, et **Non classé** détaillé par origine et premier dossier sous l'ancre.

**Squelette** (`--squelette`, ou menu 3 de `trisauvegardes.py`) : `regles_squelette_AAAAMMJJ_HHMMSS.csv` (jamais écrasé), colonnes `Source;Destination;Volume utile;Fichiers utiles;Indice` (volume et nombre de fichiers hors régénérable) (Destination vide ; l'indice dit unité, profil, dossier de passage, à confirmer, type et origine de la v1.2). Il liste les unités, les profils-ancres, les dossiers de passage et les dossiers jusqu'à `--profondeur` (défaut 5) sous chaque unité ayant au moins 50 Mo utiles ; jamais le régénérable « sûr ». Les dossiers dont le nom ne peut pas s'écrire dans une règle (non encodable, contenant `\` ou `/` sous Linux, ou premier dossier commençant par `#`) sont omis et comptés. Un squelette rempli s'utilise tel quel avec `--regles`.

**Fichier de règles du disque D:** : `regles_D.csv` dans le dossier de travail (non versionné, comme les rapports), construit à partir des chemins exacts du scan selon le rangement cible v5 (note locale dans `perso/`) ; les règles « reste » qui n'auraient rien capté en ont été retirées.

### Invariant de non-perte (testé, et vérifié à chaque exécution)
La somme de la colonne « Fichiers » est le nombre de fichiers du scan et la somme des tailles est son volume ; seules les décisions `régénérable`, `non planifié` et `non planifié (accepté)` sont sans cible ; aucune cible n'apparaît deux fois (sans casse).

## La copie vérifiée (`copie.py`, cycles 4b et 4d)

```
python copie.py                                                    # assistant
python copie.py controler PLAN.csv SOURCE [DESTINATION] [--exceptions F]
python copie.py copier    PLAN.csv SOURCE DESTINATION [--exceptions F] [--joindre F …]
python copie.py verifier  DESTINATION [--apres-ejection] [--comparer AUTRE] [--exceptions F]
```

Plan détaillé et relectures : `docs/PLAN_copie.md`. **Lancer depuis PowerShell** avec le Python Windows (python.org) : un Python MSYS ou Cygwin est refusé, et sous bash MSYS2 les accents tapés dans l'assistant peuvent être mal transmis (l'assistant prévient ; relire les chemins du récapitulatif avant de confirmer).

### L'enchaînement
1. **Mettre la source en lecture seule** (ci-dessous), après le ménage de TriPhotos qui, lui, doit y écrire.
2. Refaire le scan et le **plan** (plan.py 1.4) sur ce disque.
3. **`controler`** : contrôle à blanc de chaque fichier source (taille et date comparées au plan, flux NTFS secondaires comptés, place nécessaire calculée bloc par bloc si une destination est donnée). N'écrit rien, sauf son rapport. Peut tourner sans risque sur le vrai disque.
4. **`copier`** vers un dossier neuf, par exemple `G:\Sauvegarde rangée`. Récapitulatif (volumes avec nom, taille, format et numéro de série ; NOUVEAU dossier ou REPRISE ; place), puis taper `COPIER`. Relancer la même commande autant de fois qu'il faut : elle reprend où elle en était.
5. **Éjecter** le disque de destination (« Retirer le périphérique en toute sécurité »), le rebrancher, puis **`verifier … --apres-ejection`** : chaque copie est relue et son empreinte comparée à celle de l'original. Statut **COMPLET** (ou **COMPLET AVEC RÉSERVES** s'il y a des exceptions).
6. **2ᵉ copie** : `copier` du **même plan, depuis la source**, vers un autre disque (H:) — jamais une copie de G: (robocopy) : elle serait refusée. Puis éjection et `verifier`.
7. **`verifier H:\… --apres-ejection --comparer G:\…`** : les deux destinations doivent avoir la même empreinte pour chaque fichier, et l'autre est recontrôlée (nom exact, taille, date de chaque fichier) → **PROUVÉE** (ou **PROUVÉE AVEC RÉSERVES**). Chaque original aura été lu deux fois.

### Mettre la source en lecture seule (et l'enlever)
Sans cela, Windows ou l'antivirus pourraient écrire, voire supprimer un fichier jugé suspect, pendant la lecture de centaines de milliers de fichiers. `copier` refuse une source qui n'est pas en lecture seule (option `--accepter-source-inscriptible` réservée aux essais, notée dans le marqueur). Dans une invite **administrateur** :

```
diskpart
list volume
select volume N          (N = le numéro du disque à copier, repéré par sa lettre et sa taille)
attributes volume set readonly
exit
```

Débrancher puis rebrancher le disque ; `copie.py controler` indique alors « lecture seule » pour la source. Pour revenir en arrière (avant le ménage du cycle 4c, ou pour TriPhotos) : même chose avec `attributes volume clear readonly`. Si le drapeau ne remonte pas avec `attributes volume`, essayer `list disk`, `select disk N`, `attributes disk set readonly` (à confirmer lors de l'essai réel).

### Garanties
- **Source** : seulement ouverte en lecture (`rb`) ; aucun renommage, aucune date, aucune suppression ; rapports et journal jamais écrits dessus. Lecture seule exigée au niveau de Windows.
- **Destination** : rien n'est jamais écrasé ni supprimé dans l'arbre rangé (renommage sans écrasement : `os.rename` sous Windows, `os.link` + `unlink` ailleurs). Chaque fichier est écrit dans un temporaire à chemin fixe, `_TriSauvegardes\en_cours\copie.partiel`, puis renommé vers sa cible. Les seules suppressions ou remplacements de l'outil portent sur ses propres fichiers de travail dans `_TriSauvegardes\` : ce temporaire, `plan.csv.partiel`, le marqueur `copie.json` (réécrit par `copie.json.tmp`), et la fin abîmée du journal (après en avoir gardé une copie). Une copie fausse ou inattendue est **déplacée** dans `_TriSauvegardes\rejets\`, jamais supprimée (ce ne sont que des copies : les originaux sont sur la source ; ce dossier peut être vidé à la main après un statut PROUVÉE). Un nom qui « répond » sans être exactement le bon (nom court 8.3, casse) est une collision : rien n'est déplacé.
- **Plan** : refusé s'il est tronqué, INCOMPLET, sans identité du disque ou d'un autre disque (numéro de série, format, racine, séparateur), si ses totaux sont faux, ou si une cible est invalide sous Windows, en double, dans `_TriSauvegardes`, ou est le dossier d'une autre cible.
- **Contrôle à blanc avant le premier octet** : un fichier absent, changé ou illisible depuis le plan bloque la copie (rien n'est écrit), sauf s'il est accepté nommément par `--exceptions` (il n'est alors pas copié et le ménage n'y touchera jamais).
- **Preuve** : empreinte BLAKE2b-256 calculée en lisant l'original, comparée à la relecture de la copie (`verifier`). Sans `--apres-ejection`, le statut reste « VÉRIFIÉE (CACHE POSSIBLE) » : le PC a pu relire sa mémoire et non le disque. Toute nouvelle copie invalide la vérification précédente.
- **Reprise** : journal en ajout seul (`_TriSauvegardes\journal_copie.csv`, la dernière ligne d'un fichier fait foi), vidé toutes les 5 s. Après un arrêt brutal, une copie présente mais non journalisée est **adoptée sous preuve** (source et copie relues, empreintes égales), sinon mise à l'écart puis refaite ; une fin de journal abîmée est copiée à part (`journal_copie_abime_*.csv`) puis retirée.
- **Performance (cycle 4d, v1.1)** : chaque dossier de destination n'est créé qu'une fois par exécution (cache) ; s'il a disparu entre-temps (supprimé à la main…), le renommage échoue, le dossier est recréé et le renommage retenté **une seule fois** ; si c'est un fichier qui a pris sa place, la ligne passe en échec « collision », sans rien écraser ; si le temporaire lui-même a disparu (antivirus), la copie s'arrête. Le temporaire n'est supprimé que s'il peut exister (au démarrage, après un échec) ; une création qui le trouve quand même le supprime et réessaie une fois. La date posée est **toujours relue**, exFAT compris (vérification, pas prédiction). Un disque débranché est vu à la création du temporaire, faite pour chaque fichier.
- **Erreurs** : une erreur de lecture de la source note le fichier en échec et continue (arrêt après 20 erreurs d'affilée, ou si le disque source ne répond plus) ; toute erreur côté destination (débranchée, pleine, droits) arrête tout proprement, avec un rapport. Mise en veille empêchée pendant la copie et la vérification. Place recontrôlée en route (arrêt sous 1 Go).
- **Dates** : la date de modification est reposée puis relue ; si le disque la refuse ou la borne (exFAT : 1980-2107), le fichier est noté « date non conservée » (la vraie date reste dans le plan) ; à la vérification, un écart de date seul ne met pas à l'écart une copie au contenu prouvé.
- **Un seul outil à la fois** sur une destination (verrou du système).

### Statuts et codes de sortie
| Commande | Code 0 | Code 2 | Code 1 | Code 130 |
|---|---|---|---|---|
| `controler` | CONFORME | écarts (la copie sera refusée) | refus | interrompu |
| `copier` | — | **toujours** : terminée mais pas encore vérifiée, incomplète ou arrêtée (lire le titre du rapport) | refus ou abandon à la confirmation (rien copié dans l'arbre rangé ; au plus le dossier `_TriSauvegardes\` créé) ; erreur système imprévue | interrompue (relancer pour reprendre) |
| `verifier` | COMPLET, COMPLET AVEC RÉSERVES ; avec `--comparer` : PROUVÉE (AVEC RÉSERVES) | INCOMPLÈTE, VÉRIFIÉE (CACHE POSSIBLE), ARRÊTÉE, NON PROUVÉE | refus | INTERROMPUE, ou COMPARAISON INTERROMPUE (la vérification est gardée) |

Statuts de la vérification dans le marqueur : **EN COURS** (vérification en cours, ou arrêtée brutalement : la relancer), **INTERROMPUE** (Ctrl+C : la relancer), **ARRÊTÉE** (le disque ou le dossier ne répond plus, ou le journal ne peut plus être écrit : régler le problème, relancer), **INCOMPLÈTE** (copies fausses, absentes ou non copiées : relancer `copier`, puis `verifier`), **VÉRIFIÉE (CACHE POSSIBLE)** (refaire après éjection), **COMPLET**, **COMPLET AVEC RÉSERVES**. Toute nouvelle vérification ou copie efface la dernière comparaison (PROUVÉE) : elle est à refaire.

### Ce qui est produit
- Sur le PC (`rapports\`, refusé sur la source) : `controle_*.md`, `copie_*.md` (bilan, échecs, écarts, liste « ménage interdit », dates non conservées, exceptions sans effet, depuis la v1.1 une section **« Temps par étape »** pour les fichiers copiés cette fois — séparément ceux de moins de 1 Mo et les autres : total, millisecondes par fichier et part de chaque étape (contrôle de place, contrôle et ouverture de la source, dossiers, création du temporaire, lecture-empreinte-écriture avec la lecture et l'écriture isolées, recontrôle de la source, date, renommage, journal), aussi noté dans le journal de la commande ; purement informatif, sans effet sur le statut — et ce qui n'est pas copié par décision du plan), `non_copie_*.csv`, une copie horodatée du journal, `verification_*.md`.
- Sur la destination, dans `_TriSauvegardes\` : `copie.json` (marqueur : empreinte du plan, identités des volumes, exceptions, dernière vérification et comparaison ; `copie.json.tmp` le temps de sa réécriture, et repli si le marqueur est abîmé), `plan.csv` (copie du plan, empreinte recontrôlée), `plan.md`, `journal_copie.csv` (et `journal_copie_abime_*.csv` après un arrêt brutal), `verification_*.csv`, `pieces\` (fichiers joints par `--joindre`, une seule fois chacun, par exemple le `dossiers_*.csv` du scan, inventaire des dossiers vides), `rejets\`, `en_cours\`, `verrou`.

### Ce que la copie ne conserve pas
Les dossiers vides (inventaire : `dossiers_*.csv` du scan, à joindre), les attributs (caché, lecture seule), les droits (ACL), la date de création (notée dans le journal), les flux NTFS secondaires (comptés par `controler`, à décider sur les chiffres), les liens et jonctions (absents du plan). Seuls le contenu et la date de modification sont copiés.

### En cas de souci
- **Refus « la source a changé »** : refaire le plan ; pour un fichier réellement illisible, l'accepter dans un fichier `--exceptions` (une ligne = un chemin source relatif, comme dans le plan ; casse respectée ; lignes `#` ignorées ; un nom non encodable ne peut pas y figurer). Les exceptions sont gardées dans le marqueur et resservent aux reprises et à la vérification ; pour les retirer, relancer `copier` avec un fichier d'exceptions vide. Une copie présente sans preuve pour un fichier mis en exception est déplacée dans `rejets\`.
- **Arrêt juste après la création du marqueur, puis plan refait** : la destination est liée à l'ancien plan (« AUTRE plan ») ; choisir un dossier neuf (l'ancien ne contient que `_TriSauvegardes\`).
- **Journal refusé** (ligne invalide au milieu, ce qui ne devrait jamais arriver) : ne pas le modifier ; le déplacer à côté (le renommer `journal_copie_ecarte.csv`) puis relancer `copier` : chaque copie présente sera relue et adoptée sous preuve.
- **Destination sur le mauvais disque, ou faute de frappe dans le nom** : le récapitulatif l'affiche avant `COPIER` (« NOUVEAU dossier »). Répondre autre chose que `COPIER` n'écrit rien.

### Exigences posées au futur ménage (cycle 4c)
PROUVÉE ; un nouveau plan du disque identique octet pour octet au plan copié (même SHA-256) ; ne supprimer que des fichiers d'une ligne `copier`, relus au moment de la suppression avec l'empreinte des journaux ; rien de la liste « ménage interdit » ; mise à l'écart puis 7 jours. Pour une destination d'assemblage, ces exigences s'appliquent plan par plan (disque par disque), avec le journal de chaque plan dans `_TriSauvegardes\plans\…\`.

### Plusieurs disques dans une même destination (copie.py 1.2, cycle 5b)

```
python copie.py controler PLAN SOURCE DESTINATION --assemblage ASSEMBLAGE.csv
python copie.py copier    PLAN SOURCE DESTINATION --assemblage ASSEMBLAGE.csv
python copie.py verifier  DESTINATION [--apres-ejection] [--comparer AUTRE]
```

Pour réunir le disque de 1 To et le MyBook dans une seule structure : un plan par disque, puis un **assemblage** (voir « Assembler plusieurs plans »), puis chaque plan est copié depuis **son** disque, mis en lecture seule le temps de sa copie, dans la même destination. L'ordre est libre ; chaque copie se reprend comme une copie simple.

- **Refus avant toute écriture** : assemblage INCOMPLET, plan absent de l'assemblage, assemblage qui note un autre disque que le plan, destination commencée avec un **autre** assemblage, destination d'un seul plan (sans assemblage) — et l'inverse : `copier` sans `--assemblage` sur une destination d'assemblage —, destination non vide qui ne vient pas de cet assemblage, fichier d'assemblage sur le disque source. Toutes les garanties de la copie simple restent valables pour chaque plan (source en lecture seule, rien d'écrasé ni supprimé, reprise, preuve par empreinte). **Double protection** : avant d'écrire, `copier` refait le contrôle des collisions entre ce plan et les plans déjà copiés dans la destination (leurs copies locales à la bonne empreinte, sinon le plan du PC au chemin noté dans l'assemblage, à la même empreinte ; sinon refus), **sous le verrou** de la destination ; un dossier d'état inconnu de l'assemblage dans `plans\` est refusé. Et un fichier présent à une cible, non journalisé et au contenu différent, n'est **jamais déplacé** dans une destination d'assemblage (échec « collision », au lieu de la mise à l'écart de la copie simple) ; de même pour un fichier présent à la cible d'une **exception** : laissé en place et consigné dans le journal de la commande (la copie simple le met à l'écart).
- **Sur la destination**, dans `_TriSauvegardes\` : `assemblage.json` (marqueur d'ensemble : empreinte de l'assemblage, liste des plans, disque, dernière vérification et comparaison d'ensemble), `assemblage.csv` (copie de l'assemblage, recontrôlée), `verrou` (un seul outil à la fois sur toute la destination), `pieces\`, et **un dossier par plan** `plans\<16 premiers caractères du SHA-256 du plan>\` avec ce qu'a une destination simple : `copie.json`, `plan.csv`, `plan.md`, `journal_copie.csv`, `en_cours\`, `rejets\`, `verification_*.csv`. Le journal de chaque plan garde l'empreinte BLAKE2b-256 de chaque original : c'est la base du futur dédoublonnage et de l'exigence du ménage, disque par disque.
- **`controler … --assemblage`** compte la place **de tous les plans** de l'assemblage (bloc par bloc, sur la destination envisagée). Les autres plans sont relus sur le PC, au chemin noté dans l'assemblage, et doivent avoir la même empreinte ; c'est la bonne mesure pour choisir le format du disque (exFAT ou NTFS).
- **`verifier`** reconnaît seul une destination d'assemblage : chaque plan est vérifié comme une destination simple (un rapport `verification_*.md` par plan), les fichiers en trop sont cherchés **une fois** avec les cibles de tous les plans, puis un rapport `verification_ensemble_*.md`. Statut d'ensemble : **COMPLET** seulement si **tous** les plans sont copiés et vérifiés après éjection ; un plan pas encore copié (« NON COPIÉ ») donne **INCOMPLÈTE**, sinon le statut le plus grave des plans. `--exceptions` n'est pas accepté (ce sont celles notées à la copie de chaque plan). Toute nouvelle copie d'un plan efface la vérification d'ensemble. La copie locale de l'assemblage est recontrôlée (empreinte, liste des plans, statut COMPLET). Si la destination ne répond plus en route (débranchée), la vérification s'arrête : statut **ARRÊTÉE**, et le rapport d'ensemble est écrit sur le PC même si le marqueur ne peut plus l'être.
- **`verifier … --comparer AUTRE`** : l'autre destination doit venir du **même assemblage** ; chaque plan est comparé à son homologue (mêmes règles que la comparaison simple). **PROUVÉE** seulement si tous les plans le sont. Le verrou de l'autre destination est tenu pendant toute la comparaison. Un dossier d'état de plan qui ne correspond pas au plan ou à l'assemblage est refusé.
- L'assistant de copie (menu 5) pose une question de plus, « Fichier d'assemblage » : laisser vide pour une copie simple.

## Assembler plusieurs plans (`assembler.py`, cycle 5b)

```
python assembler.py                                   # assistant (liste les plans complets de rapports\)
python assembler.py PLAN_1.csv PLAN_2.csv [...] [--sortie DOSSIER]
```

Vérifie que des plans de disques différents peuvent aller dans **une même destination**. **Aucun disque n'est lu** : seulement les plans, sur le PC. Les plans ne sont ni modifiés ni fusionnés : chacun reste lié à son disque.

- **Refus** (code 1, rien d'écrit) : moins de deux plans, un plan refusé par la copie (tronqué, INCOMPLET, sans identité, totaux faux…), le même plan deux fois, deux plans du même disque (même numéro de série, même avec des racines différentes, comme `D:\` et `D:\Sauvegardes\`). À la relecture (par copie.py), un assemblage dont le statut ne correspond pas au nombre de collisions, ou dont une empreinte n'est pas hexadécimale, est refusé.
- **ASSEMBLAGE INCOMPLET** (code 2, copie.py le refusera) quand deux plans : visent la **même cible** (casse et forme Unicode ignorées) ; ou quand la cible de l'un est un **dossier** de l'autre ; ou quand un même dossier **recevrait des fichiers des deux** disques ; ou quand un fichier d'un disque tomberait **dans la destination d'une règle** de l'autre (même destination de règle, ou destination imbriquée dans celle de l'autre disque ; les destinations des règles sont déduites des lignes du plan, en retrouvant le dossier de la règle dans la source exacte, noms non encodables compris ; une ligne incohérente fait refuser le plan) ; ou, hors règle, quand les deux disques remplissent la **même origine** (`Non classé\<type>\<origine>`, ou `<type>\<origine>` sans règles) : le ménage d'un disque ne doit jamais dépendre de l'autre. Deux origines différentes sont acceptées. Aucune fusion de dossiers entre disques, comme entre deux règles (un dossier rempli appartient à un seul disque ; des dossiers voisins sous un parent commun, comme `Perso\Vidéos\Films` et `Perso\Vidéos\Animés`, sont acceptés). **Aucun renommage** : on corrige les règles, on refait le plan, puis l'assemblage.
- **Sorties** (jamais écrasées, écrites via des `.partiel`, le rapport d'abord) : `assemblage_AAAAMMJJ_HHMMSS.md` (les plans, les collisions avec exemples, les volumes par premier et deuxième niveau et par plan) et `assemblage_AAAAMMJJ_HHMMSS.csv` (fichier machine : une ligne par plan avec son chemin, son SHA-256, son statut, son disque, ses totaux et sa ligne de contrôle ; puis la ligne de contrôle `# FIN DE L'ASSEMBLAGE` avec le statut, l'empreinte de l'ensemble — indépendante de l'ordre des plans — et les totaux). Suffixe `_INCOMPLET` si besoin.
- Mémoire : une clé de 8 octets par cible, par dossier cible et par dossier rempli, dans des ensembles Python (environ 1 Go au plus fort pour 7 millions de fichiers à copier).

## Comparer deux disques (`comparer.py`, cycle 5a)

```
python comparer.py                                   # assistant : choisit A et B parmi les inventaires de rapports\
python comparer.py INVENTAIRE_A INVENTAIRE_B [--sortie DOSSIER] [--seuil-absent 5]
```

Compare les inventaires (`fichiers_*.csv.gz`) de deux scans. **Aucun disque n'est lu** : seulement ces deux fichiers, sur le PC. Le rapport va dans `--sortie` (par défaut `rapports\`).

- **Clé** : nom en minuscules et en Unicode NFC (les noms venus d'un Mac et la casse sont ignorés), plus la taille, condensés sur 64 bits (BLAKE2b, identique d'une exécution à l'autre). « Présent » = même clé quelque part dans la base de l'autre disque. **Le contenu n'est jamais comparé.**
- **Base** : fichiers non vides, hors régénérable « sûr » ; le « à confirmer » est inclus et ventilé à part. Depuis scan.py 2.4, les jeux retirés sont « sûrs », donc **hors base** (avec un inventaire de scan 2.3, ils sont encore inclus et ventilés comme « Jeux installés ») : ne comparer que deux inventaires de la même version du scan ; sinon, un avertissement est affiché en tête du rapport. **Utile** : sans aucune étiquette de régénérable.
- **Refus** (rien n'est écrit) : inventaire introuvable, vide, tronqué (sans ligne de contrôle), dont les totaux ne correspondent pas aux lignes, d'un format ou d'un statut inconnu, d'un scan **INTERROMPU**, gzip abîmé, encodage ou CSV cassé, ligne après la ligne de contrôle, ligne incomplète, taille illisible ou négative, ou deux fois le même fichier.
- Un inventaire **AVEC ERREURS** est accepté : le rapport est titré « COMPARAISON PARTIELLE » et liste les dossiers illisibles (un fichier qui s'y trouvait peut passer à tort pour absent). Deux inventaires du même disque (même série, même racine) sont acceptés avec un avertissement : ils montrent ce qui a changé.

**Rapport `comparaison_AAAAMMJJ_HHMMSS.md`** : (1) les deux inventaires (racine, date du scan, disque, statut, fichiers, volume, base, utile) ; (2) A vers B et (3) B vers A : présent (avec le volume distinct, chaque clé comptée une fois) et absent, ventilés par nature (jeux installés, autre « à confirmer », puis catégories) ; (4) par unité de chaque côté (≥ 1 Go ; 150 lignes au plus par tableau), et la liste « **n'existe que sur A / sur B** » : unités de plus de 1 Go dont moins de `--seuil-absent` % (5 % par défaut) se retrouve de l'autre côté ; (5) volume estimé de la structure finale : utile A + utile B, et sans doublons (clés distinctes de l'utile des deux disques) ; (6) limites.

**`comparaison_AAAAMMJJ_HHMMSS_unites.csv`** (pour Excel, UTF-8 avec BOM, formules neutralisées) : une ligne par unité, avec le côté, la base, le volume présent de l'autre côté et le pourcentage.

Jamais d'écrasement (suffixe `_1`…). Codes de sortie : `0` fait, `1` refus ou erreur. Mémoire : environ 8 octets par fichier de la base, plus environ 250 Mo pendant le tri pour 6,7 millions de fichiers.

## Confidentialité

Les rapports contiennent des **noms de dossiers et de fichiers** (jamais de contenu, d'EXIF ni de position GPS). Ils restent sur le PC : le `.gitignore` fonctionne en liste blanche et ne laisse versionner que le code et la doc. Pour demander de l'aide, coller les sections chiffrées du rapport (1 à 8) suffit en général.

**Le dépôt est public et ne contient aucune donnée personnelle.** Ce qui décrit les vrais disques (noms de personnes, employeurs et clients, arborescence réelle, rangement cible, fichiers de règles) reste sur le PC :

- les fichiers de règles (`regles_*.csv`), les rapports et les journaux sont déjà hors du dépôt (liste blanche du `.gitignore`) ;
- les notes personnelles vont dans `perso/`, ignoré par le `.gitignore` quoi qu'il arrive : `perso/docs/` (rangement cible, propositions de rangement, enchaînement avec la photothèque) et `perso/docs_avant_anonymisation/` (les documents tels qu'ils étaient avant l'anonymisation du 21/12/2026) ;
- dans les documents versionnés, les exemples sont neutres : `C:\Users\Moi\…`, `EntrepriseA`, `ClientA`, `PC Proche`, « Alex » pour l'utilisateur ;
- `perso/termes_interdits.txt` (un terme par ligne, `#` pour un commentaire) liste les noms à ne jamais publier. `tests/test_confidentialite.py` fait échouer les tests si l'un d'eux apparaît dans un fichier suivi ou dans un nouveau fichier non ignoré, nom du fichier compris. Sans cette liste (clone neuf), ce contrôle est ignoré.

L'historique git a été réécrit le 21/12/2026 pour retirer ces données des anciens commits : un clone d'avant cette date doit être remplacé par un clone neuf.

## Limites connues (prochains cycles)

- Aucune empreinte de contenu : « identique » ou « présent ailleurs » veut dire « même nom et même taille ».
- Un fichier renommé entre deux sauvegardes n'est pas reconnu comme présent ailleurs.
- Un disque avec des milliers d'unités (par exemple des centaines de dossiers datés sous un même conteneur) rend la liste des couples longue et l'analyse plus lente.
- Mémoire : environ 800 octets par dossier (soit ≈ 0,8 Go pour 1 million de dossiers), plus une entrée d'environ 20 octets par fichier pendant le scan, puis, pour l'analyse, environ 100 octets par couple (nom, taille) utile distinct. Pour 7 millions de fichiers dont 1,5 million utiles : quelques centaines de Mo.
- Plan de rangement : une empreinte de 8 octets par cible et par dossier cible (≈ 60 à 100 octets chacune en mémoire Python, soit quelques centaines de Mo pour 3 millions de fichiers), en plus du passage 1. Le CSV du plan peut dépasser le million de lignes.
- Les marqueurs (profils, copies système) sont comparés sans casse et après normalisation Unicode NFC.
- Les indices de sauvegarde, d'unité et de régénérable sont des heuristiques : à confirmer à la lecture du rapport.
- Ctrl+C pendant l'analyse qui suit le parcours : le rapport est écrit sans le recouvrement ni les arborescences identiques, marqué « SCAN INTERROMPU ».
- Jeux installés et conteneurs `Trié` / `A trier` / `.swstor` : reconnus par leur nom exact (cycle 5a). Un jeu sous un autre nom n'est pas étiqueté ; un dossier qui porte un `Trié` devient conteneur.
- Inventaire : la relecture du temporaire ajoute au scan environ une à deux minutes pour 7 millions de fichiers ; place sur le PC pendant l'écriture : environ deux fois la taille de l'inventaire.
- Deux plans du même disque ne sont identiques octet pour octet qu'avec les mêmes versions de `scan.py` et `plan.py` (la ligne de contrôle porte les versions depuis plan.py 1.5) : l'exigence 2 du ménage se vérifie avec les mêmes versions.

## Tests

```
python -m pytest -q
```

Les tests fabriquent des arborescences dans un dossier temporaire. Ils couvrent les cas nominaux (comptes, volumes, catégories, années, arbre, CSV, régénérable, unités et recouvrement), alternatifs (sauvegardes imbriquées, profils, copies système, racine avec seulement sa corbeille, arborescences identiques, casse, noms Unicode ou invalides, dates aberrantes, points d'analyse Windows simulés, `.ts` TypeScript ou vidéo, faux amis « Target », « build », « Cache », « venv » hors contexte, `.git` et `Windows.old` jamais régénérables, doublon interne à une unité, arbre tronqué) et d'erreur (dossier illisible, erreur en cours de lecture, liens et boucles, sortie dans la racine, racine absente, Ctrl+C pendant le parcours ou l'analyse, échec d'écriture, rapports jamais écrasés, aucune ouverture de fichier sous la racine, aucun changement sur le disque). Quelques tests sont propres à Linux ou à Windows et sont ignorés sur l'autre système.

Tests du cycle 3 pour `scan.py` : volume utile des arborescences identiques, masquage « Surtout dans » et frontière de 1 %, `erreur_propre` (dossier, itération, entrée illisible), marqueurs de dossiers, profil strict (positifs et négatifs : fichier de projet, nom standard, liens `NTUSER.DAT`/`AppData`), profil prouvé qui reste une unité, copies en vrac qui n'avalent pas le conteneur `Sauvegardes`, `volumes_utiles` sans fichiers système.

`tests/test_plan.py` couvre le plan : rangement nominal (profils, dossiers standard, projets avec node_modules et .svn, copie de Windows, pagefile, dossiers de passage, unités sans profil, hors sauvegarde), unité qui est un profil, profil sous un nom de sauvegarde, racine jamais profil, plusieurs profils et `Windows.old`, profil imbriqué dans Documents, faux profils (site web, `Mes documents` d'XP), catégorie dominante hors régénérable et hiberfil, branches mixtes, `--avec-regenerable`, unité nommée « Hors sauvegarde », collisions d'origines, assainissement des noms (caractères interdits, noms réservés, espace ou point final, `Icon\r`, non encodables, 255 caractères), collisions sans casse, réversibilité de la colonne hexadécimale, chemins longs, noms NFD ; et les erreurs : passage 1 interrompu (aucun plan), fichier ajouté, taille changée, dossier apparu ou disparu entre les passages, dossier illisible puis accepté par exception, régénérable illisible sans double comptage, Ctrl+C au passage 2, sortie sur le disque, aucune ouverture de fichier et aucun changement sur le disque, jamais d'écrasement, plan reproductible, échec d'écriture, codes de sortie, assistant et point d'entrée unique. Ajoutés après les relectures du code : île `Windows.old` dans la corbeille (pas de double comptage, jamais dans `Régénérable\`), charge de 3 000 unités datées, longueur UTF-16, `CONIN$`/`CONOUT$`, conteneur sans unité, profil de test sous un projet, Ctrl+C pendant la publication, origines ne différant que par la casse, exceptions sur le disque refusées et espace final, liens signalés, et **12 arborescences aléatoires** (profils, projets, régénérable, îles, copies système, noms bizarres) avec et sans `--avec-regenerable`. Chaque test lit et vérifie la ligne de contrôle du CSV et l'invariant de non-perte quand il s'applique.

`tests/test_copie.py` couvre la copie (volumes simulés : numéro de série selon le dossier) : identité du disque dans le plan et sa stabilité (lettre, lecture seule, nom), plan sans identité ; copie nominale puis vérification COMPLET avec une **garde** qui fait échouer tout appel modifiant (suppression, renommage, date, droits, création de dossier, ouverture en écriture) sous la source et une photographie de la source avant et après ; vérification sans éjection ; noms Unicode, `Icon
`, 0 octet, nom non encodable (colonne hex), vrai fichier `x.partiel` ; contrôle à blanc (n'écrit rien, écarts, illisibles, exceptions) ; 16 plans refusés (tronqué, INCOMPLET, totaux, `..`, `:`, point final, nom réservé, `_TriSauvegardes` et son nom court, cible en double sans casse, champs, ligne après le contrôle, en-tête, décision inconnue, hex illisible ou incohérent, entier « +1 », cible dossier d'une autre) ; refus de la source (non lecture seule sauf option, autre disque, autre racine) et de la destination (non vide, dans la source, même volume, FAT, autre plan, clone d'une autre destination, verrou tenu) ; source changée avant copie (rien d'écrit) ; place insuffisante ; confirmation refusée ; interruption puis reprise ; arrêt entre renommage et journal puis adoption ; fichier étranger mis à l'écart ; nom qui répond sans être exact (collision, rien de déplacé) ; dossier à la place d'une cible ; fin de journal abîmée tolérée, en-tête coupé, ligne invalide au milieu refusée ; destination pleine ou journal qui lâche (rapport écrit quand même) ; interruption avant et pendant l'écriture du marqueur ; fichier illisible puis exception acceptée jusqu'à COMPLET AVEC RÉSERVES ; 20 erreurs d'affilée et remise à zéro du compteur par les fichiers déjà copiés ; date refusée ou bornée en silence (pas de boucle) ; vérification : corruption, troncature, absence, surplus, copie illisible, date changée seule, interruption (statut INTERROMPUE), arrêt brutal (statut EN COURS) ; comparaison PROUVÉE, PROUVÉE AVEC RÉSERVES, discordante, autre destination vidée, autre non vérifiée, copie de copie refusée ; copie qui invalide la vérification ; non-écrasement de `renommer_sans_ecraser` et des rejets ; exceptions sensibles à la casse ; Python MSYS refusé ; assistant (saisie coupée) ; menu et commandes. Contrôle par mutation (chaque condition qui protège une décision — refus, mise à l'écart, collision, écart, arrêt — remplacée par « jamais », puis la suite relancée) : **81 mutations sur 89 font échouer au moins un test** ; les 8 survivantes sont des doubles protections (une autre garde attrape le même cas : taille avant empreinte, copie du plan contrôlée deux fois, lien vu par la taille…) ou une course entre deux programmes impossible à provoquer en test. La logique des noms courts 8.3 et de la casse propre à NTFS/exFAT n'est simulée qu'en remplaçant la lecture des noms : elle sera vérifiée lors de l'essai réel sous Windows. Tests ajoutés au 2ᵉ tour : chaque garde de la comparaison, PROUVÉE effacée par une nouvelle vérification ou copie, comparaison interrompue (vérification gardée), destination débranchée en cours (rapport écrit), état étranger dans `_TriSauvegardes`, exceptions reprises du marqueur et retirées par un fichier vide, reprise depuis un autre disque source, copie locale du plan modifiée ou absente, « pas un fichier » et tolérance de date prise dans le marqueur, dates non conservées comptées d'une vérification à l'autre, `rejets\` vidé à la main, destination ou dossier illisible pendant la vérification, journal qui lâche à la vérification, exception dont la copie est présente (mise à l'écart), reprise sans rien à copier sur un disque presque plein, place qui manque en route, pièces jointes sans doublon, marqueur coupé (repli sur le temporaire), source changée entre contrôle et copie ou pendant la lecture, erreur de lecture en cours de fichier, disque source qui disparaît, séparateur et format de la source, plans refusés (négatif, `..`, sans cible, cible trop longue, hex encodable ou incohérent, absolu, plusieurs fichiers sur une ligne « copier », cible hors « copier »), journal d'un autre plan ou sans en-tête, marqueur invalide, source absente ou non identifiée, destination sans parent ou non identifiée, source remplacée par un lien, temporaire tenu par l'antivirus, adoption avec source changée, chemin de destination trop long, copie du plan fausse, volume qui ne répond plus.

`tests/test_journal.py` couvre le journal (22 tests, revu par une relecture hostile) : écran et issue notés sans changer l'affichage, trace complète d'une erreur inattendue (et à l'écran si le journal est désactivé), interruption, `SystemExit`, flux restaurés, progression regroupée et points d'étape, listes d'erreurs numérotées conservées, saisies notées, **aucun journal sur le disque analysé** (scan nominal, scan refusé, profondeur invalide, plan avec règles absentes, contrôle refusé, assistant abandonné, réponse d'assistant), journal présent dès que la racine est connue, panne d'écriture sans échec de la commande, rotation qui ne touche qu'aux journaux, pas de journal imbriqué ni hors commande, et un lancement réel en ligne de commande (refus → chemin du journal à l'écran, cause dans le journal).

`tests/test_copie.py` couvre aussi le cycle 4d : un seul `makedirs` par dossier de destination, une seule suppression du temporaire (au démarrage), dossier disparu en route (recréé, puis copies perdues signalées par la vérification et refaites par la reprise), temporaire disparu avant le renommage (arrêt, aucun fichier final), dossier et temporaire disparus ensemble (arrêt puis reprise complète), fichier qui prend la place d'un dossier en route (collision, jamais écrasé, temporaire retiré), temporaire inattendu (supprimé puis réessayé), disque débranché vu malgré le cache, chronométrage (petits et gros fichiers comptés, étapes inférieures à la durée, lecture et écriture incluses dans leur étape), pas de section quand rien n'est copié, date bornée en silence relue sur exFAT comme sur NTFS.

`tests/test_scan_inventaire.py` couvre le cycle 5a de `scan.py` : inventaire complet (colonnes, séparateur `\`, étiquettes, fichiers système isolés, unités, fichier vide, ligne de contrôle, identité, version) ; noms difficiles (`;`, guillemets, `=`, accents, NFD, retour à la ligne, nom non décodable) jamais neutralisés ; inventaire jamais écrasé ; `scanner` sans inventaire inchangé (cas de `plan.py`) ; **aucune ouverture sous la racine** pendant tout `main`, inventaire compris ; inventaire refusé sur le disque ; statut `AVEC ERREURS` sans compter les refus attendus ; Ctrl+C différé (inventaire `_PARTIEL`, aucune ligne coupée, gestionnaire rétabli), deuxième Ctrl+C immédiat ; échec ou Ctrl+C pendant l'écriture de l'inventaire (aucun temporaire laissé, rapport écrit) ; temporaire incohérent ou abîmé refusé ; conteneurs `Trié`, `Trie`, `A trier`, `À trier` (NFD compris), `.swstor` et dossier qui porte un `Trié` ; profil prouvé nommé `Trié` qui reste une unité ; « Photos à trier plus tard » qui n'est pas un conteneur ; chaque jeu retiré « sûr » (scan 2.4) et le bilan ; `Steam` et `Frontier` avec et sans leur sous-dossier ; les jeux gardés (dont Lichdom, Dawn of War, Infestation) et des faux amis jamais étiquetés ; jeu dans une copie système (sûr) ; cache sous un jeu (sûr) ; données de joueur sous un jeu (île « à confirmer », pas sous un autre « sûr » ni hors jeu ; cache dedans « sûr ») ; colonne Incomplet `oui` / `hérité` / vide et marques de l'arbre ; clé des fichiers (casse, NFC, taille, déterminisme).

`tests/test_comparer.py` couvre `comparer.py` : comparaison nominale chiffrée dans les deux sens (base, présents, volume distinct, absents par nature dont les jeux, unités, structure finale avec et sans doublons ; casse, NFD, taille différente, fichier vide, régénérable sûr exclu), rapport et CSV des unités (formule neutralisée), seuil « n'existe que sur », même disque, comparaison partielle avec la liste des dossiers illisibles, **aucune autre ouverture que les deux inventaires** (et l'écriture du rapport), rapport jamais écrasé, menu (étape 7) et commande, assistant et abandons ; refus : tronqué, totaux, en-tête, format, INTERROMPU, statut inconnu, ligne après le contrôle, champs manquants, taille illisible ou négative, JSON cassé, même fichier, gzip coupé, fichier non compressé, vide, absent, inventaire `_PARTIEL` d'un vrai scan interrompu, arguments invalides, sortie impossible à écrire.

`tests/test_cycle5b_plan.py` couvre le plan du cycle 5b : jeu retiré non copié et données de joueur copiées sous règle, règle sur un jeu retiré refusée ; récupération sous une corbeille (cibles, `node_modules` qui reste régénérable, reste de la corbeille agrégé, rapport, statut COMPLET avec une règle sur le dossier voisin et INCOMPLET si la destination tombe dans une autre règle), valeurs acceptées et refusées, deux colonnes, refus hors corbeille (`node_modules`, corbeille elle-même, `System Volume Information`, île `.git`), règle ordinaire sous corbeille toujours refusée, règle imbriquée dans une récupération, récupération dans une récupération, empreinte inchangée sans récupération, aucune ouverture ni changement sur le disque ; racine probablement fausse (au-delà de la moitié, pas à la moitié exacte).

`tests/test_assembler.py` couvre `assembler.py` : nominal (deux disques, relecture de l'assemblage, jeu retiré absent), ordre des plans indifférent, même cible (casse, NFD), fichier contre dossier dans les deux sens, dossier partagé sans même nom, dossiers voisins acceptés, même plan deux fois, même disque, un seul plan, plan tronqué, assemblage tronqué ou falsifié (empreinte, totaux, en-tête), aucun disque source lu, commande et codes de sortie, menu (étape 8) et assistant. `tests/test_copie_assemblage.py` couvre copie.py 1.2 : deux plans dans une destination (INCOMPLÈTE après le premier, COMPLET après les deux, jeu non copié, un dossier d'état par plan), vérification sans éjection, comparaison PROUVÉE, refusée si l'autre est incomplète ou d'un autre assemblage (avec la raison), plan hors assemblage, assemblage INCOMPLET ou qui note un autre disque, mauvaise source, autre assemblage sur une destination commencée, mélange copie simple et assemblage (dans les deux sens), `--exceptions` refusé, destination non vide, coupure pendant le second plan puis reprise, copie fausse du second plan (mise à l'écart dans son dossier d'état, recopiée), fichier en trop signalé sans être touché, place comptée pour tous les plans (et place insuffisante pour l'ensemble), plan de l'assemblage changé, copie locale de l'assemblage modifiée ou remplacée, commandes. `tests/multi.py` fabrique les deux disques simulés. Mutations (cycle 5b) : chaque garde nouvelle remplacée par « jamais » ou inversée — 45 mutations, 39 font échouer au moins un test ; les 6 survivantes sont équivalentes (double protection, ordre déjà trié, réétiquetage identique hors du dossier récupéré). Tests ajoutés après la relecture hostile n° 1 : jeu gardé sous un jeu retiré, destination de règle commune ou imbriquée entre disques, même disque à deux racines, statut d'assemblage falsifié (refusé à la lecture, et rattrapé à la copie s'il est falsifié avec soin), empreinte non hexadécimale, fichier inconnu jamais déplacé, dossier d'état incohérent, verrou de l'autre destination pris une fois, avertissement de versions du scan. Après la relecture hostile n° 2 : exception en assemblage (fichier présent laissé en place, rien dans `rejets\`), recontrôle avec le plan du PC si la copie locale manque ou a été remplacée, refus sans plan à la bonne empreinte et avec un dossier d'état inconnu, destination débranchée pendant la vérification d'ensemble (ARRÊTÉE, rapport écrit), copie locale de l'assemblage modifiée, nom non encodable sous une règle, même origine « Non classé » sur deux disques (INCOMPLET) et origines différentes (COMPLET), règle sur une île sous un jeu retiré (acceptée) et sur un « sûr » dans cette île (refusée) ; 9 mutations de plus, toutes détectées.

`tests/test_confidentialite.py` couvre le garde-fou de confidentialité : aucun terme interdit dans les fichiers versionnables (contenu et nom, casse et NFC/NFD indifférents, octets non UTF-8 tolérés), liste vide refusée, `perso/` jamais versionné et toujours ignoré.

`tests/test_outils_essai.py` couvre les deux outils de l'essai réel du cycle 5a : retrait du préfixe des règles (nominal, ligne sans préfixe refusée, jamais d'écrasement) et comparaison d'un plan à une référence (préfixe retiré, différence repérée et détaillée, plan tronqué refusé).

`tests/test_regles.py` couvre les règles : identité avec la v1.2 sans règles (CSV, rapport et ligne de contrôle, avec et sans `--avec-regenerable`, plus trois arborescences pseudo-aléatoires ; les références ont été produites par plan.py v1.2 non modifié, md5 `d8dae977b4b5006d756c4610e611b4b3`, et revérifiées avec `verifier_reference_v12.py`), héritage, règles imbriquées, `facture`/`facture-api`, casse et NFD, Non classé, île `.git`, régénérable en place, fichiers système et dossiers illisibles sous règle, noms à assainir sous une destination, destinations imbriquées, conflits entre règles (dossier, fichier, ancêtre), règle vidée par ses sous-règles, toutes les erreurs listées en une fois, destinations identiques et casse, source ambiguë, formats refusés (cp1252, virgule, en-tête, aucune règle, fichier sur le disque), tolérance Excel, ordre des lignes et empreinte indifférents, aucune ouverture de fichier, 10 jeux de règles aléatoires (invariant), squelette (contenu, profondeur exacte, seuil de 50 Mo, noms omis, jamais d'écrasement à horodatage égal, réutilisable), menu et assistant ; après les relectures : erreurs de destination détectées avant le passage 1, erreurs de source toutes listées, section 2 et ligne de contrôle avec règles, chemin long sous règle, en-tête avec espaces et numéros de ligne physiques, CSV cassé et fichier vide, destination NFD, « à confirmer » sous règle, collision sans casse renommée dans une règle, exceptions avec règles, code 2, options sans racine, squelette sans racine.

## Contenu du dépôt

| Fichier | Rôle |
|---|---|
| `trisauvegardes.py` | point d'entrée unique (assistant, commandes `scan`, `plan`, `controler`, `copier`, `verifier`, `comparer`, `assembler`) |
| `scan.py` | l'analyse |
| `plan.py` | le plan de rangement |
| `copie.py` | la copie vérifiée (contrôle à blanc, copie, vérification, comparaison) |
| `comparer.py` | la comparaison des inventaires de deux disques (cycle 5a) |
| `assembler.py` | l'assemblage des plans de plusieurs disques pour une même destination (cycle 5b) |
| `journal_cmd.py` | le journal de chaque commande (`journaux\`) |
| `tests/test_scan.py`, `tests/test_scan_inventaire.py`, `tests/test_plan.py`, `tests/test_regles.py`, `tests/test_copie.py`, `tests/test_comparer.py`, `tests/test_journal.py`, `tests/test_outils_essai.py`, `tests/test_cycle5b_plan.py`, `tests/test_assembler.py`, `tests/test_copie_assemblage.py` | tests automatisés (`tests/multi.py` : deux disques simulés pour le cycle 5b) |
| `tests/retirer_prefixe_regles.py` | outil d'essai réel : refait un fichier de règles pour une racine plus profonde (`regles_D.csv` → `regles_D_Sauvegardes.csv`) |
| `tests/comparer_plans_reference.py` | outil d'essai réel : compare les cibles d'un plan à celles d'un plan de référence |
| `tests/reference.py`, `tests/donnees/` | arborescences de référence (une fixe, trois pseudo-aléatoires portables) et sorties figées de la v1.2 (non-régression sans règles) |
| `tests/verifier_reference_v12.py` | preuve de provenance : régénère les références avec une copie de plan.py v1.2 et les compare (`python tests/verifier_reference_v12.py DOSSIER_V12`) |
| `.gitattributes` | références de test gardées octet pour octet (pas de conversion de fins de ligne) |
| `docs/PLAN_scan.md` | plans des cycles 1 et 2 et leurs relectures |
| `docs/PLAN_rangement.md` | plan du cycle 3 et ses trois relectures |
| `docs/PLAN_regles.md` | plan du cycle 4a (règles) et ses relectures |
| `docs/PLAN_copie.md` | plan du cycle 4b (copie vérifiée), ses relectures et les décisions |
| `docs/ESSAI_REEL_copie.md`, `tests/essai_reel_copie.py` | procédure d'essai réel de la copie sur des copies, et le script qui fabrique la source de test piégée (et corrompt une copie d'essai) |
| `docs/PLAN_perf_copie.md` | plan du cycle 4d (performance de la copie) et sa relecture |
| `docs/PLAN_cycle5a.md` | plan du cycle 5a reconstruit (inventaire, conteneurs, jeux, comparaison) et sa relecture |
| `docs/PLAN_cycle5b.md` | plan du cycle 5b (dédoublonnage décidé après la copie, jeux retirés, récupération, assemblage, copie multi-plans) et sa relecture |
| `tests/test_confidentialite.py` | garde-fou : aucun terme de la liste locale `perso/termes_interdits.txt` dans les fichiers versionnables, et `perso/` jamais versionné |
| `perso/` (**non versionné**) | notes personnelles : rangement cible et propositions de rangement, enchaînement avec la photothèque, liste des termes interdits, copies des documents d'avant l'anonymisation |
| `LISEZMOI.md` | ce document |
| `.gitignore` | liste blanche : seuls le code et la doc sont versionnés |
