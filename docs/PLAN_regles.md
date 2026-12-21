# Plan — cycle 4a : règles de rangement et rapport de couverture (lecture seule)

*15 novembre 2026. Il met en œuvre le dispositif simplifié du rangement cible v5 (note locale, non versionnée). Rien n'est copié : ce cycle ne change que la colonne « Cible » du plan.*

## Règle d'or
- Lecture seule stricte sur le disque analysé, comme les cycles précédents.
- **Sans `--regles`, le plan est identique à celui de la v1.2**, à la ligne de contrôle près. Le test compare à une référence figée, `tests/donnees/reference_v12.csv`, produite par la v1.2 avant toute modification.
- L'invariant de non-perte, le statut INCOMPLET au moindre doute, le déterminisme et la ligne de contrôle sont conservés.

## Livrables
1. **`plan.py --regles FICHIER`** : applique un fichier de règles.
2. **`plan.py --squelette`** : écrit un squelette de règles à partir des dossiers réels. Seul le passage 1 est fait ; aucun plan n'est produit.
3. L'assistant du point d'entrée unique propose les deux.
4. Le **fichier de règles du disque D:**, prérempli d'après le tableau du rangement cible v5 (note locale). Il est déposé dans le dossier de travail et non versionné, comme les rapports.
5. Tests, LISEZMOI, relectures.

## Format du fichier de règles
- CSV `;`, UTF-8 (avec ou sans BOM) : c'est le format « CSV UTF-8 » d'Excel. Une autre forme d'encodage est refusée avec un message clair.
- La première ligne est l'en-tête. Seules les colonnes `Source` et `Destination` sont lues, les autres (volume, fichiers, remarque) sont ignorées. Les lignes vides, celles dont la Source commence par `#` et celles dont la Destination est vide sont ignorées.
- **Source** : chemin **exact** d'un dossier, relatif à la racine du disque, séparateurs `\` ou `/`. Il est comparé sans casse et après normalisation NFC.
- **Destination** : chemin relatif dont le premier composant est `Travail`, `Études`, `Perso` ou `Famille`. Chaque composant doit être un nom Windows valide, c'est-à-dire inchangé par l'assainissement.
- Le fichier est refusé s'il est sur le disque analysé.

## Sémantique
- **Une règle donne un nouveau nom au dossier source** : son contenu va sous la destination, chemin conservé.
- Un fichier suit la règle de son dossier **ou du plus proche dossier ancêtre qui en a une**. L'héritage se fait par dossier : il n'y a pas de préfixe de chaîne, donc `facture-api` n'est jamais capté par la règle de `facture`.
- **La cible** est `Destination\<chemin du fichier relatif au dossier source de la règle>`. Un fichier sans règle va dans `Non classé\<cible automatique v1.2>`.
- **La décision reste celle du scan.** Le régénérable « sûr » reste non planifié, en lignes agrégées ; avec `--avec-regenerable`, il prend la cible de sa règle, à sa place dans le projet. Le « à confirmer » est copié avec le détail `à confirmer`.

## Erreurs : aucun plan n'est produit (code 1, message clair)
- Fichier de règles illisible ou mal encodé, ou en-tête sans `Source` ni `Destination`.
- Source en double, après normalisation.
- Source absente du scan, ou qui n'est pas un dossier.
- Source régénérable « sûre », ou sous un dossier régénérable « sûr ».
- Destination vide de composants, absolue, avec `..`, hors des 4 premiers niveaux autorisés, ou avec un composant invalide sous Windows.
- Deux destinations identiques (sans casse), ou une destination ancêtre d'une autre : deux règles écriraient dans le même dossier.

## INCOMPLET (plan écrit, mais refusé par la copie)
- Une règle qui ne capte aucun fichier, toutes décisions confondues.
- Toutes les causes existantes : écarts entre les passages, dossiers illisibles, conflits, invariant.

## Rapport et CSV
- **Nouvelle colonne CSV `Règle`**, en dernière position : la source de la règle appliquée, ou vide. Les colonnes existantes ne bougent pas.
- **La ligne de contrôle** donne aussi l'empreinte du fichier de règles et le nombre de règles.
- **Nouvelle section « Couverture des règles »** :
  - pour chaque règle : destination, fichiers et volume copiés, régénérable sous la règle ;
  - les règles imbriquées (une règle sous une autre), pour information ;
  - **« Non classé »** : volume et fichiers, détaillés par origine puis par premier dossier sous l'ancre, les plus gros d'abord.
- La section existante « Où vont les fichiers copiés » regroupe alors par premier niveau et deuxième niveau de destination.

