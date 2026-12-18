# Plan du cycle 5a reconstruit — inventaire, conteneurs, jeux, comparaison de deux disques

*18 décembre 2026, version 1. Ce plan remplace `docs/PLAN_cycle5a.md` du 19/11, perdu avec son code (commit `7f3d933`, jamais poussé). Il repart de `84306c5` (cycle 4b). Le cahier des charges et les chiffres de référence viennent de l'État d'avancement du 19/11. Là où le texte du 19/11 ne dit pas comment une chose était faite, ce plan fait un choix explicite et le signale (« choix 2026-12 »).*

## 1. But

1. **scan.py 2.3** écrit, en plus du rapport et du tableau des dossiers, l'**inventaire de tous les fichiers** du disque. Il reconnaît aussi les conteneurs du MyBook (`Trié`, `A trier`, `*.swstor`) et les jeux installés (« à confirmer »). Enfin, il distingue un dossier illisible lui-même d'un dossier qui n'est incomplet qu'à cause d'un sous-dossier.
2. **plan.py 1.5** inscrit la version du scan dans la ligne de contrôle du plan.
3. **comparer.py 1.0** compare les inventaires de deux disques : ce qui est présent sur l'un et absent de l'autre, par nature, par unité, et le volume estimé de la structure finale.
4. **trisauvegardes.py** : une étape 7, « Comparer deux disques ».

Tout reste en lecture seule sur les disques analysés. `comparer.py` ne touche à aucun disque : il ne lit que deux inventaires sur le PC.

## 2. Garde-fous (inchangés, et vérifiés par des tests)

- Aucun fichier du disque scanné n'est ouvert (`os.scandir` + `stat` seulement). Le test qui interdit `open` sous la racine reste en place, inventaire compris.
- Rien n'est écrit sur le disque scanné : l'inventaire va dans le dossier de sortie, refusé s'il est sur ce disque, et ses fichiers temporaires aussi.
- Les rapports et l'inventaire ne sont jamais écrasés (création exclusive, temporaire puis renommage).
- Aucune lecture de contenu, d'EXIF ni de vignette. L'inventaire ne contient que des chemins, des noms, des tailles, des dates, des catégories et des étiquettes. Il reste sur le PC (`.gitignore` en liste blanche).
- Bibliothèque standard seulement, Python 3.10 ou plus.

## 3. scan.py 2.3

### 3.1 Inventaire de tous les fichiers

**Fichier** : `fichiers_AAAAMMJJ_HHMMSS.csv.gz` (suffixé `_PARTIEL` si le scan a été interrompu), à côté de `scan_….md` et `dossiers_….csv`. Il est en UTF-8 sans BOM, compressé en gzip (niveau 6), avec `;` comme séparateur et les guillemets CSV standard. Les noms contenant `;`, des guillemets ou des retours à la ligne restent donc intacts.

**Colonnes** (première ligne) : `Dossier;Nom;Taille;Modifié (ns);Catégorie;Régénérable;Unité`
- `Dossier` : chemin du dossier relatif à la racine (vide pour la racine), séparateur `\`, mis au propre par `sur()`.
- `Nom` : nom du fichier, mis au propre par `sur()`. **Aucune neutralisation « formule Excel »**, qui fausserait les noms : ce fichier est fait pour les programmes, pas pour Excel. Le LISEZMOI le dit.
- `Taille` : en octets. `Modifié (ns)` : `st_mtime_ns`.
- `Catégorie` : celle du rapport (Photos, Vidéos, Code / développement…).
- `Régénérable` : `sûr : <catégorie>`, `à confirmer : <catégorie>` ou vide. Un fichier système isolé (pagefile, .dmp) vaut `sûr : Fichiers système…`.
- `Unité` : chemin relatif de l'unité qui contient le fichier (section 7 du rapport), ou vide.

**Ligne de contrôle** (dernière ligne) : `# FIN DE L'INVENTAIRE;FIN;<fichiers>;<octets>;<json>;<statut>`
- Le `json` contient `{"format": 1, "scan": "2.3", "racine": "...", "debut": "...", "identite": {serie, fs, dans_volume, sep}}`. L'identité vient de `plan.identite_volume`, réduite aux champs stables, importée à la demande pour éviter l'import circulaire.
- `statut` : `COMPLET`, `AVEC ERREURS (<n> dossiers illisibles)` ou `INTERROMPU`. Les refus attendus sur les dossiers système (`System Volume Information`, `$RECYCLE.BIN`…) ne comptent pas comme erreurs.
- Les totaux sont recomptés par `comparer.py`, qui refuse un inventaire dont les lignes ne correspondent pas.

