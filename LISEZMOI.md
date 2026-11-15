# TriSauvegardes

Remettre de l'ordre dans les « sauvegardes de sauvegardes » : plusieurs copies d'anciens ordinateurs accumulées au fil des années sur des disques externes, parfois les unes dans les autres. But final : une seule sauvegarde, rangée comme un profil Windows (Documents, Images, Vidéos, Téléchargements…).

Le travail se fait par cycles. Étapes disponibles, **toutes en lecture seule sur le disque analysé** :

1. **Analyser** (`scan.py`, v2.1) : structure, régénérable, recouvrement entre sauvegardes.
2. **Préparer le plan de rangement** (`plan.py`, v1.2, cycle 3) : où irait chaque fichier dans une seule sauvegarde rangée comme un profil Windows. **Rien n'est copié, déplacé ni supprimé.**

La copie vérifiée et le ménage viendront aux cycles suivants. Règle intraitable du projet : **aucune perte définitive d'un document d'origine, aucune régression**. Les photos et vidéos seront aussi traitées par la photothèque (TriPhotos) ; elles sont incluses ici pour le rangement.

## Point d'entrée unique

```
python trisauvegardes.py            # assistant : 1. Analyser, 2. Plan de rangement, q. Quitter
python trisauvegardes.py scan …     # mêmes options que scan.py
python trisauvegardes.py plan …     # mêmes options que plan.py
```

