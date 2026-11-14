# TriSauvegardes

Remettre de l'ordre dans les « sauvegardes de sauvegardes » : plusieurs copies d'anciens ordinateurs accumulées au fil des années sur des disques externes, parfois les unes dans les autres. But final : une seule sauvegarde, rangée comme un profil Windows (Documents, Images, Vidéos, Téléchargements…).

Le travail se fait par cycles : **scanner → lire le rapport → affiner le scan**. Ce dépôt ne contient pour l'instant que l'étape 1 : `scan.py`, l'analyse de structure.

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

| Option | Rôle |
|---|---|
| `racine` | disque ou dossier à analyser. `E:` est compris comme `E:\` |
| `--sortie DOSSIER` | où écrire les rapports. **Refusé s'il est sur le disque analysé** |
| `--profondeur N` | nombre de niveaux de l'arbre dans le rapport (≥ 1, défaut 3) |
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

1. **Résumé** : fichiers, dossiers, volume, période, liens, erreurs, estimation du volume redondant.
2. **Types de fichiers** : par catégorie (Photos, Vidéos, Audio, Documents, Archives, Images disque / sauvegardes, Programmes / système, Autres) et les 25 premières extensions, en nombre et en volume.
3. **Volume par année** de modification. Les dates avant 1980 ou après l'an prochain sont regroupées en « date aberrante ».
4. **Arborescence** jusqu'à la profondeur choisie : pour chaque dossier, volume, nombre de fichiers, période et catégorie dominante. Au plus 15 sous-dossiers par niveau (les plus gros), le reste regroupé en « … n autres dossiers ». `[incomplet]` signale un dossier dont une partie n'a pas pu être lue.
5. **Sauvegardes repérées**, avec la colonne « Dans » qui montre l'imbrication (sauvegarde dans une sauvegarde). Indices utilisés :
   - *Profil utilisateur* : au moins 2 sous-dossiers typiques (Bureau/Desktop, Documents/Mes documents, Téléchargements/Downloads, Images/Pictures, Musique/Music, Vidéos/Videos, AppData, Favoris, Contacts, Saved Games, NTUSER.DAT) ;
   - *Copie de disque système* : au moins 2 parmi Windows, Program Files, Program Files (x86), Users, Documents and Settings, ProgramData, $Recycle.Bin, System Volume Information, pagefile.sys, hiberfil.sys, boot.ini, bootmgr ;
   - *Image système Windows* (`WindowsImageBackup`), *Historique des fichiers Windows* (`FileHistory`) ;
   - *Nom évocateur* : sauvegarde, backup, save, svg, copie, archive, ancien, old, bkp, bak (mots entiers pour les mots courts), dossiers de plus de 10 Mo ;
   - *Année dans le nom* (1980–2049) : seulement aux deux premiers niveaux, dossiers de plus de 10 Mo (plus bas, ce sont souvent des dossiers de photos).
   
   Puis la liste des fichiers d'image disque ou de logiciel de sauvegarde (`.tib`, `.tibx`, `.vhd`, `.vhdx`, `.wim`, `.gho`, `.mrimg`, `.bkf`, `.iso`), les 100 plus gros.
6. **Arborescences probablement identiques** : dossiers qui ont exactement les mêmes noms (casse ignorée) et les mêmes tailles de fichiers à tous les niveaux. **Le contenu n'est pas comparé.** Seuls les dossiers complets (aucune erreur de lecture dessous), non vides et de plus de 10 Mo sont pris en compte. Quand deux dossiers sont identiques, leurs sous-dossiers le sont aussi : seul le niveau le plus haut est montré. 50 groupes au plus, triés par volume en trop. Non calculé si le scan a été interrompu.
7. **Les 30 plus gros fichiers.**
8. **Erreurs et liens** : nombre par type, les 200 premières en détail, puis les liens non suivis. Les refus sur `System Volume Information`, `$RECYCLE.BIN`… sont normaux et classés « Dossier système (refus attendu) ».

L'**estimation du volume redondant** (résumé) compte, pour chaque couple (nom en minuscules, taille) vu plusieurs fois, les exemplaires en trop. C'est une indication, pas une preuve : deux fichiers peuvent avoir même nom et même taille sans être identiques. Les fichiers vides sont ignorés.

### `dossiers_AAAAMMJJ_HHMMSS.csv` — tous les dossiers, pour Excel

Séparateur `;`, encodage UTF-8 avec BOM (Excel l'ouvre directement). Colonnes : chemin relatif, profondeur, fichiers et octets du dossier seul, fichiers et octets avec les sous-dossiers, nombre de sous-dossiers, première et dernière année, catégorie dominante, incomplet. Un chemin qui commence par `=`, `+`, `-` ou `@` est préfixé d'une apostrophe pour qu'Excel ne l'exécute pas comme une formule.

## Confidentialité

Les rapports contiennent des **noms de dossiers et de fichiers** (jamais de contenu, d'EXIF ni de position GPS). Ils restent sur le PC : le `.gitignore` fonctionne en liste blanche et ne laisse versionner que le code et la doc. Pour demander de l'aide, coller les sections chiffrées du rapport (1 à 6) suffit en général.

## Limites connues (prochains cycles)

- Les recouvrements **partiels** entre sauvegardes (la sauvegarde B contient la A plus d'autres fichiers) ne sont pas détectés : seules les arborescences strictement identiques le sont.
- Aucune empreinte de contenu : « identique » veut dire « mêmes noms et mêmes tailles ».
- Mémoire : environ 100 octets par couple (nom, taille) distinct pour l'estimation de redondance, soit quelques centaines de Mo au pire pour plusieurs millions de fichiers.
- Les indices de sauvegarde sont des heuristiques : à confirmer à la lecture du rapport.

## Tests

```
python -m pytest -q
```

Les tests fabriquent des arborescences dans un dossier temporaire. Ils couvrent les cas nominaux (comptes, volumes, catégories, années, arbre, CSV), alternatifs (sauvegardes imbriquées, profils, copies système, arborescences identiques, casse, noms Unicode ou invalides, dates aberrantes, points d'analyse Windows simulés) et d'erreur (dossier illisible, erreur en cours de lecture, liens et boucles, sortie dans la racine, racine absente, Ctrl+C, échec d'écriture, rapports jamais écrasés, aucune ouverture de fichier sous la racine, aucun changement sur le disque). Quelques tests sont propres à Linux ou à Windows et sont ignorés sur l'autre système.

## Contenu du dépôt

| Fichier | Rôle |
|---|---|
| `scan.py` | le scan (point d'entrée unique) |
| `tests/test_scan.py` | tests automatisés |
| `docs/PLAN_scan.md` | plan de la v1 et sa relecture hostile |
| `LISEZMOI.md` | ce document |
| `.gitignore` | liste blanche : seuls le code et la doc sont versionnés |
