# Plan du cycle 4b — copie vérifiée de la sauvegarde rangée (`copie.py`)

*15 novembre 2026, version 2. Elle intègre l'avis hostile sur la v1 (27 constats, dont 4 bloquants), sans exception. Premier code du projet qui **écrit** des fichiers : il écrit seulement dans un dossier de destination, jamais sur le disque source, et ne supprime jamais rien dans l'arbre rangé.*

## 1. But et enchaînement
Réaliser un plan COMPLET de `plan.py`, c'est-à-dire copier chaque ligne `copier` vers `<destination>\<Cible>`, puis **prouver** que les copies sont identiques aux originaux. Cette preuve écrite autorisera plus tard le ménage du disque de 1 To (cycle 4c, hors de ce cycle).

**Enchaînement complet :**
1. **TriPhotos** fait entrer les photos dans `G:\Phototheque` (COMPLET, sauvegarde PROUVÉE sur H:). Il fait ensuite son ménage sur le disque de 1 To, **suppression définitive à J+7 comprise**. Le dernier plan TriSauvegardes se fait **après** cette suppression. Aucun outil n'exclut la quarantaine de TriPhotos, sinon les photos seraient recopiées (constat 18).
2. **Disque de 1 To en lecture seule au niveau de Windows** (`diskpart`, réversible), jusqu'à la fin du ménage 4c. Aucun programme, antivirus compris, ne peut alors plus y écrire ni y supprimer (constat 1).
3. **Nouveau scan et plan avec `plan.py` 1.4.** On retouche `regles_D.csv` si des règles ne captent plus rien.
4. **`copie.py controler`** : contrôle à blanc intégral, sans rien écrire. Tout écart → retour à l'étape 3.
5. **`copie.py copier`** vers G:. On relance autant de fois qu'il le faut (reprise).
6. **Éjection et rebranchement de G:**, puis **`copie.py verifier`** → COMPLET.
7. **`copie.py copier`** du même plan, **depuis le disque de 1 To vers H:** (pas de robocopy depuis G:), éjection, `verifier`.
8. **`copie.py verifier --comparer`** des deux journaux → **PROUVÉE**. Chaque original a alors été lu deux fois, avec des empreintes concordantes.

**Exigences posées dès maintenant au futur ménage 4c (aucun code dans ce cycle) :**
1. statut PROUVÉE ;
2. un nouveau `plan.py` sur le disque redonne un CSV identique octet pour octet (même SHA-256 que le marqueur), le plan étant reproductible ;
3. ne sont supprimés que les fichiers d'une ligne `copier`, relus au moment de la suppression avec la même empreinte que le journal ;
4. tout le reste (régénérable, fichiers système, non planifié, réserves, liens, dossiers vides) relève d'une décision séparée et explicite ;
5. mise à l'écart puis 7 jours, comme le veut la règle du projet.

