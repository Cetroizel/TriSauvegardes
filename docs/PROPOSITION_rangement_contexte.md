# Proposition — rangement final par contexte (à critiquer avant tout code)

> **Correction du 15/11 :** les liens de parenté cités dans ce document (« enfant », « compagne », « proche ») sont des **suppositions** tirées des noms de dossiers. Cyril ne les a jamais confirmés et ils ne doivent pas être pris pour acquis. La version de référence est `RANGEMENT_CIBLE.md`.

*Version 1, 15 novembre 2026. Aucune ligne de code n'est écrite tant que cette proposition n'est pas validée par Cyril, après critique.*

## Le besoin
Le plan actuel (`plan.py` v1.2) range **par type, puis par PC et par date de copie** : `Projets\PC Capgemini - 2023-04-27\capgemini\cnh\…`. Résultat jugé « pêle-mêle » :
- les projets Capgemini sont à 3 endroits : `Projets\…2023-04-27`, `Projets\…2022-09-26`, et `Documents\…2020-10-20\Documents\Capgemini`, car en 2020 ils étaient sous Documents ;
- le dossier Perso du PC de travail (57 + 13 + 9 Go) est rangé sous « PC Capgemini » ;
- des outils installés (cache Eclipse `.p2`, Eclipse, Python39, cmder, sqldeveloper…) passent pour des projets ou des documents ;
- un même projet apparaît en 2 ou 3 versions (copies de 2020, 2022, 2023).

Souhaits de Cyril :
- **par contexte d'abord** ;
- **la version la plus récente de chaque projet**, avec si possible un **historique façon git** ;
- **les outils supprimés**, en gardant **un README par projet** qui liste les outils utilisés ;
- **aucune perte, aucun raté** (double et triple vérification).

## Données réelles (disque D:, plan COMPLET du 15/11 : 963 354 fichiers à copier, 606 Go)
Principales branches à copier, par origine (volume, nombre de fichiers, emplacement actuel dans le plan) :