## Squelette
- Il liste les dossiers non régénérables « sûrs » à une profondeur de 4 au plus et de plus de 50 Mo utiles, plus toutes les unités et tous les profils-ancres.
- Colonnes : `Source;Destination;Volume utile;Fichiers;Indice`. L'indice donne le type proposé par la v1.2 et l'origine.
- Écrit dans `--sortie`, sans jamais écraser : `regles_squelette_AAAAMMJJ_HHMMSS.csv`.

## Tests (en plus des 128 existants, qui restent verts)
- **Référence** : sans `--regles`, les lignes du CSV sont identiques à `reference_v12.csv`, avec les séparateurs normalisés.
- **Sémantique** : héritage, règle imbriquée, `facture` contre `facture-api`, casse et NFC/NFD, fichier à la racine d'un dossier à règle, Non classé, île `.git`, `--avec-regenerable` avec règles.
- **Erreurs** : chaque cas de la liste ci-dessus (code 1, aucun fichier écrit).
- **INCOMPLET** : règle qui ne capte rien.
- **Invariant**, avec et sans règles, sur les arborescences aléatoires existantes et des règles aléatoires valides.
- **Déterminisme** : l'ordre des lignes du fichier de règles est indifférent.
- **Lecture seule** : aucune ouverture de fichier sous la racine ; fichier de règles refusé sur le disque.
- **Squelette** : contenu, et jamais d'écrasement.
- **Fichier de règles de D:** : un test vérifie qu'il est bien formé, mais pas son contenu, qui dépend du disque.

---

## Version 2 — corrections après l'avis hostile (relecteur indépendant), elles priment sur ce qui précède

**Bloquants**
- **B1 — destinations imbriquées autorisées** (le tableau v5 en a : `Career` / `Career\Bonita, again !`, `Mission Client public` / `…\workspace_GXX (PC)`). Seule l'**égalité** entre deux destinations est une erreur.
- **B2 — collision de contenu entre règles.**
  - Chaque destination de règle est réservée à l'avance au nom de sa règle.
  - Quand une règle A réserve un dossier ou un fichier **sous sa propre destination**, et que cette clé appartient à une autre règle B (sa destination, ou un chemin sous elle), le plan est **INCOMPLET** et les deux règles sont nommées.
  - Les ancêtres de la destination de A ne sont pas contrôlés : ils sont partagés.
  - Le renommage `~empreinte` ne s'applique jamais entre deux règles.