**Fabrication, en deux passages, sans mémoire supplémentaire** (choix 2026-12) :
1. Pendant le parcours, `scanner(racine, …, brut=<fichier>)` écrit une ligne brute par fichier (numéro du dossier, nom, taille, date) dans un temporaire gzip **dans le dossier de sortie**. Sans `brut` (cas de `plan.py`), rien ne change, ni en vitesse ni en résultat.
2. Après l'étiquetage et le calcul des unités, `ecrire_rapports` relit le temporaire et écrit l'inventaire définitif. Le chemin du dossier est calculé une fois par dossier, car les lignes d'un même dossier se suivent. Le temporaire est ensuite supprimé : c'est un fichier de l'outil, sur le PC.
- Les fichiers de taille 0 sont inventoriés : ils comptent dans les totaux, mais `comparer.py` les ignore.
- **Ctrl+C** : l'inventaire est écrit quand même, avec le statut `INTERROMPU`, le suffixe `_PARTIEL` et la colonne `Unité` vide. Un Ctrl+C pendant l'écriture de l'inventaire efface les temporaires, et le rapport `.md` est tout de même écrit en premier.
- `analyser_fichiers` garde l'unité de chaque dossier (`res.unite_de`, un entier par dossier).

### 3.2 Conteneurs par nom

`_est_conteneur` reconnaît en plus, sauf pour un profil prouvé (règle actuelle, qui passe en premier) :
- les dossiers nommés `Trié`, `Trie`, `À trier` ou `A trier`, comparés en minuscules, en NFC et sans accent ;
- les dossiers dont le nom finit par `.swstor` (WD SmartWare).

**Effet** : leurs sous-dossiers deviennent des unités (`Trié\Jeux`, `Trié\Documents`, `A trier\Downloads`…). C'est ce qui donnait les recouvrements internes du 19/11, par exemple « `A trier\Downloads` à 97 % dans `Trié\Téléchargements` ».