`scan.py` et `plan.py` restent lançables directement, avec les mêmes options.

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
   - *Profil utilisateur* : au moins 2 entrées typiques parmi Bureau/Desktop, Documents/Mes documents/My Documents, Téléchargements/Downloads, Images/Pictures/Mes images/My Pictures, Musique/Music/Ma musique/My Music, Vidéos/Videos/Mes vidéos/My Videos, AppData, Favoris/Favorites, Contacts, Saved Games, et le fichier NTUSER.DAT (un lien ou un dossier de ce nom ne compte pas) ;
   - *Copie de disque système* : au moins 2 parmi Windows, Program Files, Program Files (x86), Users, Documents and Settings, ProgramData, $Recycle.Bin, System Volume Information, pagefile.sys, hiberfil.sys, boot.ini, bootmgr, **dont au moins un parmi les 5 premiers** (une racine de disque avec seulement sa corbeille et `System Volume Information` n'est pas une copie système) ;
   - *Image système Windows* (`WindowsImageBackup`), *Historique des fichiers Windows* (`FileHistory`) ;
   - *Nom évocateur* : sauvegarde, backup, save, svg, copie, archive, ancien, old, bkp, bak (mots entiers pour les mots courts), dossiers de plus de 10 Mo ;
   - *Année dans le nom* (1980–2049) : seulement aux deux premiers niveaux, dossiers de plus de 10 Mo (plus bas, ce sont souvent des dossiers de photos).
   
   Puis la liste des fichiers d'image disque ou de logiciel de sauvegarde (`.tib`, `.tibx`, `.vhd`, `.vhdx`, `.wim`, `.gho`, `.mrimg`, `.bkf`, `.iso`), les 100 plus gros.
7. **Recouvrement entre sauvegardes**. Les *unités* sont les sauvegardes du disque, trouvées ainsi : on part de la racine ; un dossier est un *conteneur* s'il est la racine, ou bien, **s'il n'est pas un profil prouvé** (profil strict, voir le plan de rangement, qui contient le fichier `NTUSER.DAT` ou un dossier `AppData` ; des copies « Bureau », « Documents », « Images » posées en vrac dans `Sauvegardes\` ne lui retirent donc pas son rôle de conteneur), s'il a un nom évocateur (voir ci-dessus) ou au moins 2 sous-dossiers nommés par une date (`2020-10-20`, `2023_04`, `202304`…) ; les sous-dossiers d'un conteneur qui ne sont pas eux-mêmes des conteneurs, ni régénérables, sont des unités. Par exemple `Sauvegardes\PC Travail\2020-10-20` et `…\2022-09-26` sont deux unités. Pour chaque unité (≥ 1 Go affichées) : volume utile **distinct** (chaque couple nom + taille compté une fois, hors régénérable), nombre de fichiers distincts, part présente dans **une autre** unité (un doublon à l'intérieur d'une même unité ne compte pas), et l'unité qui la recouvre le plus (« — » si le pourcentage arrondi est inférieur à 1 %). Puis les couples d'unités dont l'une est recouverte à au moins 10 % par l'autre, l'une des deux faisant au moins 1 Go (100 couples au plus), avec le volume commun et le pourcentage de chacune. « Présent » veut dire même nom et même taille : **le contenu n'est pas comparé**. Un fichier présent dans plus de 50 unités (`desktop.ini`, `Thumbs.db`…) compte dans « présent ailleurs » mais pas dans les couples. Non calculé si le scan a été interrompu.
8. **Arborescences probablement identiques** : dossiers qui ont exactement les mêmes noms (casse ignorée) et les mêmes tailles de fichiers à tous les niveaux. **Le contenu n'est pas comparé.** Seuls les dossiers complets (aucune erreur de lecture dessous), non vides, non régénérables et de plus de 10 Mo **utiles** sont pris en compte. Le seuil, le tri et le volume « en trop » se calculent sur le volume utile (hors dossiers régénérables et fichiers système), le plus petit des membres du groupe par prudence ; la part régénérable est indiquée à part (« dont … régénérable non compté ») et le nombre de fichiers l'inclut (« régénérable compris »). Quand deux dossiers sont identiques, leurs sous-dossiers le sont aussi : seul le niveau le plus haut est montré. 50 groupes au plus, triés par volume en trop. Non calculé si le scan a été interrompu.
9. **Les 30 plus gros fichiers.**
10. **Erreurs et liens** : nombre par type, les 200 premières en détail, puis les liens non suivis. Les refus sur `System Volume Information`, `$RECYCLE.BIN`… sont normaux et classés « Dossier système (refus attendu) ».

L'**estimation du volume redondant** (résumé) compte, pour chaque couple (nom en minuscules, taille) vu plusieurs fois, les exemplaires en trop. C'est une indication, pas une preuve : deux fichiers peuvent avoir même nom et même taille sans être identiques. Les fichiers vides et le régénérable (sûr ou à confirmer) sont ignorés.

### `dossiers_AAAAMMJJ_HHMMSS.csv` — tous les dossiers, pour Excel

Séparateur `;`, encodage UTF-8 avec BOM (Excel l'ouvre directement). Colonnes : chemin relatif, profondeur, fichiers et octets du dossier seul, fichiers et octets avec les sous-dossiers, nombre de sous-dossiers, première et dernière année, catégorie dominante, incomplet, régénérable (« sûr : catégorie », « à confirmer : catégorie » ou vide). Un chemin qui commence par `=`, `+`, `-` ou `@` est préfixé d'une apostrophe pour qu'Excel ne l'exécute pas comme une formule.

## Le plan de rangement (`plan.py`)

```
python plan.py                                   # assistant
python plan.py E:\ [--sortie DOSSIER] [--avec-regenerable] [--exceptions FICHIER]
```

| Option | Rôle |
|---|---|
| `racine` | disque ou dossier de sauvegardes (`E:` compris comme `E:\` ; depuis bash, écrire `E:/`) |
| `--sortie DOSSIER` | où écrire le plan (défaut `rapports\` à côté du script). **Refusé s'il est sur le disque analysé** |
| `--avec-regenerable` | planifie aussi le régénérable « sûr » dans `Régénérable\` (par défaut il n'est pas planifié) |
| `--exceptions FICHIER` | fichier texte (UTF-8) : un chemin de dossier illisible accepté par ligne, relatif à la racine ; lignes vides et commençant par `#` ignorées ; seule la fin de ligne est retirée (un espace final compte) ; casse, forme Unicode et sens des barres (`\` ou `/`) indifférents. **Refusé s'il est sur le disque analysé** |

L'assistant pose les mêmes questions, puis rappelle que **le disque est lu deux fois** (durée ≈ 2 × celle du scan).

Codes de sortie : `0` plan complet (ou complet avec réserves), `1` refus ou erreur (aucun plan), `2` plan écrit mais **INCOMPLET**, `130` interrompu (passage 1 : aucun plan ; passage 2 : plan INCOMPLET).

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
  | Détail | `à confirmer`, `renommé`, `fichier système`, `dossier agrégé : <catégorie>`, `dossier illisible`, `conflit de cible` |
  | Cible | chemin cible relatif (vide si pas de copie) |
  | Fichiers | 1, ou le nombre de fichiers d'une ligne agrégée |
- `plan_AAAAMMJJ_HHMMSS.md` (ou `…_INCOMPLET.md`) — statut (COMPLET, COMPLET AVEC RÉSERVES, INCOMPLET + raisons), décisions (fichiers, volume, couverture exacte du scan), répartition par type et origine, branches mixtes (catégories secondaires de plus de 1 Go), fichiers renommés, chemins longs, dossiers illisibles et exceptions, écarts entre passages et conflits.
- **Dernière ligne du CSV : ligne de contrôle** `# FIN DU PLAN`, colonne « Source exacte (hex) » = `FIN` (ce n'est pas de l'hexadécimal : un vrai fichier de ce nom ne peut pas l'imiter) — colonne Décision = statut (`COMPLET`, `COMPLET AVEC RÉSERVES` ou `INCOMPLET`), Taille et Fichiers = totaux du plan, Détail = totaux du scan et version. Le statut voyage ainsi avec le fichier, même renommé ; un CSV sans cette ligne est tronqué et doit être refusé.
- Écriture via des fichiers `.partiel` renommés à la fin, **le rapport d'abord, le CSV en dernier** (jamais de CSV sans rapport) ; **jamais d'écrasement** (suffixe `_1`, `_2`… si le nom existe). En cas d'échec d'écriture, aucun fichier n'est laissé ; en cas de Ctrl+C pendant l'écriture, aucun CSV n'est laissé (un rapport seul a pu l'être).
- Les liens et jonctions non suivis ne sont ni planifiés ni comptés comme fichiers ; leur nombre est rappelé dans le rapport (section 7).

### Invariant de non-perte (testé, et vérifié à chaque exécution)
La somme de la colonne « Fichiers » est le nombre de fichiers du scan et la somme des tailles est son volume ; seules les décisions `régénérable`, `non planifié` et `non planifié (accepté)` sont sans cible ; aucune cible n'apparaît deux fois (sans casse).

## Confidentialité

Les rapports contiennent des **noms de dossiers et de fichiers** (jamais de contenu, d'EXIF ni de position GPS). Ils restent sur le PC : le `.gitignore` fonctionne en liste blanche et ne laisse versionner que le code et la doc. Pour demander de l'aide, coller les sections chiffrées du rapport (1 à 8) suffit en général.

## Limites connues (prochains cycles)

- Aucune empreinte de contenu : « identique » ou « présent ailleurs » veut dire « même nom et même taille ».
- Un fichier renommé entre deux sauvegardes n'est pas reconnu comme présent ailleurs.
- Un disque avec des milliers d'unités (par exemple des centaines de dossiers datés sous un même conteneur) rend la liste des couples longue et l'analyse plus lente.
- Mémoire : environ 800 octets par dossier (soit ≈ 0,8 Go pour 1 million de dossiers), plus une entrée d'environ 20 octets par fichier pendant le scan, puis, pour l'analyse, environ 100 octets par couple (nom, taille) utile distinct. Pour 7 millions de fichiers dont 1,5 million utiles : quelques centaines de Mo.
- Plan de rangement : une empreinte de 8 octets par cible et par dossier cible (≈ 60 à 100 octets chacune en mémoire Python, soit quelques centaines de Mo pour 3 millions de fichiers), en plus du passage 1. Le CSV du plan peut dépasser le million de lignes.
- Les marqueurs (profils, copies système) sont comparés sans casse et après normalisation Unicode NFC.
- Les indices de sauvegarde, d'unité et de régénérable sont des heuristiques : à confirmer à la lecture du rapport.
- Ctrl+C pendant l'analyse qui suit le parcours : le rapport est écrit sans le recouvrement ni les arborescences identiques, marqué « SCAN INTERROMPU ».

## Tests

```
python -m pytest -q
```

Les tests fabriquent des arborescences dans un dossier temporaire. Ils couvrent les cas nominaux (comptes, volumes, catégories, années, arbre, CSV, régénérable, unités et recouvrement), alternatifs (sauvegardes imbriquées, profils, copies système, racine avec seulement sa corbeille, arborescences identiques, casse, noms Unicode ou invalides, dates aberrantes, points d'analyse Windows simulés, `.ts` TypeScript ou vidéo, faux amis « Target », « build », « Cache », « venv » hors contexte, `.git` et `Windows.old` jamais régénérables, doublon interne à une unité, arbre tronqué) et d'erreur (dossier illisible, erreur en cours de lecture, liens et boucles, sortie dans la racine, racine absente, Ctrl+C pendant le parcours ou l'analyse, échec d'écriture, rapports jamais écrasés, aucune ouverture de fichier sous la racine, aucun changement sur le disque). Quelques tests sont propres à Linux ou à Windows et sont ignorés sur l'autre système.

Tests du cycle 3 pour `scan.py` : volume utile des arborescences identiques, masquage « Surtout dans » et frontière de 1 %, `erreur_propre` (dossier, itération, entrée illisible), marqueurs de dossiers, profil strict (positifs et négatifs : fichier de projet, nom standard, liens `NTUSER.DAT`/`AppData`), profil prouvé qui reste une unité, copies en vrac qui n'avalent pas le conteneur `Sauvegardes`, `volumes_utiles` sans fichiers système.

`tests/test_plan.py` couvre le plan : rangement nominal (profils, dossiers standard, projets avec node_modules et .svn, copie de Windows, pagefile, dossiers de passage, unités sans profil, hors sauvegarde), unité qui est un profil, profil sous un nom de sauvegarde, racine jamais profil, plusieurs profils et `Windows.old`, profil imbriqué dans Documents, faux profils (site web, `Mes documents` d'XP), catégorie dominante hors régénérable et hiberfil, branches mixtes, `--avec-regenerable`, unité nommée « Hors sauvegarde », collisions d'origines, assainissement des noms (caractères interdits, noms réservés, espace ou point final, `Icon\r`, non encodables, 255 caractères), collisions sans casse, réversibilité de la colonne hexadécimale, chemins longs, noms NFD ; et les erreurs : passage 1 interrompu (aucun plan), fichier ajouté, taille changée, dossier apparu ou disparu entre les passages, dossier illisible puis accepté par exception, régénérable illisible sans double comptage, Ctrl+C au passage 2, sortie sur le disque, aucune ouverture de fichier et aucun changement sur le disque, jamais d'écrasement, plan reproductible, échec d'écriture, codes de sortie, assistant et point d'entrée unique. Ajoutés après les relectures du code : île `Windows.old` dans la corbeille (pas de double comptage, jamais dans `Régénérable\`), charge de 3 000 unités datées, longueur UTF-16, `CONIN$`/`CONOUT$`, conteneur sans unité, profil de test sous un projet, Ctrl+C pendant la publication, origines ne différant que par la casse, exceptions sur le disque refusées et espace final, liens signalés, et **12 arborescences aléatoires** (profils, projets, régénérable, îles, copies système, noms bizarres) avec et sans `--avec-regenerable`. Chaque test lit et vérifie la ligne de contrôle du CSV et l'invariant de non-perte quand il s'applique.

## Contenu du dépôt

| Fichier | Rôle |
|---|---|
| `trisauvegardes.py` | point d'entrée unique (assistant, commandes `scan` et `plan`) |
| `scan.py` | l'analyse |
| `plan.py` | le plan de rangement |
| `tests/test_scan.py`, `tests/test_plan.py` | tests automatisés |
| `docs/PLAN_scan.md` | plans des cycles 1 et 2 et leurs relectures |
| `docs/PLAN_rangement.md` | plan du cycle 3 et ses trois relectures |
| `LISEZMOI.md` | ce document |
| `.gitignore` | liste blanche : seuls le code et la doc sont versionnés |