- **B3 — colonne `Règle`** :
  - **toujours présente** (11ᵉ colonne), vide sans règles, ce qui donne un seul format pour le cycle 4b ;
  - la ligne de contrôle passe à 11 champs ;
  - sans `--regles`, les 10 premières colonnes sont **identiques** à la référence v1.2, la 11ᵉ est vide, et le préfixe `Non classé\` n'existe pas ;
  - le rapport sans règles est identique à une référence figée, hors en-tête daté et durées.
- **B4 — empreinte des règles** : calculée sur la liste canonique triée des couples (source réelle du scan, destination), pas sur les octets du fichier. Permuter des lignes ou réenregistrer le fichier sous Excel ne la change pas. Le fichier n'est lu qu'une fois.
- **B5 — résolution de la source** composant par composant dans l'arbre du scan (NFC, sans casse). Aucune correspondance : erreur « source absente », avec le plus long préfixe existant. Deux correspondances ou plus : erreur « source ambiguë ». La colonne `Règle` écrit le **chemin réel** du scan.

**Importants**
- **I1** — Erreur pour une source vide, `.`, `..`, une racine, un préfixe de lecteur (`D:\`), un séparateur en tête ou en fin, ou un séparateur doublé. `/` est accepté comme séparateur. Aucun espace n'est retiré, comme pour `--exceptions`.
- **I2** — **Toutes les erreurs sont listées en une fois**, avant le passage 2. Le passage 1 a déjà eu lieu : on refait tout, mais une seule fois par série de corrections.
- **I3** — **Squelette** : profondeur comptée **depuis chaque unité** (option `--profondeur`, défaut 3), plus toutes les unités, tous les profils-ancres et tous les conteneurs.
  - Volume utile de 50 Mo au moins, sauf pour les unités et les ancres.
  - Les dossiers aux noms non encodables sont omis et comptés à part.
  - Aucune apostrophe n'est ajoutée : une source altérée par Excel échoue sans risque (« source absente »).
- **I4** — **Le fichier de règles de D:** est construit à partir des **chemins exacts** du scan v2 (le CSV des dossiers), en suivant le tableau v5. Chaque source est vérifiée existante avant livraison. Pas de test automatique sur ce fichier, qui dépend de la machine.
- **I5** — Premier composant à l'**orthographe exacte** : `Travail`, `Études`, `Perso` ou `Famille`. Erreur si deux destinations ont, à la même position sous un même parent, des composants qui ne diffèrent que par la casse ou la forme Unicode.
- **I6** — La section « Chemins cibles longs » est gardée. Le seuil de 200 unités UTF-16 relatives correspond à 240 avec une racine cible de 40 caractères au plus ; c'est rappelé dans le rapport. Test sous règle.
- **I7** — La colonne `Règle` est remplie sur **toutes** les lignes sous une règle : agrégées, fichiers système, illisibles. Une règle est **vide** si aucune ligne du CSV, toutes décisions confondues, n'en relève. Un dossier illisible sous règle donne une ligne, donc la règle n'est pas vide ; le statut suit les règles existantes (INCOMPLET, ou réserves avec `--exceptions`).
- **I8** — Références figées **avant** toute modification :
  - CSV et rapport, sans règles ;
  - et la variante `--avec-regenerable`.
- **I9** — Lecture du CSV des règles :
  - UTF-8 avec ou sans BOM seulement (sinon : « enregistrez en CSV UTF-8 ») ;
  - séparateur `;` obligatoire (un en-tête avec `,` et sans `;` donne un message clair) ;
  - en-tête avec exactement une colonne `Source` et une colonne `Destination` (noms exacts, espaces autour ignorés), en double = erreur ;
  - lignes entièrement vides, colonnes vides en plus et lignes courtes (Destination absente = ignorée) tolérées ;
  - guillemets gérés par le module csv.
- **I10** — Un fichier sans **aucune** règle active est une erreur (sans doute un squelette non rempli).

**Mineurs**
- Une collision de destinations entre deux règles est une **erreur** à la lecture (plus sûr que INCOMPLET). La v5 est corrigée dans ce sens.
- Le cache des cibles est indexé par le tuple complet des dossiers.
- `--squelette` avec `--regles` : erreur.
- Le squelette s'écrit via `_publier`, jamais d'écrasement.
- L'assistant gagne des questions : les tests de l'assistant sont adaptés. Aucun autre test existant ne change d'intention.
- Avec des règles, `Non classé\À confirmer\…` reproduit le rangement automatique : c'est assumé et documenté.

### Précisions après la 2ᵉ relecture (codable sous ces conditions)

**Portée exacte du contrôle B2**
- Pour chaque règle B, on enregistre les clés de sa destination **et de tous ses ancêtres**.
- Quand une règle A réserve une clé **strictement sous sa propre destination** :
  - si cette clé figure parmi les clés enregistrées pour une autre règle B (destination de B ou ancêtre de celle-ci), le plan est **INCOMPLET** (conflit entre règles, les deux règles nommées) ;
  - un fichier de A nommé comme un dossier ancêtre de la destination de B tombe dans ce cas : **pas de renommage**.
- Les clés au-dessus de la destination de A ne sont pas contrôlées, ce qui permet les destinations imbriquées légitimes.
- Le contrôle est fait sur un dictionnaire de quelques centaines de clés, pas sur les millions de cibles.

**Seuil des chemins longs** : le rappel « 200 unités relatives ≈ 240 avec une racine de 40 caractères au plus » n'apparaît **qu'avec `--regles`**. Sans règles, le rapport reste identique à la référence.

**Squelette** : profondeur par défaut **5** sous chaque unité (`--profondeur N`).

**Tests correspondants** :
- règles imbriquées sans conflit ;
- conflit par un dossier, puis par un fichier, nommé comme un ancêtre de la destination d'une autre règle ;
- rapport sans règles identique à la référence.


### Précisions après les relectures du code (cycle 4a)
- Une ligne dont la Source commence par `#` est un commentaire **seulement si sa Destination est vide**. Avec une Destination, c'est une erreur : une règle n'est jamais ignorée en silence. Le squelette omet les dossiers racine dont le nom commence par `#`.
- Sont contrôlés **avant** le passage 1, parce qu'ils ne dépendent pas du disque : le format du fichier, chaque destination, les sources mal formées, les destinations en double et les composants qui ne diffèrent que par la casse. La destination de chaque ligne est contrôlée même si sa source est fausse.
- Les numéros de ligne cités sont ceux de la ligne physique où commence l'enregistrement.
- Une option donnée sans le disque à planifier est refusée, sauf `--squelette` (avec `--profondeur`), qui lance l'assistant du squelette.
- Provenance des références : `tests/verifier_reference_v12.py` les régénère avec plan.py v1.2 (md5 `d8dae977b4b5006d756c4610e611b4b3`) ; toutes identiques. Trois arborescences pseudo-aléatoires portables sont figées en plus.