**Attention** : `plan.py` se sert aussi de `_est_conteneur` pour nommer les origines. Le plan de `D:\Sauvegardes\` ne doit pas changer. C'est vérifié à l'essai réel (§7, étape 5).

### 3.3 Jeux installés : « à confirmer »

Nouvelle catégorie de régénérable **`Jeux installés`**, niveau *à confirmer*. Elle est signalée dans le rapport et dans l'inventaire, et ne retire rien du plan. Choix 2026-12 : la reconnaissance se fait par nom exact de dossier, avec un sous-dossier exigé quand le nom seul est trop banal.

| Dossier (minuscules, NFC) | Condition |
|---|---|
| `steamlibrary`, `steamapps` | aucune |
| `steam` | contient un sous-dossier `steamapps` |
| `battle.net`, `riot games`, `league of legends` | aucune |
| `galaxyclient`, `total_war_arena`, `osu!`, `ubisoft game launcher` | aucune |
| `edlaunch` | aucune |
| `frontier` | contient un sous-dossier `edlaunch` ou `elite dangerous*` |

- **Jamais étiquetés** (décision du 18-19/11, avec un test dédié) : `jeuGameJam2017`, `Jeux GameCube`, `cdimages`, `PlayStation`, `Pokémon Gemme`, `Pokemon prism`, `BeebEm`, `PeterPan`, `Jurassic Park Operation Genesis`, `GarryTopper`, `Paradox Interactive`.
- **Les règles d'héritage ne changent pas** : sous une copie système, `Program Files\Steam` reste *sûr* (« Windows et programmes ») ; sous un jeu *à confirmer*, un cache peut devenir *sûr*.
- **Référence** : `Trié\Jeux` du MyBook, environ 1,1 To classé « à confirmer » (SteamLibrary 1 033 Go et Battle.net 69 Go).

### 3.4 Colonne « Incomplet » : `oui` ou `hérité`

Dans `dossiers_….csv` :
- `oui` : le dossier lui-même n'a pas pu être lu entièrement (`erreur_propre`, ou jamais listé) ;
- `hérité` : il n'est incomplet qu'à cause d'un sous-dossier ;
- vide : il est complet.

L'arbre du rapport garde `[incomplet]`, avec la même distinction : `[incomplet]` ou `[incomplet : sous-dossier]`.

### 3.5 Rapport

- L'en-tête indique `scan.py v2.3`.
- Le résumé ajoute une ligne « Inventaire : `fichiers_….csv.gz` (n fichiers) ».
- La section 5 ajoute la ligne « Jeux installés » et ses principaux dossiers.
- La section 7 tient compte des nouveaux conteneurs.

## 4. plan.py 1.5

- `VERSION = "1.5"`.
- La ligne de contrôle (colonne Détail) devient `scan : <n> fichiers, <octets> octets ; scan.py <version> ; plan.py 1.5[ ; règles : …]`.
- `copie.py` ne lit pas la colonne Détail (vérifié dans `lire_plan`). Les plans 1.4 et 1.5 sont donc acceptés tous les deux, et un test le prouve pour chacun.
- **Conséquence assumée** : deux plans du même disque faits avec des versions différentes ne sont plus identiques octet pour octet. L'exigence 2 du ménage (plan reproductible) se vérifie donc avec les mêmes versions. Le LISEZMOI le dit.

## 5. comparer.py 1.0

**Utilisation**
```
python comparer.py                                   # assistant : choisit A et B parmi les inventaires de rapports\
python comparer.py INVENTAIRE_A INVENTAIRE_B [--sortie DOSSIER] [--seuil-absent 5]
```

**Lecture et refus**
- Il faut l'en-tête attendu, des lignes complètes, une ligne de contrôle aux totaux exacts et le format 1.
- Il refuse :
  - un inventaire tronqué ou `INTERROMPU` ;
  - deux fois le même fichier (même SHA-256) ;
  - un fichier qui n'est pas un inventaire ;
  - un problème d'encodage ou de CSV.
- Il accepte un inventaire `AVEC ERREURS`, mais le rapport est titré « comparaison partielle » et liste les dossiers illisibles de chaque côté. Un fichier illisible peut en effet passer pour absent.
- Deux inventaires du même disque (même série et même racine) sont acceptés, avec un avertissement : c'est utile pour voir ce qui a changé.

**Clé et base**
- **Clé** : le nom du fichier en minuscules et en NFC, plus la taille, condensés par BLAKE2b sur 8 octets. Les noms venus d'un Mac (NFD) et la casse sont donc ignorés. La fonction de clé, `scan.cle_fichier(nom, taille)`, est partagée avec le cycle 5b (dédoublonnage).
- **Base de comparaison** (choix 2026-12, déduit des chiffres du 19/11) : les fichiers de taille non nulle, **hors régénérable « sûr »**. Les jeux et le reste du « à confirmer » sont inclus et ventilés à part.
- **« Présent dans B »** : la clé existe quelque part dans la base de B. Chaque fichier de A compte, y compris ses doublons internes. Le volume distinct est donné à côté. Le **contenu n'est pas vérifié** et le rapport le dit.

**Mémoire et vitesse**
- Il garde les clés de chaque base dans un `array('Q')` trié et cherche avec `bisect`, ce qui fait environ 8 octets par fichier.
- Pendant le tri, il faut environ 250 Mo de plus pour 6,7 millions de fichiers.
- Il fait deux passages par inventaire.

**Rapport `comparaison_AAAAMMJJ_HHMMSS.md`**
1. **Les deux inventaires** : racine, date du scan, identité, statut, fichiers, volume, base, utile.
2. **A vers B** : volume de la base de A présent dans B, et absent. Ventilation des absents : jeux installés, autre « à confirmer », puis chaque catégorie de l'utile (vidéos, photos…).
3. **B vers A** : la même chose dans l'autre sens.
4. **Par unité**, de chaque côté : volume de base, part présente de l'autre côté (en %), classées par volume. La liste « **n'existe que sur A** » regroupe les unités de plus de 1 Go dont moins de `--seuil-absent` % (5 % par défaut) existe dans B.
5. **Volume estimé de la structure finale** :
   - en gardant tout : utile A + utile B ;
   - sans doublons : volume des clés distinctes de l'utile A ∪ B ;
   - les deux hors jeux et hors régénérable, et dits « estimation sans lecture du contenu ».
6. **Limites** : nom + taille, dossiers illisibles, dates non utilisées.

**Autres sorties**
- `comparaison_…_unites.csv` : une ligne par unité, avec Côté, Unité, Base, Présent de l'autre côté et %. Il est en UTF-8 avec BOM, les formules neutralisées, pour Excel.
- Rien n'est jamais écrasé. Un journal par commande via `journal_cmd`. `comparer.py` n'écrit que dans `--sortie`.

## 6. trisauvegardes.py

- Ajout de `"7": ("comparer", "Comparer deux disques (à partir de leurs inventaires)", comparer.main)` et de la commande `python trisauvegardes.py comparer …`.
- L'assistant liste les `fichiers_*.csv.gz` de `rapports\` avec leur racine et leur date, puis fait choisir A et B.

## 7. Essai réel (sur ta machine)

Les chiffres de référence viennent de l'État d'avancement du 19/11. **Le code du 19/11 n'existant plus, un écart n'est pas forcément une erreur.** Chaque écart est expliqué, jamais « corrigé » pour coller au chiffre. Tolérance d'office : ±2 % sur les volumes dérivés (utile, base, présents, absents). Les comptes de fichiers doivent être **exacts** si le disque n'a pas changé.

0. **Préparation**
   - **Recréer `regles_D_Sauvegardes.csv`** : les 53 règles de `regles_D.csv`, sans le préfixe `Sauvegardes\` de la colonne Source. Toutes les sources commencent par ce préfixe : le script de conversion refuse toute ligne qui ne le porte pas.
   - **Retrouver le plan de référence** du 15/11 : `plan_20261115_164714.csv`, dans `reprise-usb\Perso\TriSauvegardes\rapports\`, fait avant l'ajout des deux règles « Projets vidéo ».
1. **Tests Windows** : `python -m pytest`. Référence du 19/11 : 359 réussis et 16 ignorés, mais le nouveau compte sera différent.
2. **Scan du MyBook** (`E:\`, environ 15 min). Références :
   - 1 572 008 fichiers ; 3,0 To ; utile 1,9 To ; doublons internes 526 Go ;
   - `Trié\Jeux` : environ 1,1 To « à confirmer » ;
   - recouvrements : `Sauvegarde PC Alex 11-01-2018\Documents` à 100 % dans `Trié\Documents`, `A trier\Downloads` à 97 % dans `Trié\Téléchargements`, `alex tera dde 17-10-2020` à 72 % dans `Travaux aménagement`, `Sauvegarde MSI…\Multimedia` et `A trier\Stockage` à 63 % ;
   - 112 924 fichiers datés de 1985 ;
   - inventaire d'environ 21 Mo.
3. **Scan de `D:\Sauvegardes\`** (environ 70 min). Références :
   - 6 710 431 fichiers ; 804 Go ; utile 547 Go ; doublons internes 30 Go ;
   - inventaire d'environ 84 Mo.
   - **Si `D:\Sauvegardes\` a changé depuis le 19/11**, le compte de fichiers diffère : on le constate et on le note.
4. **Comparaison** du MyBook (A) et de `D:\Sauvegardes\` (B). Références :
   - A vers B : 118 Go présents (4 %), environ 2,9 To absents, dont environ 1,1 To de jeux et 664 Go de vidéos ;
   - B vers A : 62 Go présents (10 %), essentiellement `PC IUT` (27 Go sur 29), environ 544 Go absents ;
   - n'existent que sur B : `PC EntrepriseA` (178 Go), `PC Proche` (82 Go), `Travaux jardin` (153 Go) ; n'existent que sur A : `A trier\Sauvegardes` (415 Go), `Alex DDE` (122 Go), `Travaux aménagement` (environ 270 Go) ;
   - `alex tera dde 17-10-2020` n'est pas une copie de B ;
   - structure finale : environ 2,5 To en gardant tout, environ 1,9 To sans doublons.
5. **Plan** : `plan.py D:\Sauvegardes\ --regles regles_D_Sauvegardes.csv`. Références :
   - COMPLET, 6 710 431 fichiers, 0 non classé ;
   - **cibles identiques** à celles du plan de référence du 15/11, sauf les 10 652 fichiers des deux règles « Projets vidéo ». L'outil de comparaison, `tests/comparer_plans_reference.py`, retire le préfixe `Sauvegardes\` des sources de la référence avant de comparer ;
   - seule la colonne Détail peut changer, par exemple « à confirmer » sur un jeu. La liste des lignes concernées est relue.
6. **Cas d'erreur réel** : `plan.py D:\Sauvegardes\ --regles regles_D.csv` doit être **refusé** (« source absente du scan » sur les 53 lignes), sans produire de plan.
7. **Contrôle à blanc** (`copie.py controler`) du plan de l'étape 5 : il doit accepter un plan 1.5.

## 8. Tests automatisés

**Cas nominaux**
- Inventaire : une ligne par fichier, avec les bonnes colonnes ; totaux et ligne de contrôle ; étiquettes ; unités ; noms avec `;`, guillemets, retour à la ligne, accents, NFD, caractère non décodable.
- Conteneurs `Trié`, `A trier`, `À trier`, `*.swstor`, et leurs unités.
- Jeux : chaque nom du tableau ; `steam` et `frontier` avec leur sous-dossier exigé.
- `Incomplet` : `oui`, `hérité` et vide.
- `plan.py` 1.5 : la ligne de contrôle porte les deux versions ; `copie.py` lit un plan 1.4 et un plan 1.5.
- `comparer.py` : présent et absent dans les deux sens ; ventilation par nature ; unités ; « n'existe que sur » ; structure finale ; volume distinct.
- Menu, étape 7.

**Cas alternatifs**
- Profil prouvé nommé `Trié` : il reste une unité.
- `steam` sans `steamapps`, ou `frontier` seul : non étiquetés.
- Tous les jeux gardés : non étiquetés.
- Jeu sous une copie système : *sûr*.
- Fichiers vides ignorés par la comparaison ; régénérable *sûr* exclu.
- Casse et NFC/NFD ignorés ; doublons internes comptés et distincts.
- Inventaire `AVEC ERREURS` : « comparaison partielle ».
- Même disque deux fois : avertissement.
- Racine vide.
- `plan.py` inchangé quand `scanner` est appelé sans `brut`.

**Cas d'erreur**
- **Aucun `open` sous la racine**, inventaire compris.
- Inventaire jamais écrit sur le disque scanné ; temporaires effacés après un succès, un Ctrl+C ou une erreur d'écriture.
- Ctrl+C : `_PARTIEL`, statut `INTERROMPU`, refusé par `comparer.py`.
- `comparer.py` refuse :
  - un inventaire tronqué ;
  - des totaux faux ;
  - le mauvais en-tête ou un format inconnu ;
  - le même fichier deux fois ;
  - un gzip abîmé ;
  - un fichier absent ;
  - une sortie impossible à écrire.
- Rapport de comparaison jamais écrasé.

**Contrôle par mutation** des nouvelles gardes : refus de `comparer.py`, conditions des jeux, conteneurs, statut de l'inventaire. Objectif : toute mutation survivante est expliquée.

## 9. Relecture hostile du plan (18/12) et corrections déjà intégrées

1. **L'inventaire en mémoire ferait exploser la RAM** (6,7 millions de noms). → Il est écrit en flux dans un temporaire sur le PC, puis réécrit (§3.1).
2. **Écrire l'inventaire depuis `scanner` ralentirait `plan.py`**, qui rescanne. → L'écriture n'a lieu que si `brut` est fourni, et un test prouve que `plan.py` est inchangé.
3. **Neutraliser les formules Excel abîmerait les noms**, et donc la comparaison. → Pas de neutralisation dans l'inventaire. Le CSV des unités de la comparaison, lui, est fait pour Excel et reste neutralisé.
4. **`hash()` de Python change d'une exécution à l'autre.** → BLAKE2b, déterministe, rend les rapports reproductibles. Le risque de collision sur 64 bits est d'environ 2 sur un million pour 8 millions de clés, négligeable devant les limites du « nom + taille ».
5. **`steam`, `frontier` : des noms trop banals**, qui pourraient être des dossiers à toi. → Un sous-dossier caractéristique est exigé. De toute façon, « à confirmer » n'enlève rien du plan.
6. **Les nouveaux conteneurs pourraient changer les origines du plan de `D:`.** → La comparaison des cibles avec la référence du 15/11 est un critère bloquant (§7, étape 5).
7. **Un inventaire tronqué (Ctrl+C, disque plein) lu comme complet** ferait croire à des absents. → Ligne de contrôle, totaux recomptés, refus du `PARTIEL`.
8. **Une partie illisible fait croire à des absents.** → Statut `AVEC ERREURS`, rapport « partiel » avec la liste des dossiers illisibles.
9. **Les chiffres du 19/11 ont des bases différentes** : environ 3,0 To pour le MyBook (presque tout), environ 606 Go pour le 1 To (hors régénérable sûr). → On choisit explicitement « hors régénérable sûr », ce qui redonne bien 62 + 544 ≈ 606 Go. Les écarts restants sont expliqués à l'essai réel plutôt que forcés.
10. **`D:\Sauvegardes\` a pu bouger depuis le 19/11.** → Les comptes exacts ne sont exigés que si le disque n'a pas changé. Sinon, on constate et on explique l'écart.
11. **Import circulaire scan ↔ plan pour l'identité du disque.** → Import à la demande dans `ecrire_rapports`.
12. **La place sur le PC** : temporaire et inventaire font environ 2 × 100 Mo pour `D:`. Négligeable, mais le message d'erreur de place reste clair.
13. **La racine du MyBook (`E:\`) contient `System Volume Information`**, toujours refusé. Avec la règle naïve, son inventaire serait toujours `AVEC ERREURS`, et chaque comparaison « partielle ». → Les refus attendus (« Dossier système (refus attendu) ») ne comptent pas dans le statut. Ils sont signalés à part dans la ligne de contrôle, et un test le vérifie.

## 10. Hors périmètre (cycle 5b et suivants)

- Le dédoublonnage et sa décision ; le plan à plusieurs sources (disque de 1 To et MyBook) ; le squelette et les règles du MyBook ; le message « racine probablement fausse ».
- La performance de `copie.py` : travail du 16/11, à relire après ce cycle.
- `corbeille_4To.csv` : il se refait par un filtre de l'inventaire (`Dossier` commençant par `$RECYCLE.BIN`), sans code dédié.

## 11. Livraison

- Code, tests, `docs/PLAN_cycle5a.md` (ce fichier) et LISEZMOI complet, mis à jour : nouvelles sorties, étape 7, inventaire, comparaison, limites. On revérifie que rien n'est perdu dans le LISEZMOI.
- Après l'essai réel : tu fais le commit (auteur Cetroizel, sans mention d'outil), puis **`git push` tout de suite**.

## 12. Code (18/12) : écarts assumés avec ce plan, relecture hostile, mutations

**Écarts assumés**
- **§3.2, conteneurs** : un dossier qui **contient** un `Trié` ou un `A trier` est lui aussi un conteneur. Sans cela, avec `WD SmartWare.swstor\<nom du PC>\Trié`, l'unité s'arrêtait à `<nom du PC>` et les recouvrements internes du MyBook (`A trier\Downloads` dans `Trié\Téléchargements`…) disparaissaient. À vérifier à l'essai réel : la section 7 du scan du MyBook doit montrer les unités `…\Trié\…` et `…\A trier\…`.
- **§3.5, rapport** : le résumé du rapport ne nomme pas l'inventaire, qui est écrit après lui. Son chemin est affiché à l'écran, donc aussi dans le journal de la commande.
- **§3.1, Ctrl+C** : le premier Ctrl+C est différé à l'entrée suivante, pour que le fichier compressé ne soit jamais coupé au milieu d'une ligne. Un deuxième Ctrl+C arrête tout de suite. Le gestionnaire d'origine est toujours rétabli.
- **§5, inventaire `AVEC ERREURS`** : la ligne de contrôle porte la liste des dossiers illisibles (200 au plus) et leur nombre, que `comparer.py` recopie dans le rapport.

**Relecture hostile du code : constats corrigés, chacun couvert par un test**
1. **PC plein pendant le scan** : une erreur d'écriture du temporaire faisait planter tout le scan, soit une heure de perdue sur `D:`. → Le scan continue sans inventaire, le rapport et le tableau des dossiers sont écrits, le temporaire est effacé, et la commande rend le code 1 avec un message clair.
2. **Temporaire tenu ouvert** : `gzip.open` sur un descripteur ne ferme pas le fichier sous-jacent. Sous Windows, le temporaire n'aurait pas pu être effacé, et sa fin n'aurait pas été garantie écrite avant la relecture. → `_FichierBrut` ferme tout, dans l'ordre, même en cas d'erreur.
3. **`.gitignore` en liste blanche** : `comparer.py` n'y figurait pas, et il **n'aurait pas été committé**. → Il est ajouté.
4. **Tests sous Windows** : un guillemet est interdit dans un nom de fichier Windows. → Ce cas est limité à Linux, comme le retour à la ligne.

**Contrôle par mutation** des nouvelles gardes : chaque condition est remplacée par « jamais » ou « toujours », puis les tests du cycle sont relancés, sans bytecode en cache. Résultat : **37 mutations, 36 détectées**. La survivante est une double protection : la largeur des lignes du temporaire est aussi contrôlée par le découpage en 6 champs, qui lève la même erreur. Deux mutations avaient d'abord survécu ; leurs tests ont été resserrés :
- le refus « scan INTERROMPU » avait le même texte que le refus « statut inconnu » ;
- rien ne distinguait le 2ᵉ Ctrl+C immédiat d'un arrêt au fichier suivant.

## 13. Essai réel du 18/12 (PC du boulot, Windows 11, Python 3.12) : validé

| Étape | Résultat | Référence du 19/11 |
|---|---|---|
| Tests Windows | 407 réussis, 20 ignorés (après correction de deux tests, voir plus bas) | 359 / 16 avec l'ancien code |
| Scan du MyBook (`E:\`, 9 min) | **1 572 008 fichiers**, 3,0 To ; utile 1,9 To ; doublons 518,3 Go ; jeux « à confirmer » 1,1 To ; 112 924 fichiers de 1985 ; inventaire `COMPLET` (seul refus : `System Volume Information`, attendu) | 1 572 008 ; 3,0 To ; 1,9 To ; 526 Go ; 1,1 To ; 112 924 |
| Recouvrements internes du MyBook | `…\Sauvegarde PC Alex 11-01-2018\Documents` à 100 % dans `Trié\Documents` ; `A trier\Downloads` à 97 % dans `Trié\Téléchargements` ; `alex tera dde 17-10-2020` à 72 % dans `Travaux aménagement` ; `Multimedia` / `A trier\Stockage` à 63 % | identiques |
| Scan de `D:\Sauvegardes\` (63 min) | **6 710 431 fichiers**, 804,4 Go ; utile 546,5 Go ; doublons 30,0 Go ; 0 erreur | 6 710 431 ; 804 Go ; 547 Go ; 30 Go |
| Comparaison (4 min) | A vers B : **117,8 Go présents (4 %)**, 2,9 To absents, dont 1,1 To de jeux (`Trié\Jeux`) et 663,9 Go de vidéos (`Trié\Vidéos`) ; B vers A : **62,1 Go (10 %)**, **544,0 Go absents** ; `PC IUT` présent à 93 % ; structure finale 2,4 To, 1,8 To sans doublons | 118 Go (4 %), 2,9 To, 1,1 To, 664 Go ; 62 Go (10 %), 544 Go ; `PC IUT` 27/29 Go ; environ 2,5 et 1,9 To |
| Plan `D:\Sauvegardes\ --regles regles_D_Sauvegardes.csv` (9 min) | **COMPLET, 6 710 431 fichiers, 0 non classé** | identique |
| Cibles comparées au plan de référence du 15/11 | 954 791 lignes identiques ; **10 652** différences dues aux deux règles « Projets vidéo » (8 343 + 2 309) ; 0 différence dans la colonne Détail ; plus **1 099 photos du téléphone du proche B** dont le dossier `android` s'appelle désormais `Espace de stockage interne partagé` (mêmes 1 099 noms de fichiers, voir plus bas) | 10 652 |
| Contrôle à blanc du plan 1.5 (7 min) | **Conforme** : 963 354 fichiers à copier, 606,2 Go | — |
| Plan avec `regles_D.csv` sur `D:\Sauvegardes\` | **refusé** (« source absente du scan » sur les 53 lignes), code 1, aucun plan | identique |

**Écarts expliqués.**
- **Doublons du MyBook** : 518,3 Go contre 526 Go, soit 1,5 %, dans la tolérance. La cause exacte n'est pas connue, car le code du 19/11 est perdu.
- **Structure finale** : 2,4 et 1,8 To contre « environ 2,5 et 1,9 To » ; c'est un arrondi du même ordre (1,9 To + 546,5 Go ≈ 2,45 To).
- **Listes « n'existe que sur »** : elles sont plus fines qu'au 19/11, qui résumait à la main. `Travaux aménagement` (6 % présent sur B) et `Alex DDE` (16 %) dépassent le seuil de 5 % ; `PC EntrepriseA` apparaît par date.
- **Téléphone du proche B** : sur `D:\Sauvegardes\Téléphones\Proche B - Redmi Note 10 Pro\`, le dossier `android` de la référence s'appelle maintenant `Espace de stockage interne partagé`. Les fichiers sont les mêmes (1 099 noms identiques), et seul le chemin de leur cible suit le nouveau nom. La comparaison du 19/11 ne montrait pas cet écart : le renommage est postérieur. **À confirmer par Alex.**

**Corrigés pendant l'essai** : deux défauts des tests sous Windows, sans effet sur le code livré. `write_text` doublait les retours à la ligne, et `read_text(newline=…)` n'existe qu'à partir de Python 3.13.

**Note d'usage** : lancer les commandes depuis PowerShell. Depuis bash (UCRT64), les `\` des chemins sont avalés, et `<…>` est pris pour une redirection.
