# Plan — cycle 3 : plan de rangement (lecture seule)

*Version 3 du plan. Les corrections de la section « Version 3 » (en fin de document) **priment** sur le texte qui précède.*

## Objectif
Décider, fichier par fichier, où chaque fichier du disque de sauvegardes irait dans **une seule sauvegarde rangée comme un profil Windows**, et l'écrire dans un plan relisible. **Ce cycle ne copie, ne déplace et ne supprime rien.** La copie vérifiée et le ménage viendront aux cycles suivants, avec leurs propres relectures.

## Règle d'or (intraitable)
- **Aucune perte définitive d'un document d'origine, aucune régression.**
- **Lecture seule stricte** sur le disque analysé, comme `scan.py` : lister les dossiers et lire taille et date ; aucun fichier ouvert ; sortie refusée sur le disque analysé ; liens non suivis ; rapports jamais écrasés.
- **Tout fichier non régénérable « sûr » reçoit une cible.** Les doublons probables sont planifiés quand même (le contenu n'est pas comparé). Le « à confirmer » est planifié.
- **Au moindre doute, le plan est INCOMPLET** (nom suffixé `_INCOMPLET`, bandeau en tête). Le futur script de copie et le ménage devront refuser un plan incomplet.
- `scan.py` garde ses options et son rapport ; seuls changent les points listés plus bas, chacun testé.

## Livrables
1. `plan.py` : génère le plan.
2. `trisauvegardes.py` : **point d'entrée unique** avec assistant (1. Analyser un disque, 2. Préparer le plan de rangement). `scan.py` et `plan.py` restent lançables directement.
3. Modifications de `scan.py` :
   - arborescences identiques : seuil, tri et volume « en trop » **hors régénérable** (calculés à part, sans toucher au parcours) ;
   - « Surtout dans » : « — » sous 1 % ;
   - un **profil n'est jamais un conteneur** (il devient une unité) ; si la racine elle-même est un profil, elle est l'unité ;
   - marqueurs comparés après normalisation Unicode NFC (sauvegardes venant d'un Mac) ;
   - mémorisation des marqueurs qui sont des **dossiers** (pour la détection stricte de profil).
4. Tests (dont non-régression et invariant de non-perte), LISEZMOI exhaustif.

## Fonctionnement de plan.py
1. **Passage 1** : `scan.scanner()` → dossiers, étiquettes, unités. **S'il est interrompu, aucun plan n'est produit.**
2. **Passage 2** : on reparcourt **tous** les dossiers connus du passage 1, entrées triées par nom (plan reproductible). Pour chaque dossier on **vérifie** que les sous-dossiers, le nombre de fichiers et leur volume sont ceux du passage 1 ; tout écart (dossier disparu ou apparu, fichier ajouté, taille changée, erreur de lecture) → INCOMPLET.
3. Le plan est écrit au fil de l'eau : une ligne par fichier ; pour le régénérable « sûr », une ligne **agrégée par dossier de tête** (nombre de fichiers, volume), sauf avec `--avec-regenerable` (une ligne par fichier, avec cible).
4. Un dossier **illisible** au passage 1 ou 2 (hors régénérable sûr) → ligne « non planifié » + INCOMPLET.

## Arborescence cible (relative ; l'emplacement réel sera choisi au cycle de copie)
```
Bureau\  Documents\  Images\  Vidéos\  Musique\  Téléchargements\
Projets\  Logiciels\  Images disque\  Divers\  À confirmer\  [Régénérable\]
```
**Cible d'un fichier = `<Type>\<Origine>\<chemin relatif à l'ancre>`.** Le chemin sous l'ancre est **conservé tel quel, nom des dossiers standard compris** (`Images\PC X - cyril\Pictures\Vacances\…`) : deux fichiers d'une même ancre ne peuvent donc jamais se rencontrer (le système de fichiers source l'interdit déjà).

### Ancres et origines
- **Unités** : celles de `scan.py` (enfants non conteneurs des conteneurs), un profil n'étant jamais un conteneur.
- **Profil strict** (pour le rangement) : dossier qui contient `NTUSER.DAT` ou un **dossier** `AppData`, ou au moins **3 dossiers** standard (Bureau/Desktop, Documents/Mes documents/My Documents, Téléchargements/Downloads, Images/Pictures/Mes images/My Pictures, Musique/Music/Ma musique/My Music, Vidéos/Videos/Mes vidéos/My Videos) ; **pas** de fichier de projet à sa racine ; son propre nom n'est pas un nom de dossier standard (le `Mes documents` d'XP qui contient `Ma musique`… n'est pas un profil).
- **Ancre** d'un fichier : le profil strict le plus proche au-dessus de lui **dans son unité**, sinon l'unité. Un profil qui a un profil ancêtre dans l'unité n'est pas une ancre (il reste un dossier ordinaire).
- **Origine** : `<unité relative à la racine, séparateurs → " - ">`, plus ` - <nom du profil>` pour un profil situé sous l'unité. Origines comparées sans casse : en cas de doublon, on prend le chemin complet du profil depuis l'unité (`… - Windows.old - Users - cyril`), puis un suffixe ` (2)`, ` (3)`… si besoin, dans l'ordre alphabétique des chemins (reproductible).
- Fichier **hors de toute unité** : origine `Hors sauvegarde`, ancre = racine du disque.

## Règles d'affectation du `<Type>` (dans l'ordre)
1. Dossier régénérable **sûr** (ou fichier système isolé : pagefile, hiberfil, .dmp) → décision `régénérable`, **pas de cible** (sauf `--avec-regenerable` → `Régénérable\<Origine>\…`).
2. On regarde le **premier composant** du chemin sous l'ancre, s'il s'agit d'un dossier :
   a. dossier ancêtre d'un profil (« dossier de passage », ex. `Users`) → on descend : le composant suivant est examiné de la même façon ; un fichier posé directement dans un dossier de passage suit la règle 3 ;
   b. dossier **standard** d'un profil (l'ancre est un profil) → Bureau, Documents, Téléchargements, Images, Musique, Vidéos selon son rôle ; Favoris/Favorites, Contacts, Links, Searches, Saved Games → Divers ;
   c. dossier étiqueté **à confirmer** (AppData, ProgramData, .svn…) → `À confirmer` ;
   d. sinon c'est une **branche**, envoyée en entier au même `<Type>` : `Projets` si elle a un fichier de projet à sa racine, sinon selon la **catégorie dominante de son volume utile** (hors dossiers régénérables et hors fichiers système isolés) : Photos → Images, Vidéos → Vidéos, Audio → Musique, Code → Projets, Programmes/système → Logiciels, Images disque → Images disque, Documents/Archives/Autres → Documents ; volume utile nul → Documents.
3. Fichier posé **directement** sous l'ancre (ou dans un dossier de passage) → selon sa propre catégorie (même table).
4. Le « à confirmer » situé **à l'intérieur** d'une branche (`.svn`, `.idea` d'un projet) **reste dans sa branche** (décision `copier (à confirmer)`), pour ne pas casser le projet.

## Contrôles (chacun rend le plan INCOMPLET et est listé dans le rapport)
- **Collision de cible** (comparaison sans casse avec `casefold()`) : impossible par construction ; filet de sécurité, jamais de suffixe automatique sur un fichier.
- **Noms non valides sous Windows** dans la cible : caractères `<>:"/\|?*` ou de contrôle, noms réservés (`CON`, `PRN`, `AUX`, `NUL`, `COM1`–`COM9`, `LPT1`–`LPT9`, avec ou sans extension), espace ou point final, composant de plus de 255 caractères, nom non encodable (`\udcxx`) → décision `nom à corriger`, pas de cible.
- **Chemins cibles relatifs de plus de 200 caractères** : comptés et listés (avertissement seulement, pas INCOMPLET).
- Écarts entre passages, dossiers illisibles (voir plus haut).

## Sorties (dans `--sortie`, hors du disque analysé)
- `plan_AAAAMMJJ_HHMMSS[_INCOMPLET].csv` — **fichier machine**, chemins exacts **non neutralisés** (à ne pas ouvrir dans Excel ; le rapport `.md` sert à la lecture). Colonnes : source relative, taille, date de modification (nanosecondes), catégorie, origine, décision, cible relative, nombre de fichiers (1, ou le nombre agrégé). `;`, UTF-8 avec BOM.
- `plan_AAAAMMJJ_HHMMSS[_INCOMPLET].md` — statut, totaux par décision, tableau `<Type>` × origine, branches mixtes (catégories secondaires de plus de 1 Go), contrôles, erreurs.
- Fichiers `.partiel` renommés à la fin ; jamais d'écrasement.

## Invariant de non-perte (testé)
Somme des nombres de fichiers du CSV = fichiers réguliers du disque ; somme des tailles = volume total ; **seules** les décisions `régénérable` (sûr), `nom à corriger` et `non planifié` sont sans cible, et les deux dernières rendent le plan INCOMPLET.

## Tests
- Nominaux : profil (dossiers standard conservés), branches photos/vidéos/code/projet, fichiers à la racine d'une unité, hors unité, régénérable agrégé, à confirmer en branche et interne, invariant.
- Alternatifs : unité = profil ; profil sous un conteneur évocateur ; racine = profil ; plusieurs profils ; `Windows.old\Users\x` et `Users\x` (origines distinctes) ; faux profil (site web avec images/documents/package.json ; `Mes documents` d'XP) ; collision d'origines ; branche mixte ; hiberfil dans une branche (ne fait pas basculer en Logiciels) ; `--avec-regenerable` ; noms réservés et caractères interdits ; chemin long ; noms NFD ; disque sans dossier « Sauvegardes ».
- Erreurs : passage 1 interrompu → aucun plan ; écarts entre passages (fichier ajouté, taille changée, dossier disparu ou apparu) → INCOMPLET ; dossier illisible → INCOMPLET ; Ctrl+C au passage 2 → INCOMPLET ; sortie sur le disque → refus ; aucune ouverture sous la racine ; rien de changé sur le disque ; jamais d'écrasement ; plan identique sur deux exécutions.
- **Non-régression** : tous les tests existants de `scan.py` passent sans changer leur intention.

## Relectures
Relecture perso + relecture indépendante du plan (faites) ; nouvelle relecture indépendante de cette version ; code : relecture perso puis **deux relectures indépendantes hostiles**, corrections, retests ; essai réel sur ta machine.

---

## Historique des relectures du plan
**Relecture perso (v1)** : « non copié » ≠ « supprimé » (option `--avec-regenerable`, ménage décidé ailleurs) ; dossiers de passage (`Users`) ; profils imbriqués ; collisions fichier/dossier ; mémoire ; plan incomplet bloquant.

**Relecture indépendante (v1 → v2)** :
- B1 invariant incompatible avec un passage 2 partiel → passage 2 complet, lignes agrégées pour le sûr.
- B2 fichier apparu entre passages ignoré → vérification dossier par dossier.
- B3 dossiers illisibles invisibles → « non planifié » + INCOMPLET.
- B4 neutralisation Excel qui altère les chemins → CSV machine non neutralisé.
- B5 noms illisibles → « nom à corriger » + INCOMPLET.
- B6 passage 1 interrompu → aucun plan.
- I1 fusions dans une origine → chemin relatif à l'ancre conservé (dossiers standard compris).
- I2 collisions d'origines → détection et désambiguïsation.
- I3 conteneur qui est un profil → un profil n'est jamais un conteneur.
- I4 détection de profil trop laxiste → profil strict.
- I5 profils non imbriqués (`Windows.old`) → règle d'ancêtre + origines distinctes.
- I6 « à confirmer » qui éclate un projet → reste dans sa branche ; « à confirmer » de premier niveau → `À confirmer`.
- I7 catégorie dominante utile non disponible → calculée hors régénérable et hors fichiers système.
- I8 Windows (casse, caractères, noms réservés, 255) → `casefold`, validation, `nom à corriger`.
- Mineurs retenus : `st_mtime_ns`, entrées triées, branches mixtes listées, NFC. Mémoire chiffrée par un test de charge.

---

## Version 3 — corrections après la 2ᵉ relecture indépendante (priment sur ce qui précède)

1. **N1 — racine et profils.** La racine est **toujours** un conteneur, jamais un profil ni une unité. Un dossier **profil strict** (non racine) n'est jamais un conteneur, même avec un nom évocateur : il devient une unité. `scan.py` utilise la **même définition stricte** pour cette règle. La section 7 du rapport reste identique pour les disques sans ce cas (test de non-régression). Origine de la racine : `Hors sauvegarde` (jamais vide).
2. **N2 — sortie sûre pour les noms.** Un nom invalide sous Windows ne rend plus le plan incomplet. Il reçoit une **cible assainie et déterministe** :
   - les caractères interdits ou de contrôle et les caractères non encodables deviennent `_` ;
   - un espace ou un point final devient `_` ;
   - un nom réservé (`CON`, `NUL`, `COM1`–`COM9`, `COM¹`–`COM³`, `LPT…`) est préfixé de `_` ;
   - un composant de plus de 255 caractères est tronqué ;
   - suivi dans tous ces cas de `~` et de 6 caractères hexadécimaux tirés de l'empreinte du nom d'origine, avant l'extension.
   
   La décision est `copier (renommé)`, et le cas est listé dans le rapport. Les mêmes règles s'appliquent aux origines.
3. **N2 — dossiers illisibles.** Ils rendent toujours le plan INCOMPLET : leur contenu est inconnu. **Seule sortie : un fichier d'exceptions** (`--exceptions FICHIER`, un chemin relatif par ligne) qui accepte nommément ces dossiers. Le plan passe alors « complet avec réserves ». Ces dossiers restent `non planifié (accepté)` et sont recopiés dans le rapport. **Le ménage ne devra jamais y toucher.** Une exception qui ne correspond à aucun dossier illisible est signalée.
4. **I-B5 — réversibilité.** Le CSV a une colonne **« Source exacte (hex) »**, remplie quand le nom n'est pas encodable : `chemin.encode("utf-8", "surrogatepass").hex()`, réversible sur Windows comme sous Linux. La colonne source affiche alors la forme lisible (`\udcxx`). L'écriture du CSV ne peut plus échouer sur un nom.
5. **N3 — ordre des règles.** Sous une ancre, on applique **d'abord** la règle des dossiers standard (2b), **puis** celle des dossiers de passage (2a). Un dossier de passage est l'ancêtre d'une **ancre** uniquement (un profil imbriqué qui n'est pas une ancre ne crée pas de passage).
6. **N4 — conteneurs.** Sous l'ancre racine (`Hors sauvegarde`), les conteneurs sont des dossiers de passage. Une branche, par définition, ne contient aucune ancre : son volume ne compte que les fichiers de sa propre ancre.
7. **N5 — collisions sans casse.** On garde les empreintes `casefold` de toutes les cibles **et de leurs dossiers parents**, dans l'ordre déterministe du parcours.
   - Un fichier qui tombe sur une cible déjà prise est renommé de façon déterministe (`~` + 6 caractères hexadécimaux), avec la décision `copier (renommé)`, et listé dans le rapport.
   - Un dossier qui tombe sur un fichier déjà planifié rend le plan INCOMPLET (cas rarissime : une source sensible à la casse).
8. **Mineurs.**
   - Les marqueurs de dossiers sont gardés dans un ensemble créé seulement s'il sert (`None` sinon).
   - Une origine trop longue est tronquée, avec un suffixe d'empreinte.
   - Un dossier standard compte comme une branche pour la règle 4 (`Documents\Projet\.idea` reste dans `Documents`).
   - La comparaison entre passages ne regarde pas les dates : la future copie vérifiera `mtime_ns` et le contenu.
   - L'assistant annonce que le plan **relit tout le disque une seconde fois** (durée ≈ 2 × celle du scan).

**3ᵉ relecture indépendante (ciblée v3) : acceptable**, avec 4 mineurs à traiter et tester dans le code :
1. Si le nom renommé est déjà pris : boucle déterministe (6, puis 8, puis 12 caractères hexadécimaux, puis compteur).
2. 255 caractères au plus pour le nom complet, suffixe et extension compris ; extension très longue tronquée.
3. Exceptions comparées comme les chemins du plan (NFC + `casefold`) ; exception sur un dossier lisible signalée.
4. Test d'une unité nommée « Hors sauvegarde » (distinguée de l'origine de la racine).


---

## Décisions prises pendant les relectures du code (priment sur ce qui précède)
- **Profil « prouvé » pour les conteneurs** (écart assumé par rapport au point N1 de la v3). Seul un profil prouvé par le fichier `NTUSER.DAT` ou un dossier `AppData` annule le statut de conteneur. Un profil reconnu seulement à ses 3 dossiers standard reste un conteneur.
  - *Raison* : un `Sauvegardes\` qui contient des copies `Bureau`, `Documents`, `Images` posées en vrac aurait été avalé en une seule unité, et le recouvrement entre ses sauvegardes aurait disparu.
  - *Conséquence* : `Sauvegarde Cyril\{Bureau, Documents, Images}`, sans NTUSER.DAT ni AppData, donne une unité par dossier standard (`Sauvegarde Cyril - Images`…). Aucune perte. Le profil strict sert toujours aux **ancres** dans les unités. **À faire valider par le propriétaire.**
- **Origines** : seuls les conteneurs au nom purement générique (Sauvegardes, Backup, Archives…) sont retirés du nom d'origine ; « Sauvegarde PC 2015 » est gardé. En cas d'homonymie, le nom court revient à l'ancre la moins profonde.
- **Pas d'ancre sous du régénérable « sûr »** (un profil dans une corbeille n'en devient pas une) ni sous un dossier de projet.
- **Ligne de contrôle** `# FIN DU PLAN` en fin de CSV (statut et totaux ; colonne hexadécimale = `FIN`) ; rapport publié avant le CSV.
- **Longueurs** en unités UTF-16 (limite NTFS).
- **Île non régénérable** (.git, Windows.old) sous du régénérable : jamais dans `Régénérable\`, jamais comptée dans la ligne agrégée.
