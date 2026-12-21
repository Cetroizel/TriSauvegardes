# Plan du cycle 5b : réunir le disque de 1 To et le MyBook en une seule structure

*Version 3 du 21 décembre 2026 (réponses de Alex, implémentation et deux relectures hostiles du code intégrées). Copiée dans le dépôt en `docs/PLAN_cycle5b.md`. Le LISEZMOI du dépôt (`7a5693c`) fait foi pour l'existant.*

## 1. Décision de départ (21/12)

- **On copie tout, 1 → 1, sans dédoublonner pendant la copie** (environ 2,5 To, hors jeux et hors régénérable). C'est la règle 10 du rangement cible : aucune fusion à la copie (voie de perte B3 de l'avis hostile du 15/11).
- **Les doublons seront traités après**, sur les copies vérifiées, par un cycle ultérieur. Celui-ci se servira des empreintes BLAKE2b-256 que `copie.py` écrit déjà dans son journal : il n'aura pas à relire les sources.
- Le cycle 5b ne supprime donc rien et ne fusionne rien. Il doit seulement laisser tout ce qu'il faut pour que le dédoublonnage soit possible et sûr ensuite (§ 7).

## 2. But du cycle

Rendre possible une copie unique, rangée par contexte (`Travail`, `Études`, `Perso`, `Famille`), alimentée par **deux disques sources** : `D:\Sauvegardes\` (disque de 1 To) et le MyBook, `Trié` compris. Aujourd'hui, la chaîne ne sait faire qu'**un plan par disque**, et `copie.py` refuse une destination déjà remplie avec un autre plan (« AUTRE plan »).

## 3. Garde-fous (inchangés)

- Scan, plan et assemblage ne lisent que des noms, des tailles et des dates. Aucun fichier n'est ouvert.
- La copie n'ouvre la source qu'en lecture. Elle exige la lecture seule au niveau de Windows. Rien n'est écrasé ni supprimé dans l'arbre rangé.
- Aucun rapport, journal ou fichier de règles n'est écrit sur un disque analysé.
- Toute collision ou incohérence rend le résultat INCOMPLET, et la copie le refuse. **Jamais de renommage silencieux entre deux disques.**
- Une destination déjà remplie par la v1.1 (un seul plan) reste valide telle quelle.

## 4. Contenu du cycle

### 4.1 Jeux retirés : ne plus les copier (scan.py 2.4)

**Problème** : les jeux installés sont aujourd'hui « à confirmer », donc **copiés** (1,1 To). L'estimation de 2,5 To suppose qu'ils ne le sont pas.

**Proposition** : les jeux de la liste « retirés » (décision du 18-19/11) passent en régénérable **« sûr : Jeux installés (réinstallables) »**. Ils ne sont alors plus copiés. La liste des jeux gardés reste protégée. Ces jeux-là ne sont jamais étiquetés.

**Conséquence assumée** : quand le MyBook sera effacé pour devenir la copie n° 2, ces jeux disparaîtront. C'est la décision « ils se réinstallent ».

**Décisions de Alex (21/12)** :
- `Lichdom - Battlemage`, `Dawn of War - Soulstorm` et `Infestation Survivor Stories` (22 Go) sont **copiés**. Ils ne sont pas étiquetés.
- `Paradox Interactive` est **retiré** : il semble venir de GOG ou d'un autre client de jeux. Il passe de la liste des jeux gardés à celle des jeux retirés.

**Test clé** : un jeu gardé sous un dossier de jeu retiré reste copié (île non régénérable, comme `.git`).

### 4.2 Corbeille du MyBook : récupérer Eyeshield 21 et Nisekoi

**Problème** : `$RECYCLE.BIN` est régénérable « sûr ». Une règle dessous est une **erreur** (règle 5). Les 31,4 Go d'animés qu'elle contient, et qui n'existent nulle part ailleurs, seraient donc perdus à l'effacement du MyBook.

**Proposition** : une colonne facultative `Récupérer` dans le fichier de règles. Elle n'est permise que pour un dossier nommé **sous** une corbeille, et elle fait copier ce dossier vers sa destination. Le rapport la liste à part. On ne déplace rien à la main sur le MyBook, qui reste gelé.

**Décision de Alex (21/12)** : d'accord pour la colonne `Récupérer`.

### 4.3 Squelette et règles du MyBook

- `plan.py E:\ --squelette` sur le MyBook. Alex remplit les destinations de `Trié` et de `A trier`, selon la même structure par contexte que pour `D:`. Cela donne `regles_MyBook.csv`, non versionné.
- **Message « racine probablement fausse »** (plan.py 1.6) : si plus de la moitié des règles ont une source absente, le refus le dit en une ligne, avec la racine essayée. Ça vient de l'incident du 19/11 avec `regles_D.csv`.

### 4.4 Assemblage de plusieurs plans (nouveau : `assembler.py` 1.0)

**Principe** : on garde **un plan par disque**, sans rien changer à leur format. L'exigence du ménage, « un nouveau plan identique octet pour octet », reste ainsi vérifiable disque par disque. Un nouvel outil vérifie que les plans peuvent cohabiter dans une même destination.

```
python assembler.py PLAN_D.csv PLAN_MyBook.csv [--sortie DOSSIER]
```

**Refus (code 1, rien d'écrit)** :
- un plan tronqué, INCOMPLET, sans identité ou au total faux ;
- deux plans du même disque (même identité) ;
- le même plan donné deux fois (même SHA-256).

**INCOMPLET (code 2)** :
- deux plans qui visent la même cible (NFC + `casefold`) ;
- une cible d'un plan qui serait un dossier parent d'une cible de l'autre ;
- une destination de règle commune aux deux fichiers de règles.

Comme entre deux règles, **aucun renommage n'est fait**. On corrige les règles et on refait le plan.

**Sorties** (jamais écrasées, écrites via des `.partiel`) :
- `assemblage_AAAAMMJJ_HHMMSS.csv` : une ligne par plan (SHA-256, identité du disque, statut, totaux, empreinte des règles), puis une ligne de contrôle avec le SHA-256 de l'ensemble ;
- `assemblage_….md` : la liste des collisions, les volumes par premier et deuxième niveau de destination, et le total à copier.

**Mémoire** : une empreinte de 8 octets par cible et par dossier cible, comme `plan.py`. Pour environ 3 millions de cibles, ça fait quelques centaines de Mo.

### 4.5 Copie de plusieurs plans dans une destination (copie.py 1.2)

```
python copie.py controler PLAN SOURCE [DESTINATION] [--assemblage A.csv]
python copie.py copier    PLAN SOURCE DESTINATION --assemblage A.csv
python copie.py verifier  DESTINATION [--apres-ejection] [--comparer AUTRE]
```

- **Marqueur** : il porte le SHA-256 de l'assemblage et la liste de ses plans. Chaque plan a son propre état sous `_TriSauvegardes\plans\<sha256 court>\` : `plan.csv`, `journal_copie.csv` et l'état de la dernière vérification.
- **Contrôles de `copier`** :
  - refus d'un plan absent de l'assemblage ;
  - refus d'un autre assemblage sur une destination déjà commencée ;
  - refus d'une source qui n'est pas le disque de **ce** plan.
- **Ordre des copies** : un disque à la fois, chacun mis en lecture seule pendant sa propre copie. L'ordre est libre et chaque copie se reprend séparément.
- **Place** : `controler … --assemblage` calcule la place **bloc par bloc pour l'ensemble des plans**. C'est la vraie réponse à la question exFAT ou NTFS de DisqueFamilial (§ 8).
- **`verifier`** :
  - **COMPLET** seulement quand **tous** les plans de l'assemblage sont copiés et relus après éjection ;
  - sinon **INCOMPLÈTE**, avec la liste des plans manquants ;
  - `--comparer` exige le même assemblage des deux côtés.
- **Rétrocompatibilité** : une destination v1.1 (un seul plan, sans assemblage) se vérifie et se reprend comme avant. Un test de référence le garantit.

**Point de vigilance** : c'est le code qui écrit les copies. Il passe donc plusieurs relectures hostiles, les mutations et l'essai réel complet (coupures comprises), comme au 4b.

## 5. Hors périmètre

- **Le dédoublonnage lui-même** : rapport par empreinte, mise à l'écart sur les copies (§ 7).
- **Le ménage des sources** (cycle 4c).
- **La copie temporaire du MyBook** (question ouverte n° 2) : le 5b ne fait que la rendre possible.
- **Le scan de DisqueFamilial.**

## 6. Tests automatisés (à ajouter aux 420 existants)

- **Jeux** :
  - un jeu retiré passe en « sûr » ;
  - un jeu gardé, même imbriqué, reste copié ;
  - pas de faux positif sur `Steam` ou `Frontier` seuls ;
  - un plan de `D:` sans jeux est identique à la v1.5, à la ligne de contrôle près.
- **Récupération** :
  - autorisée seulement sous une corbeille, et pour un dossier existant ;
  - refusée ailleurs ;
  - rapportée à part.
- **Assemblage** :
  - cas nominal à deux plans ;
  - collision exacte, de casse, NFC/NFD ;
  - fichier contre dossier ;
  - même disque deux fois, même plan deux fois ;
  - plan INCOMPLET ou tronqué ;
  - destinations de règles communes ;
  - ordre des arguments indifférent (même SHA d'assemblage) ;
  - aucune ouverture de fichier source.
- **Copie** :
  - deux plans copiés dans une même destination, puis verifier COMPLET ;
  - un seul plan copié donne INCOMPLÈTE ;
  - un plan hors assemblage est refusé, un autre assemblage aussi ;
  - la mauvaise source pour un plan est refusée ;
  - coupure pendant le 2ᵉ plan, puis reprise ;
  - la comparaison de deux destinations exige le même assemblage ;
  - destination v1.1 inchangée ;
  - place calculée pour l'ensemble.
- **Mutations** sur `assembler.py` et sur la partie multi-plans de `copie.py`.

## 7. Ce que le 5b garantit pour le dédoublonnage d'après

- Chaque fichier copié a, dans le journal de son plan, sa cible et son **empreinte BLAKE2b-256 lue sur l'original**. Les plans gardent la source et le disque. L'index de provenance est donc complet sans relire les sources.
- **Ordre imposé** : on ne dédoublonne qu'**après** que les deux copies sont PROUVÉE. On applique ensuite la **même liste** aux deux copies, puis on refait `verifier --comparer`. Sinon la copie n° 2, faite depuis la source, ne serait plus identique à la n° 1.
- **Règle à reprendre** : un doublon n'est retiré que si son contenu est prouvé identique (même empreinte **et** relecture au moment du retrait). La mise à l'écart est réversible et la suppression n'intervient qu'après 7 jours. On garde l'exemplaire le mieux rangé, et une trace dans l'index.
- **Cas particulier « Travaux aménagement »** (6 à 8 copies) : le rapport les montrera par dossier. On décidera alors s'il faut garder une copie datée par sauvegarde (règle 6) ou une seule.

## 8. Questions pour Alex (avant le code)

1. ~~Les 3 jeux « à toi de voir » et `Paradox Interactive`~~ : tranché le 21/12 (§ 4.1).
2. ~~La corbeille~~ : colonne `Récupérer`, validée le 21/12 (§ 4.2).
3. **DisqueFamilial** : on mesure d'abord la place exacte avec `controler … --assemblage`, puis on décide exFAT ou NTFS. Si 2,5 To + la perte due aux blocs de 256 Ko dépassent 2,7 To environ (3,0 To libres moins une marge de 10 %), il faudra passer en NTFS.
4. Questions ouvertes déjà connues, sans blocage pour le code du 5b :
   - la copie temporaire du MyBook ;
   - `D:\demenagement` pendant la lecture seule de `D:`.

## 9. Étapes

1. Réponses de Alex aux questions 1 et 2.
2. Code dans l'ordre suivant :
   - scan.py 2.4 (jeux) ;
   - plan.py 1.6 (récupération, racine fausse) ;
   - assembler.py 1.0 ;
   - copie.py 1.2 ;
   - LISEZMOI et assistant (étape 8, « Assembler les plans »).
3. Deux relectures hostiles indépendantes du code, mutations, tests sous Linux.
4. **Essai réel** sur le PC du boulot :
   - tests Windows ;
   - squelette du MyBook, règles, plans de `D:\Sauvegardes\` et du MyBook ;
   - assemblage COMPLET ;
   - `controler --assemblage` vers DisqueFamilial (place exacte) ;
   - copie de deux petits plans d'essai sur une clé, coupure comprise, puis verifier COMPLET après éjection.
5. Commit par Alex (auteur Cetroizel), **poussé juste après**.

## 10. Relecture hostile de ce plan (21/12) et corrections intégrées

- **H1, bloquant** : les jeux « à confirmer » étaient copiés, ce qui rendait faux le chiffre de 2,5 To. → § 4.1.
- **H2, bloquant** : la corbeille du MyBook (31,4 Go absents ailleurs) aurait été perdue à l'effacement, car une règle sous du régénérable est interdite. → § 4.2.
- **H3, bloquant** : dédoublonner la copie n° 1 seule casserait `--comparer` et la preuve PROUVÉE. → § 7, même liste appliquée aux deux copies, après PROUVÉE.
- **H4, important** : fusionner les plans en un seul aurait cassé l'exigence du ménage (un plan identique octet pour octet par disque). → un plan par disque, plus un assemblage (§ 4.4).
- **H5, important** : un renommage automatique entre deux disques aurait pu cacher une erreur de règle. → INCOMPLET, sans renommage.
- **H6, important** : l'estimation exFAT était grossière. → mesure exacte par `controler --assemblage` avant de décider (§ 8, question 3).
- **H7, à suivre** : la copie n° 2 du MyBook ne peut pas venir « de la source » si la source devient la destination. Ça reste la question ouverte n° 2 : le 5b n'en dépend pas, mais la copie réelle, si.


## 11. Implémentation : écarts par rapport au plan

- **Jeux** (scan.py 2.4) : un jeu gardé installé **sous** un jeu retiré (`SteamLibrary\steamapps\common\Lichdom - Battlemage`) sort du « sûr » comme une île et reste copié. Les **données de joueur** (`userdata`, `Screenshots`, `Replays`, `Saves`, `SaveGames`, `Saved Games`…) sous un jeu retiré deviennent « à confirmer » et restent copiées. Restent dans le « sûr » des données de joueur aux noms non standard : osu! (`Data\r`, `scores.db`, `Skins`), Paradox (`mod`, `settings.txt`), Unreal (`Saved\Config`). **À relire dans le rapport « régénérable » avant d'effacer le MyBook.**
- **Règles** (plan.py 1.6) : une règle peut viser une île sous du « sûr » (jeu gardé, données de joueur, `.git`) ; un « sûr » à l'intérieur reste refusé.
- **Assembleur** (assembler.py 1.0) : en plus des collisions de cibles, un dossier rempli appartient à un seul disque. Sont INCOMPLET : même destination de règle, destination imbriquée dans celle de l'autre disque, et, hors règle, **même origine** (`Non classé\<type>\<origine>`) sur deux disques. Deux plans du même disque (même série) sont refusés, même avec des racines différentes.
- **Copie** (copie.py 1.2) : le contrôle des collisions est refait sous le verrou au moment de copier chaque plan (double protection). En assemblage, un fichier inconnu présent à une cible n'est jamais déplacé, exceptions comprises. Une destination débranchée pendant la vérification d'ensemble donne ARRÊTÉE, et le rapport est quand même écrit sur le PC.

## 12. Relectures hostiles du code

- **N° 1** : 1 bloquant (jeu gardé sous un jeu retiré, non copié), 3 importants (assemblage falsifié à la main accepté, destination de règle commune ou imbriquée entre disques non vue, même disque sous deux racines accepté) et des mineurs. Tout est corrigé et testé.
- **N° 2** : 0 bloquant, 4 importants (une exception en assemblage pouvait déplacer le fichier d'un autre plan ; un nom non encodable faisait échouer le calcul des destinations ; le recontrôle était sauté quand la copie locale du plan manquait, et il se faisait hors verrou ; les origines « Non classé » de deux disques pouvaient se mélanger) et 4 mineurs (débranchement pendant la vérification d'ensemble, fenêtre du verrou, règle sur un jeu gardé refusée à tort, copie locale de l'assemblage non recontrôlée). Tout est corrigé et testé.
- **Bilan** : 548 tests réussis sous Linux (1 ignoré, propre à Windows). 54 mutations au total sur les nouvelles gardes : 48 détectées, les 6 survivantes sont équivalentes (double protection).