**PC Capgemini, copie 2020-10-20** (pas de profil détecté : l'unité est un dossier de profil sans AppData)
- 22,6 Go, 119 060 fichiers — `Documents\Capgemini` : projets clients `Projets\Bordeaux\…`, `Projets\Bayonne\CNH\TIDB\…`
- 12,2 Go — `Images\Projets vidéo` ; 0,5 Go — `Images\OnBoarding_…`
- 9,2 Go — `Documents\Perso`
- outils : `Téléchargements\sqldeveloper`, `Documents\eclipse`, `Documents\cmder`, `Documents\Outils`
- `Bureau\Anciennes données de Firefox`

**PC Capgemini, copie 2022-09-26** (copie système complète)
- 12,2 Go, 117 324 fichiers — `capgemini\cnh` (projets client CNH : jobcard, tidb…) ; `capgemini\CiscoAnyConnect`
- à confirmer : `ProgramData\BlueStacks_bgp64` 6,8 Go, `ProgramData\Microsoft`, `Package Cache`, `Adobe`, `Intel`…
- `Eracent.epa\…` (agent d'inventaire de l'entreprise), `Installers\Cisco`
- profil `cmoulian` : `Documents\Perso` 12,9 Go ; `Pictures\Projets vidéo` 4,5 Go ; outils `.p2\pool` 1,9 Go, `eclipse\eclipse-jee-2022-03-R` 1,3 Go, `Downloads\eclipse` ; `Downloads\update voiture` ; `Documents\Outils` ; `Documents\clef usb ikea <prénom>` ; `.vscode\extensions` (à confirmer) ; AppData 11 Go (à confirmer)
- profils annexes Administrateur, Public, Default, iC3Adapter : quelques Ko à 0,2 Go

**PC Capgemini, copie 2023-04-27**
- 25,6 Go, 328 799 fichiers — `capgemini\cnh` (workspaces jobcard 01-master, 02-staging, 03-preprod, 04-prod ; tidb…)
- profil `cmoulian` : `Documents\Perso` 57,6 Go, **presque entièrement** une sauvegarde de téléphone (`Save <prénom>` 58,0 Go au scan, dont `DCIM` 57,2 Go ; chiffre corrigé après critique) ; `Downloads\Capgemini_20230302` 1,5 Go ; AppData 11,5 Go (à confirmer)

**PC FT** (France Travail, ex-Pôle emploi) : `poleemploi\1_Projets` 0,6 Go (26 317 fichiers), `2_Outils`, `3_Formations`, `4_Suivi`, `5_Scrum Master`, `0_Administratif` ; profil `ECMO0250` : `Documents\Outils`, Downloads, `Documents\Perso\Template\jobcard` (copie d'un projet Capgemini)

**PC IUT** (études 2002-2013) : `Musiques\…` (≈ 15 Go, par artiste), `DUT INFO\Cours` 3 Go (34 747 fichiers), `Vidéos\GOPRO`, `Images\…` (manga, baptême, maisons fleuries), `Sauvegarde PC Cyril\Doses` (doublon exact de `Musiques\Doses`), profil `cmoulia1` : `AlgoEtProg\TravauxPerso`

**PC d'un proche** (profil complet) : `Desktop\vidéos tignes` 41 Go, `Pictures\<prénoms>` 13,6 + 5,9 Go, `Pictures\camera` 6,7 Go, Downloads 3,4 Go, AppData (à confirmer)

**Médias sans PC** : `Travaux jardin` 142 Go (GoPro, ≈ 90 dossiers `NNNGOPRO`), `Cartes SD\GoPro` 66 Go (travaux, enfant), `Photos <enfant>` ≈ 46 Go en plusieurs dossiers datés, `Téléphones` 45 Go (`Cyril - Honor Play\2019-10-12`, `…\2023-10-23`, `<proche> - Redmi Note 10 Pro`)

## Arborescence proposée
```
Travail\
  Capgemini\
    Projets\
      CNH\         ← capgemini\cnh (2023 = version de référence) + historique 2022 / 2020
      Bordeaux\    ← Documents\Capgemini\Projets\Bordeaux (2020)
      Bayonne\     ← … (2020) — fusionné avec CNH si c'est le même client (à confirmer)
    Documents\     ← le reste de Documents\Capgemini (2020), Downloads\Capgemini_20230302
    Vidéos\        ← « Projets vidéo » (2020, 2022) — À CONFIRMER : travail ou perso ?
    OUTILS.md      ← liste des outils trouvés (Eclipse 2022-03, sqldeveloper, cmder, Python 3.9, JDK 1.8, Cisco…)
  France Travail\
    Projets\  Outils\  Formations\  Suivi\  Scrum Master\  Administratif\   ← poleemploi\N_…
    Documents\     ← profil ECMO0250 (hors Template\jobcard, doublon d'un projet Capgemini)
Études\
  IUT\
    Cours\         ← DUT INFO
    Travaux\       ← AlgoEtProg\TravauxPerso
Perso\
  Documents\       ← Documents\Perso des 3 copies Capgemini (fusionnés, version la plus récente)
  Images\  Vidéos\ ← Téléphones, Cartes SD, Travaux jardin, Projets vidéo (si perso)…
  Musique\         ← PC IUT\Musiques (doublon Doses retiré après vérification du contenu)
  Téléphones\      ← sauvegardes brutes de téléphones (DCIM…) ? ou dans Images\ ?
Famille\
  <proche>\        ← PC du proche : Bureau, Images, Musique, Téléchargements (profil conservé tel quel)
  Photos <enfant>\ ← dossiers datés
À confirmer\       ← AppData, ProgramData (BlueStacks…), .vscode\extensions — à trier à la main
```
Outils (Eclipse, `.p2`, Python39, cmder, sqldeveloper, JDK, `.openjfx`, Installers) : **non copiés** (régénérables), **mais listés** dans un `OUTILS.md` par contexte ou par projet (nom, version lue dans le nom du dossier, source, taille).

## Mécanisme proposé
1. Un fichier de **règles de rangement** lisible et modifiable par Cyril (`rangement.txt`) : une règle par ligne, `motif de chemin source  →  destination`. La **première règle qui correspond gagne**. Les motifs portent sur des **dossiers entiers** (jamais d'éclatement d'une branche).
2. `plan.py` génère d'abord une **proposition de règles** à partir du disque, que Cyril corrige.
3. Tout fichier qui ne correspond à **aucune** règle va dans `Non classé\<rangement actuel>` : il reste visible, rien ne disparaît.
4. Le rapport montre, pour chaque règle, le nombre de fichiers et le volume qu'elle capte. Il signale les règles qui ne captent rien, celles masquées par une règle précédente, et les collisions de destination.
5. L'invariant de non-perte reste vérifié (chaque fichier a exactement une décision).

## Versions des projets : pistes (à explorer)
- **A. Dernière version + « Anciennes versions\<date> »** : la copie la plus récente est la référence. Les fichiers absents de cette copie, ou différents (contenu comparé par empreinte au cycle de copie), vont dans `Anciennes versions\2022-09-26\…` et `Anciennes versions\2020-10-20\…`. Simple et lisible dans l'Explorateur.
- **B. Un dépôt git par projet de code** :
  - 1 commit par copie datée (2020 → 2022 → 2023), daté de la date de la copie, avec le message « Copie du PC Capgemini du 2022-09-26 ». La copie de travail est la dernière version ; l'historique et les différences sont consultables dans n'importe quel outil git.
  - Le contenu est stocké une seule fois par empreinte (peu de place).
  - La non-perte se **prouve** : l'empreinte git de chaque fichier source doit se retrouver dans le commit correspondant.
  - Limites : projets qui ont déjà leur propre `.git` ou `.svn` ; gros fichiers binaires ; projets dont le chemin a changé entre les copies (2020 sous `Documents\Capgemini\Projets\…`, 2022-2023 sous `capgemini\cnh\…`), donc rapprochement manuel par règle ; il faut git sur la machine.
- **C. Mixte** : B pour les projets de code, A pour le reste.

## Questions ouvertes (relevées en préparant)
1. Les 58 Go de sauvegarde de téléphone rangés dans `Documents\Perso` : faut-il les mettre dans Perso\Images malgré la règle « jamais éclater une branche » ? Le DCIM est une sous-branche entière, donc ça resterait cohérent.
2. « Projets vidéo » : travail ou perso ?
3. Bordeaux / Bayonne / CNH : quel découpage par client ?
4. Que faire des profils annexes (Administrateur, Public, Default) : les fondre dans À confirmer ?
5. La copie de `Template\jobcard` sur le PC FT est un doublon d'un projet Capgemini : la ranger avec Capgemini (historique) ou chez France Travail ?


---

## Version 2 — après la critique indépendante (modèle Fable)

La critique a relevé plusieurs défauts de cette version 1 :
- le premier niveau mélange trois axes ;
- des branches réelles n'ont pas de destination ;
- la provenance disparaît ;
- « la version la plus récente » est fausse pour des documents (un fichier supprimé ou déplacé n'existe que dans l'ancienne copie) ;
- les workspaces 01-master à 04-prod sont des branches parallèles, pas un historique ;
- « première règle gagnante » est fragile ;
- git seul comme gardien d'un contenu est dangereux (`.gitignore` qui ignore en silence, `.git` imbriqués, fins de ligne CRLF, dates perdues, dossiers vides) ;
- un « outil » peut contenir des données personnelles (configurations, scripts maison).

Corrections retenues, à valider par Cyril :

### Premier niveau : une règle par catégorie
- **Travail\<employeur>** : ce qui vient d'un poste professionnel et n'est pas personnel. Les projets vont dans `Projets\<client>\<projet>`. Le reste du poste va dans `Poste\` : bureau, téléchargements, profils annexes, agents d'entreprise.
- **Études\<école>** : cours et travaux.
- **Perso** : ce qui vient de **mes** appareils et m'appartient, quel que soit le PC (le Perso du PC de travail va ici).
- **Famille\<personne>** : ce qui vient de l'appareil **d'un autre**. Le PC ou le téléphone d'un proche y va tel quel, avec son profil.
- **Photos et vidéos** : un seul endroit, `Perso\Photos et vidéos\<source ou événement>`. Les sauvegardes de téléphone y vont, en sous-dossiers `Téléphone - <propriétaire> - <date>`, ainsi que les GoPro, les cartes SD et les photos de l'enfant. Le DCIM de 58 Go en sort, comme sous-branche entière et nommée ; s'il vient du téléphone d'un proche, il va en Famille.
- **À confirmer** et **Non classé** : états **transitoires**. La sauvegarde n'est pas déclarée terminée tant qu'ils ne sont pas vides.

### Provenance
**Index de provenance** conservé sur le disque final : `INDEX_PROVENANCE.csv`, une ligne par fichier, avec la source (PC, date de copie, chemin), la cible et l'empreinte. Il est complété par un `PROVENANCE.txt` dans chaque dossier de premier niveau d'un projet ou d'une origine.

### Versions des projets
- **Référence = copies complètes et datées, en clair.** Le dossier du projet contient la **dernière version** à sa racine, et `_Historique\<date de copie>\` contient **chaque copie antérieure complète**, lisible seule. Coût estimé : ≈ 35 Go.
- **Workspaces parallèles** (01-master, 02-staging…) : ce sont des branches. Ils sont **conservés côte à côte**, jamais traités comme des versions successives.
- **Git en option, dérivé** : un dépôt construit **à partir des dossiers datés** (qui restent), pour voir l'historique et les différences. Il n'est jamais le seul détenteur d'un contenu. Garde-fous :
  - `core.autocrlf=false` ;
  - fichiers d'exclusion neutralisés, et `git add -f` ;
  - `.gitattributes` neutralisé ;
  - `.git` et `.svn` existants conservés en clair dans les copies datées ;
  - `git fsck`, puis extraction de chaque commit comparée octet par octet aux sources ;
  - un LISEZMOI qui explique comment relire l'historique.
- **Rapprochement des projets entre copies** (2020 sous `Documents\Capgemini\Projets\…`, 2022-2023 sous `capgemini\cnh\…`) : règle explicite **et** preuve par fichiers communs (empreintes). Sans preuve, les dossiers restent séparés : une séparation inutile se corrige, une fusion fausse non.

### Règles de rangement
- **La règle la plus spécifique gagne** (préfixe de chemin le plus long), indépendamment de l'ordre des lignes. Deux règles de même préfixe : erreur bloquante.
- **Motifs = préfixes de chemin exacts**, sans jokers. Comparaison NFC et sans casse. Format CSV à deux colonnes, source et destination.
- **Règles « ne pas copier »** : nommées et justifiées, et listées à part avec leur volume.
- **Rapport différentiel** entre deux versions des règles (« N fichiers changent de destination »). Test : chaque fichier relève d'exactement une règle ou de Non classé.
- Le rapport signale **tout parent éclaté** par l'extraction d'une sous-branche (cas du DCIM).
- Plan **INCOMPLET** si une règle est vide ou en masque une autre ; alerte si Non classé dépasse un seuil.

### Fusions et doublons
**Aucune fusion ni suppression de doublon sur « nom + taille ».** Toute fusion de plusieurs sources vers une même destination passe par une comparaison d'empreinte de contenu, au cycle de copie :
- contenu identique : une seule copie, et une trace dans l'index ;
- contenu différent : les deux sont gardées, suffixées par la date de copie.

Cela concerne aussi `Doses`, les profils annexes et `Template\jobcard`.

### Outils
Un outil n'est écarté que s'il est **prouvé régénérable** : nom et version identifiables, **et** aucun fichier utilisateur dedans.
- Les configurations et fichiers modifiés après l'installation sont extraits vers `Travail\<employeur>\Outils - configuration\` : `.metadata` et workspaces Eclipse, connexions sqldeveloper, configuration de cmder, scripts dans Python39, `.vscode` (réglages, extraits de code), profils Firefox.
- `Documents\Outils` est **présumé fait maison** et reste dans les documents.
- Un `OUTILS.md` est généré par contexte ou par projet : nom, version déduite du nom de dossier (marquée « non vérifiée »), source, taille, date.

### Branches qui n'avaient pas de destination (à affecter dans les règles)
- **Bureau des PC** : PC d'un proche → Famille ; PC pro → Travail\Poste, sauf le perso.
- **Firefox** : `Anciennes données de Firefox` → Perso ou Poste, selon le profil.
- **Perso, à confirmer** : `update voiture`, `clef usb ikea …`.
- **Travail** : `OnBoarding_…` → Travail\Capgemini ; `CiscoAnyConnect`, `Eracent`, `Installers` → outils ou Poste.
- **PC IUT** : Images et Vidéos (manga, baptême, GoPro) → Perso\Photos et vidéos ou Études ; `Sauvegarde PC Cyril` → Perso.
- **Types restants** : Logiciels, Images disque, Divers.

---

## Version 3 — projets réels de Cyril, retrouvés sur D: (15 novembre 2026)

Décisions de Cyril : premier niveau **Travail / Études / Perso / Famille validé**.

Il a cité ses projets : chez Capgemini, Bonita pour Léon Grosse, Ange Gardien, DJC pour Iveco/CNH et TIDB pour Iveco/CNH ; chez Programisto, GXX pour France Travail et PICOP pour La Banque Postale. On les a cherchés par nom de dossier, sans ouvrir aucun fichier. Les volumes cités sont bruts, régénérable compris.

| Projet | Où il est sur D: | Copies |
|---|---|---|
| Léon Grosse — Bonita (montage de grue) | `PC Capgemini\2020-10-20\Documents\Capgemini\Projets\Bordeaux\LeonGrosse` (228 Mo) ; aussi `…\Bayonne\Bonita, again !` (0,7 Mo) | 2020 |
| Ange Gardien | `…\Projets\Bordeaux\AngeGardien` (2,0 Go) et `PC Capgemini\2020-10-20\AngeGardien-git` (0,4 Go) | 2020 |
| DJC (Digital Job Card) — Iveco/CNH | 2023 : `PC Capgemini\2023-04-27\capgemini\cnh\jobcard` (52 Go bruts) ; 2022 : `…\2022-09-26\capgemini\cnh\tidb\Jobcard` (**rangé dans tidb**) ; 2020 : `…\Bayonne\CNH\TIDB\workspace\master\jobcard`, `…\branches\JOBCARD`, `…\master\jobcard-api` ; copie : `PC FT\ECMO0250\Documents\Perso\Template\jobcard` ; suivi : `…2023-04-27\Users\cmoulian\OneDrive - Capgemini\DJC Tracking Activity` | 2020, 2022, 2023 + 1 copie |
| TIDB — Iveco/CNH | 2023 : `…\2023-04-27\capgemini\cnh\tidb` ; 2022 : `…\2022-09-26\capgemini\cnh\tidb` (hors `Jobcard`) ; 2020 : `…\Bayonne\CNH\TIDB` (hors `workspace\…\jobcard`) | 2020, 2022, 2023 |
| GXX — France Travail | `PC FT\poleemploi\1_Projets\GXX` (3,4 Go) ; `PC FT\ECMO0250\IdeaProjects\workspace_GXX` | 1 |
| PICOP — La Banque Postale | **introuvable sur D:** | — |

**Autres projets trouvés, non cités par Cyril** :
- `…\Bordeaux\Pappis` (13 Go, 2014-2019 : prévention des chutes, « compagnon »), lié à Ange Gardien ?
- `…\Bordeaux\IA RH` (5,7 Go)
- `PC FT\poleemploi\1_Projets\G2A` (1,2 Go)
- `…\1_Projets\sldng-quarkus`

Également : `PC FT\programisto` (Katas, Déplacements, Administratif, Bulletins de salaire) ; `…\Documents\Capgemini\{Formations, Career, Administratif, Scrum Master, CVs, Hackathons, Comité des jeux, Cap sur le code}`.

**« Projets vidéo »** (à regarder par Cyril) : `Sauvegardes\PC Capgemini\2020-10-20\Images\Projets vidéo` (12,5 Go, 8 343 fichiers, 2020, sans sous-dossier) et `Sauvegardes\PC Capgemini\2022-09-26\Users\cmoulian\Pictures\Projets vidéo` (4,6 Go, 2 309 fichiers, 2022, sans sous-dossier).

### Arborescence Travail proposée
```
Travail\
  Capgemini\
    Projets\
      Léon Grosse - Bonita\
      Ange Gardien\            (+ Pappis si c'est le même projet)
      IA RH\
      Iveco-CNH - DJC\         dernière version = 2023 ; _Historique\2022-09-26\, _Historique\2020-10-20\
      Iveco-CNH - TIDB\        idem
    Formations\  Carrière\  Administratif\  Scrum Master\  Hackathons\ …
    Poste\                     (bureau, téléchargements, profils annexes, agents d'entreprise)
  Programisto\
    Projets\
      France Travail - GXX\
      France Travail - G2A\    (à confirmer)
      La Banque Postale - PICOP\   (rien sur ce disque)
    Mission France Travail\    (poleemploi : Outils, Formations, Suivi, Scrum Master, Administratif)
    Entreprise\                (programisto : Katas, Déplacements, Administratif, Bulletins de salaire)
    Poste\
```
Point délicat : en 2022, `Jobcard` est **dans** `tidb`. Il faut donc extraire une sous-branche. C'est permis, le rapport le signalera, et le rapprochement sera prouvé par empreintes au cycle de copie.

### Décisions de Cyril (15/11, suite)
- **Pappis** et **Ange Gardien** sont deux projets distincts, chacun avec son dossier.
- **IA RH**, **G2A** et **Pappis** sont de vrais projets.
  - Pappis et IA RH sont chez Capgemini.
  - G2A est rangé chez Programisto avec France Travail, puisqu'il se trouve dans `poleemploi\1_Projets`. **À confirmer.**
- **sldng-quarkus** : sous-projet de France Travail, une bibliothèque commune aux autres projets → `Programisto\Projets\France Travail - sldng-quarkus (bibliothèque)\`.
- **PICOP** : abandonné (2025-2026, absent de ce disque).
- **« Projets vidéo »** : c'est du perso. Cyril les déplace lui-même vers le disque G:.
  - Conseil : copier, vérifier, puis seulement supprimer de D:.
  - Après toute modification de D:, refaire le scan et le plan : le passage 2 détecterait l'écart.

### Autres contenus personnels repérés sur les PC de travail (noms de dossiers seulement)
- Copie 2020 :
  - `Documents\Perso\banque` (10 Mo) ;
  - `Documents\Perso\travaux aménagements\dressing` (9,4 Go de photos) ;
  - `Vidéos` (174 Mo) à regarder.
- Copie 2022, profil cmoulian :
  - `Documents\Perso\Sauvegarde gopro ski …` (13,2 Go de vidéos de 2013) ;
  - `Documents\Perso\{costume, Dossier Cyril Moulian, mobilité, archive …mypeopledoc}` ;
  - `Documents\clef usb ikea …` (50 Mo) ;
  - `Downloads\update voiture` (0,7 Go).
- Copie 2023, profil cmoulian : `Documents\Perso\Save …` (59 Go, sauvegarde du téléphone d'un proche : DCIM + Pictures).
- PC FT, profil ECMO0250 :
  - `Documents\Perso\{Coding Game, Suivi electrique, Voiture, un dossier familial}` ;
  - `Pictures` (8 photos de 2023).
  - `Documents\Perso\Template` est une copie du projet jobcard (travail).
- PC FT : `programisto\4 - Bulletins de salaire` (administratif personnel lié à l'employeur).