## 2. Garanties
- **G1. Rien n'est écrit sur la source.**
  - Le script n'ouvre les sources qu'en lecture (`rb`) et ne fait aucun `utime`, `chmod`, renommage ni suppression côté source. Rapports, journal et état ne sont jamais écrits sur la source.
  - Le script ne peut pas garantir seul ce que font Windows et l'antivirus. D'où **l'exigence de la lecture seule au niveau de Windows** : `copier` vérifie que le volume source refuse l'écriture (par la tentative de création d'un dossier temporaire, qui doit échouer) et refuse sinon, sauf confirmation explicite.
- **G2. Aucun écrasement, rien n'est supprimé dans l'arbre rangé.**
  - Chaque fichier est écrit dans un temporaire unique, à nom fixe : `DESTINATION\_TriSauvegardes\en_cours\copie.partiel`. Il est ensuite renommé vers la cible **sans écrasement** : `os.rename` sous Windows, `os.link` puis `os.unlink` sous POSIX.
  - Une collision (`FileExistsError`) devient un `échec : collision`, jamais un renommage automatique. Le système de fichiers est juge de la casse.
  - Un verrou du système sur `_TriSauvegardes\verrou` empêche deux instances.
  - Un plan dont une cible commence par `_TriSauvegardes` (sans casse) est refusé.
- **G3. « Identique à l'original » seulement après preuve.**
  - L'empreinte BLAKE2b-256 est calculée en lisant la source.
  - La vérification relit chaque copie **après éjection et rebranchement** du disque : on relit le disque, pas la mémoire du PC.
  - La 2ᵉ copie relit chaque original une seconde fois.
  - Statuts :
    - **COMPLET** : une destination entièrement copiée et vérifiée ;
    - **COMPLET AVEC RÉSERVES** : avec des exceptions nommées ;
    - **PROUVÉE** : deux destinations vérifiées et journaux concordants.
  - Une coupure peut laisser un fichier de bonne taille rempli de zéros. La taille seule ne prouve donc rien, seule l'empreinte fait foi.
- **G4. Plan refusé s'il n'est pas sûr.**
  - **Structure** : CSV lu avec `newline=""`. En-tête égal à `ENTETE_CSV`, 11 champs par ligne. Ligne de contrôle unique, en dernier, colonne hex = `FIN`. Version de `plan.py` ≥ 1.4. Statut COMPLET ou COMPLET AVEC RÉSERVES (ce dernier est rappelé dans le rapport, avec « ménage interdit » pour les dossiers acceptés). Totaux égaux à la somme des lignes.
  - **Cibles** : chaque composant vérifie `plan.assainir(c) == (c, False)`, et aucun composant n'est vide. Pas de cible absolue ni de `..`. Pas de doublon (`plan.cle`). Longueur totale inférieure à 32 767.
  - **Lignes** : une ligne `copier` a Fichiers = 1, Taille et Modifié entiers, et une Cible. Les autres lignes ont une Cible vide.
  - **Colonne hex** : décodable et cohérente avec la Source.
  - **Identité du disque** : la racine, le numéro de série, le système de fichiers et le séparateur, inscrits par `plan.py` 1.4, doivent correspondre à la source fournie. Le 2ᵉ disque de 4 To, aux arborescences semblables, est ainsi refusé.
- **G5. Contrôle à blanc avant le premier octet écrit** (`controler`, appelé aussi au début de `copier`).
  - Il valide G4, puis la taille et la date de chacune des 963 354 sources, comparées à la valeur `scandir` du dossier parent, comme le fait `plan.py`.
  - Il compte les flux NTFS secondaires (ADS), par nom et par taille, sans les ouvrir.
  - Il calcule la place nécessaire.
  - Au moindre écart, rien n'est écrit : on refait le plan. Avec la source en lecture seule, un écart en cours de copie est une anomalie qui rend le statut INCOMPLET.
- **G6. Reprise sûre, l'arrêt brutal étant le cas normal.**
  - **Ce qui fait foi.** Le journal est en ajout seul. La dernière ligne d'une cible fait foi. États possibles : `copié`, `copié (adopté)`, `échec`, `écart`, `écarté`.
  - **Écriture du journal.** Pas de `fsync` par fichier. Le journal est vidé toutes les 5 s et à l'arrêt. Une fin de journal incomplète ou remplie de zéros est ignorée et signalée, et on reprend sur une nouvelle ligne. Une ligne invalide au milieu du journal entraîne un refus.
  - **Cible présente mais non journalisée** (arrêt entre le renommage et le journal) : elle est **adoptée sous preuve**. La source et la cible sont relues ; si leurs empreintes sont égales, la ligne passe en `copié (adopté)`. Sinon, la cible va dans `_TriSauvegardes\rejets\` (jamais supprimée), ligne `écarté`, et elle est recopiée.
  - **Temporaire résiduel** : il est supprimé au démarrage. C'est la seule suppression de l'outil, à un chemin fixe hors de l'arbre rangé.
  - **Chaque relance** réessaie tout ce qui n'est pas `copié`.

## 3. Interface
```
python copie.py                                              # assistant
python copie.py controler PLAN.csv SOURCE                    # à blanc, n'écrit rien nulle part sauf le rapport
python copie.py copier    PLAN.csv SOURCE DESTINATION [--exceptions FICHIER] [--sortie DOSSIER]
python copie.py verifier  DESTINATION [--comparer AUTRE_DESTINATION] [--sortie DOSSIER]
```
- **Point d'entrée** : menu de `trisauvegardes.py`, `4. Contrôler un plan avant copie`, `5. Copier`, `6. Vérifier`, plus les commandes du même nom.
- **Chemins** : SOURCE et DESTINATION passent par `os.path.abspath` avant le préfixe `\\?\`.
- **Python refusé** : si `sys.platform` vaut `cygwin` ou `msys`, ou si `os.name == "nt"` et `os.sep != "\\"`.
- **DESTINATION** : elle doit être vide, ou déjà marquée par **ce même plan** (reprise). Elle ne doit être ni dans la source, ni la contenir, ni sur le même volume. Le système de fichiers doit être NTFS ou exFAT (FAT32 refusé).
- **Marqueur** : `_TriSauvegardes\copie.json`. Il contient le SHA-256 du plan, l'identité du disque source, le volume de destination, la date, la version et l'état « vérifié après éjection ».
- **Copie du plan** déposée dans `_TriSauvegardes\` : c'est elle qui sert, avec son empreinte recontrôlée à chaque reprise.
- **Récapitulatif avant `COPIER`** :
  - les deux volumes (nom, numéro de série, système de fichiers, taille) ;
  - le statut du plan ;
  - les fichiers et le volume à copier ;
  - la place nécessaire, calculée bloc par bloc (`GetDiskFreeSpaceW`) plus une marge, contre la place libre.

  La place est recontrôlée en cours de route, car TriPhotos remplit aussi G:. Arrêt s'il reste moins de 1 Go.
- **`--exceptions`** : fichier de chemins nommés que l'on renonce à copier (illisibles, chiffrés, bloqués). Ils mènent au statut COMPLET AVEC RÉSERVES et sont listés « ménage interdit ».

## 4. Copie d'un fichier
1. **Contrôle de la source** : `stat(follow_symlinks=False)`, fichier ordinaire, taille et date égales au plan.
2. **Dossiers parents** : créés avec `os.makedirs(exist_ok=True)`, après contrôle qu'aucun composant n'est un fichier.
3. **Copie** : ouverture du temporaire en `'xb'`, lecture par blocs de 8 Mo avec l'empreinte, fermeture, puis recontrôle de la taille et de la date de la source.
4. **Date** : `os.utime` (ns). Un échec ici, par exemple sur une date aberrante, **n'est pas un échec de copie** : le contenu est prouvé, la vraie date reste dans le plan, et le fichier est listé « date non conservée ».
5. **Renommage** vers la cible, sans écrasement. Trois à cinq tentatives espacées, car l'antivirus et l'indexeur tiennent un fichier qui vient d'être fermé.
6. **Journal** : `état;n° d'enregistrement du plan;taille;date;date de création;empreinte`. Il est lié au SHA-256 du plan, sans aucun chemin, ce qui évite les problèmes d'encodage et de retours à la ligne. Un manifeste lisible est produit à la fin.

**Erreurs.**
- **Côté destination** (hors collision de nom), l'erreur **arrête tout** : disque débranché, disque plein, droits.
- **Côté source** : la ligne passe en `échec` et on continue. Après chaque erreur, on vérifie que la racine et le numéro de série répondent toujours. Arrêt après 20 erreurs d'affilée.

**Pendant la copie** : la mise en veille est empêchée (`SetThreadExecutionState`) et la progression s'affiche en octets, avec la durée restante, toutes les 2 s.

**Ce que la copie ne conserve pas (documenté)** :
- les dossiers vides, inventoriés par le `dossiers_*.csv` du scan déposé dans `_TriSauvegardes\` ;
- les attributs (caché, lecture seule) ;
- les ACL ;
- la date de création, notée dans le journal ;
- les flux secondaires (ADS), comptés par `controler` : Alex décide sur les chiffres.

## 5. Vérification
`verifier` relit chaque ligne du journal dont le dernier état est `copié` ou `copié (adopté)`. Le fichier doit avoir la bonne taille, la bonne empreinte et la bonne date (exacte sur NTFS ; à 2 s sur exFAT, mesuré à l'essai réel : Windows arrondit à la seconde paire).

**En cas de différence** : la copie fausse est déplacée dans `_TriSauvegardes\rejets\`, jamais supprimée, avec une ligne `écarté`, et elle sera recopiée au prochain `copier`.

**Ce qui est en trop** dans l'arbre (hors `_TriSauvegardes\`) est compté et listé, jamais supprimé. La comparaison d'arbre se fait avec `plan.cle`.

**Éjection** : `verifier` demande si le disque a été éjecté puis rebranché depuis la dernière écriture, et l'inscrit dans le marqueur. Sans éjection, le statut reste « vérifié (cache possible) ».

**`--comparer`** : les deux journaux doivent donner la même empreinte pour chaque n° d'enregistrement → PROUVÉE.

## 6. Sorties
- **`rapports\copie_AAAAMMJJ_HHMMSS.md`**, sur le PC :
  - le statut et ses raisons ;
  - les totaux ;
  - les échecs, les écarts, les exceptions, les « date non conservée » ;
  - une section **« Ce qui n'a PAS été copié »** : régénérable agrégé, fichiers système, non planifié et accepté, exceptions, plus le nombre de liens et de jonctions absents du plan ;
  - les flux ADS comptés ;
  - la durée et le débit.
- **`non_copie_*.csv`** : une ligne par ligne du plan sans copie (décision, détail, fichiers, volume).
- **`DESTINATION\_TriSauvegardes\`** :
  - `copie.json` ;
  - `journal_copie.csv` ;
  - la copie du plan, le rapport du plan et le `dossiers_*.csv` du scan ;
  - le manifeste ;
  - `verification_*.csv`.
- **Copies horodatées du journal sur le PC**, jamais relues automatiquement : le journal de la destination fait foi.
- **LISEZMOI** : la garantie « aucun fichier ouvert » est reformulée étape par étape. Le scan et le plan n'ouvrent rien ; la copie lit les contenus, en local seulement.

**Codes de sortie** :
- `0` : COMPLET, COMPLET AVEC RÉSERVES ou PROUVÉE ;
- `1` : refus ou erreur ;
- `2` : INCOMPLET ou pas encore vérifié ;
- `130` : interrompu.

## 7. `plan.py` 1.4 (petite évolution nécessaire)
- La ligne de contrôle ajoute la racine, le numéro de série du volume, le système de fichiers et le séparateur de chemins. Le nombre de champs reste 11 : ces informations vont dans la colonne Détail.
- Aucune autre modification. Non-régression : les 10 premières colonnes et le rapport restent identiques aux références figées, sauf la ligne de contrôle.

## 8. Tests et essai réel
**Tests automatisés (pytest, Linux et Windows).** En plus de ceux de la v1 :
- arrêt forcé entre le renommage et le journal, puis adoption sous preuve ;
- fin de journal tronquée ou remplie de zéros ;
- deux instances ;
- cible déjà existante (les deux systèmes) ;
- cibles avec `:`, point final ou nom réservé, refusées par G4 ;
- nom de 255 unités ;
- vraie cible `x.partiel` ;
- `Icon\r` ;
- plan COMPLET AVEC RÉSERVES ;
- plan d'un autre système ou d'un autre disque ;
- fichier verrouillé ;
- date aberrante ;
- copie fausse mise dans `rejets\` puis recopiée ;
- `--comparer` concordant et discordant ;
- destination débranchée (simulée), qui arrête tout ;
- Python MSYS refusé.

**« Source intouchée »** : photographie avant et après (chemins, tailles, dates ns, empreintes de contenu, dates des dossiers). Un garde interdit tout appel modifiant sous la source, sur le modèle de `test_aucune_ouverture_et_rien_de_change`.

**Essai réel sur des copies, sur le PC où se fera la vraie copie** :
- source de test en lecture seule (`diskpart`), destination sur un disque USB ;
- `taskkill /F` en pleine copie, puis reprise ;
- câble de la destination débranché en pleine copie ;
- un fichier de plus de 4 Go ;
- des noms à espace finale créés par `\\?\` ;
- un octet modifié à la main dans une copie, que `verifier` doit détecter et mettre à l'écart ;
- éjection, puis vérification.

**Ensuite**, `controler` sur le vrai disque de 1 To. C'est sans risque : rien n'est écrit.

## 9. Décisions de Alex
Valeurs par défaut retenues si Alex ne dit pas autre chose (recommandations de la relecture) :
1. **Lecture seule du disque de 1 To** pendant toute l'opération : oui.
2. **Fichiers bloqués par l'antivirus ou illisibles** : laissés de côté, listés nommément, et le ménage n'y touchera jamais.
3. **2ᵉ copie sur H:** refaite depuis le disque de 1 To par le même outil : oui.
4. **Éjection et rebranchement avant chaque vérification** : oui.
5. **Dates non reposables** : comptées comme copiées, avec une liste.
6. **Flux cachés (ADS)** : comptés d'abord, décision sur les chiffres.

Réponses du 15/11 :
7. **Nom du dossier sur G:** : `G:\Sauvegarde rangée`.
8. **« Projets vidéo »** : ils sont toujours sur le disque de 1 To, dans `…\2020-10-20\Images\` (8 343 fichiers, 13,1 Go) et `…\2022-09-26\Users\moi\Pictures\` (2 309 fichiers, 4,8 Go). Le scan les compte à 99-100 % comme des photos. Sans règle, ils partaient dans `Travail\EntrepriseA\Poste\…`. Deux règles ont été ajoutées à `regles_D.csv` (→ `Perso\Projets vidéo\2020` et `\2022`), qui compte maintenant 53 règles ; l'ancienne version est gardée dans `regles_D.avant_projets_video.csv`.
9. **Format des disques** (relevé le 15/11 sur le PC du boulot) :
   - **Disque de 1 To** : « Alex Tera », NTFS, 968,6 Go, dont 76,9 Go libres.
   - **Disque familial** : « DisqueFamilial », **exFAT**, 5,0 To, dont 3,30 To libres. Il est vu en E: sur le PC du boulot, en G: sur le PC perso.
   - **H:** : pas encore relevé.

   Conséquences de l'exFAT :
   - pas de journal : toujours « Retirer le périphérique en toute sécurité », car une coupure est plus risquée qu'en NTFS. La reprise sous preuve (G6) et la vérification couvrent ce cas ;
   - dates à 2 s près (arrondi à la seconde paire, mesuré à l'essai réel ; prévu à 10 ms au départ) ;
   - grands blocs : place calculée bloc par bloc (§3) ;
   - pas d'ADS, d'ACL ni de liens physiques côté destination. La destination se désigne par son numéro de série, jamais par sa lettre.

   Place sur le disque familial : environ 1,9 To au pire (photothèque 1 140 Go, plus les photos nouvelles du disque de 1 To, plus la sauvegarde rangée), pour 3,3 To libres : ça passe.
10. **Python depuis bash** : `win32 \`, c'est-à-dire le Python Windows natif. Accepté.
11. **Dossiers « troués »** : la liste est faite à partir du plan du 15/11 (`rapports\dossiers_troues_20261115.csv`). Sur 2 050 dossiers Perso et Famille, 250 mélangent des photos ou vidéos et d'autres fichiers, soit 2 653 autres fichiers pour 7,6 Go. C'est une estimation large : les dossiers que TriPhotos exclura, comme AppData, ne seront pas troués.

## 10. Relectures du code (15/11) et écarts assumés avec ce plan
Deux relectures hostiles indépendantes du code 1.0 (dont une par un relecteur indépendant), puis un 2ᵉ tour (relecteur indépendant) sur les corrections : aucun chemin d'écriture sur la source, d'écrasement ou de suppression dans l'arbre rangé ; mais une trentaine de défauts de reprise et de preuve, tous corrigés et couverts par un test. Contrôle par mutation des gardes : 81 sur 89 détectées, les 8 autres étant des doubles protections ou une course impossible à provoquer en test (le 2ᵉ tour avait montré que la première affirmation « chaque protection » était fausse : 58 survivantes sur 77). Principaux : PROUVÉE accordée sans regarder l'autre destination (désormais recontrôlée fichier par fichier : nom exact, taille, date) ; PROUVÉE qui effaçait les réserves (« PROUVÉE AVEC RÉSERVES ») ; identité du plan instable (lettre, lecture seule) qui aurait rendu impossible l'exigence 2 du ménage ; clone de destination accepté comme reprise ; date bornée en silence par exFAT → boucle sans fin de mises à l'écart (date relue après copie, écart de date seul jamais mis à l'écart) ; copie illisible qui bloquait toute vérification ; interruption avant le marqueur → impasse ; compteur d'erreurs jamais remis à zéro en reprise ; nom court 8.3 ou casse qui faisait adopter ou écarter la copie d'une autre ligne (nom exact exigé) ; erreurs de destination sans rapport ; illisibles ignorés par le contrôle à blanc ; exceptions non conservées et insensibles à la casse ; LISEZMOI.

Écarts assumés avec le texte ci-dessus :
- **G1** : la lecture seule est lue dans le drapeau du volume (`FILE_READ_ONLY_VOLUME`), sans tentative d'écriture sur la source. À confirmer lors de l'essai réel après diskpart.
- **§7** : l'identité du disque est dans la colonne **Origine** de la ligne de contrôle (pas Détail), réduite aux champs stables `serie`, `fs`, `dans_volume`, `sep`.
- **Éjection** : reste déclarative (`--apres-ejection`). Une lecture sans cache (`FILE_FLAG_NO_BUFFERING`) rendrait la preuve technique ; à décider après l'essai réel.
- **`copier`** renvoie toujours 2 en cas de succès (« pas encore vérifiée ») ; le titre du rapport dit quoi faire.
- **Vérification** : pas de reprise après interruption (tout est relu).
- **2ᵉ tour** : rapport perdu si la destination était débranchée ; comparaison qui jetait toute la vérification sur une erreur de l'autre disque ; PROUVÉE restant dans le marqueur après une nouvelle vérification ; dossier illisible ou destination disparue mal traités ; reprise refusée sur un disque presque plein ; pièces jointes dupliquées ; marqueur abîmé sans repli. Corrigés.
- **Manifeste lisible** (§4.6) non produit : le journal (numéros), la copie du plan et `non_copie_*.csv` suffisent à tout retrouver.
