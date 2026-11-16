# Rangement cible — version 5 (simplifiée après avis hostile)

*15 novembre 2026. La v4 a été soumise à un avis hostile indépendant (modèle Fable) : 8 bloquants, 8 importants. Verdict : « pas codable en l'état », parce qu'elle contredisait l'invariant existant et ouvrait deux voies de perte (outils écartés, extractions dans les workspaces). La v5 retient sa version simplifiée. L'historique est dans `PROPOSITION_rangement_contexte.md` et, en fin de ce document, la liste des corrections.*

## Le dispositif en 10 règles
1. **Premier niveau** : `Travail\`, `Études\`, `Perso\`, `Famille\`, `Non classé\`. Il n'y a plus de premier niveau « À confirmer » : l'AppData reste dans son profil, marqué « à confirmer » dans le plan.
2. **Une règle = un dossier source réel → un dossier destination unique.** La destination est le **nouveau nom** du dossier source : son contenu y est conservé tel quel.
3. **Héritage par dossier** : un dossier suit la règle de son parent, sauf s'il a sa propre règle (chemin **exact**). Il n'y a ni préfixe de chaîne (donc `jobcard-api` n'est jamais capté par `jobcard`), ni joker, ni « sauf », ni « ne pas copier ».
4. **Squelette de règles généré par l'outil** à partir des dossiers réels. Cyril ne remplit que les destinations. Une source qui n'existe pas bloque le plan.
5. **La décision copier ou régénérable reste celle du scan.** Une règle ne change que la cible. Une règle sur ou sous du régénérable « sûr » est une erreur.
6. **Chaque copie d'un projet reste entière**, dans `<Projet>\<date ou origine>\`, de façon symétrique : la dernière version est simplement la date la plus récente. Aucune extraction de sous-projet, aucun workspace découpé.
7. **Chaque poste reste entier** dans `Travail\<employeur>\Poste\<date>\`, AppData compris (marqué « à confirmer »). Seuls en sortent les dossiers qui ont leur propre règle.
8. **`Documents\Perso` d'un PC de travail va par défaut dans `Perso\À trier\<origine>\`.** Les sous-dossiers qui ont leur propre règle en sortent : photos, administratif, ou le `Template\jobcard` qui retourne au travail.
9. **Deux règles vers la même destination (sans casse) : erreur, aucun plan.** **Règle vide ou contenu d'une règle qui tomberait dans une autre : plan INCOMPLET.** *(Précisé au cycle 4a.)* Le renommage `~empreinte` ne sert qu'à l'intérieur d'une règle.
10. **Copie 1 → 1 avec empreintes**, sans aucune fusion. L'index de provenance, c'est le plan plus les empreintes. Doublons, historique git, outils et ménage viennent **après** la copie vérifiée, sur rapport et décision.

## Tableau de correspondance (chemins relatifs à la racine du disque D:)

### Travail\Capgemini\
| Destination | Source |
|---|---|
| `Projets\Iveco-CNH (DJC, TIDB)\2023-04-27\` | `Sauvegardes\PC Capgemini\2023-04-27\capgemini\cnh` (contient `jobcard` = DJC et `tidb`) |
| `Projets\Iveco-CNH (DJC, TIDB)\2022-09-26\` | `Sauvegardes\PC Capgemini\2022-09-26\capgemini\cnh` (DJC était dans `tidb\Jobcard`) |
| `Projets\Iveco-CNH (DJC, TIDB)\2020-10-20\` | `Sauvegardes\PC Capgemini\2020-10-20\Documents\Capgemini\Projets\Bayonne\CNH` |
| `Projets\Iveco-CNH (DJC, TIDB)\PC FT - copie jobcard\` | `Sauvegardes\PC FT\ECMO0250\Documents\Perso\Template` |
| `Projets\Iveco-CNH (DJC, TIDB)\Suivi DJC\` | `Sauvegardes\PC Capgemini\2023-04-27\Users\cmoulian\OneDrive - Capgemini\DJC Tracking Activity` |
| `Projets\Léon Grosse - Bonita\` | `…\2020-10-20\Documents\Capgemini\Projets\Bordeaux\LeonGrosse` |
| `Career\Bonita, again !\` | `…\Projets\Bayonne\Bonita, again !` (2 fichiers : `CV_Propale_CMN.pptx`, `CV_Propale_Example.pptx` : des CV pour une proposition commerciale, pas un projet) |
| `Projets\Ange Gardien\` | `…\Projets\Bordeaux\AngeGardien` |
| `Projets\Ange Gardien - dépôt git\` | `Sauvegardes\PC Capgemini\2020-10-20\AngeGardien-git` |
| `Projets\Pappis\` | `…\Projets\Bordeaux\Pappis` |
| `Projets\IA RH\` | `…\Projets\Bordeaux\IA RH` |
| `Projets\Bordeaux - divers\`, `Projets\Bayonne - divers\` | reste de `…\Projets\Bordeaux` et `…\Projets\Bayonne` (s'il existe) |
| `Formations\`, `Career\`, `Administratif\`, `Scrum Master\`, `Hackathons\`, `Comité des jeux\`, `Cap sur le code\` | `…\2020-10-20\Documents\Capgemini\<même nom>` |
| `Onboarding\` | `…\2020-10-20\Images\OnBoarding_RaceltteGemini` |
| `Poste\2020-10-20\` | `Sauvegardes\PC Capgemini\2020-10-20` (le reste) |
| `Poste\2022-09-26\` | `Sauvegardes\PC Capgemini\2022-09-26` (le reste : profils, ProgramData, outils…) |
| `Poste\2023-04-27\` | `Sauvegardes\PC Capgemini\2023-04-27` (le reste) |

### Travail\Programisto\
| Destination | Source |
|---|---|
| `Mission France Travail\` | `Sauvegardes\PC FT\poleemploi` **entier** (structure `0_` à `5_` conservée, GXX, G2A et sldng-quarkus compris) |
| `Mission France Travail\workspace_GXX (PC)\` | `Sauvegardes\PC FT\ECMO0250\IdeaProjects\workspace_GXX` |
| `Entreprise\` | `Sauvegardes\PC FT\programisto` (sauf les bulletins) |
| `Poste\` | `Sauvegardes\PC FT\ECMO0250` (le reste) |

### Études\IUT\
| Destination | Source |
|---|---|
| `DUT INFO\` | `Sauvegardes\PC IUT\DUT INFO` |

### Perso\
| Destination | Source |
|---|---|
| `Musique\PC IUT\` | `Sauvegardes\PC IUT\Musiques` |
| `PC IUT - divers\` | `Sauvegardes\PC IUT` (le reste : Images, Vidéos, Portable Cyril, Sauvegarde PC Cyril, fichiers à la racine) — à affiner |
| `Téléphones\Honor Play\` | `Sauvegardes\Téléphones\Cyril - Honor Play` (sauvegardes de téléphone : photos et autres fichiers) |
| `Photos et vidéos\Travaux jardin\` | `Sauvegardes\Travaux jardin` |
| `Photos et vidéos\Cartes SD\` | `Sauvegardes\Cartes SD` (GoPro, Nintendo, photos de mariage), sauf les clés USB |
| `Photos et vidéos\Photos Choupie\` | `Sauvegardes\Photos Choupie` **entier**, sous-dossiers d'appareils compris : une collection constituée prime sur l'appareil |
| `Photos et vidéos\Travaux aménagements\` | `…\2020-10-20\Documents\Perso\travaux aménagements` |
| `Photos et vidéos\GoPro ski 2013\` | `…\2022-09-26\Users\cmoulian\Documents\Perso\Sauvegarde gopro ski …` |
| `Projets vidéo\2020\`, `Projets vidéo\2022\` | les deux dossiers « Projets vidéo », **s'ils sont encore sur D:** (sinon retirer les règles et refaire le scan) |
| `Administratif\Banque (2020)\` | `…\2020-10-20\Documents\Perso\banque` |
| `Administratif\Capgemini\` | `…\2022-09-26\Users\cmoulian\Documents\Perso\archive …mypeopledoc` |
| `Administratif\Programisto - bulletins\` | `Sauvegardes\PC FT\programisto\4 - Bulletins de salaire` |
| `À trier\Capgemini 2020\`, `À trier\Capgemini 2022\`, `À trier\PC FT\` | les `Documents\Perso` de ces PC (le reste) |

### Famille\
| Destination | Source |
|---|---|
| `<proche du PC>\` | `Sauvegardes\PC <proche>` entier (profil conservé, AppData compris) |
| `<personne à nommer par Cyril>\Téléphone Redmi Note 10 Pro\` | `Sauvegardes\Téléphones\<prénom> - Redmi Note 10 Pro` |
| `<personne à nommer par Cyril>\Téléphone (sauvegarde 2023)\` | `…\2023-04-27\Users\cmoulian\Documents\Perso\Save …` |
| `<personne à nommer par Cyril>\Clés USB\USB 1\`, `…\USB 2\`, `…\Clé ikea\` | `Sauvegardes\Cartes SD\USB …`, `…\USB … 2`, `…\2022-09-26\…\Documents\clef usb ikea …` |

### Non copié
Le régénérable « sûr » du scan (205,8 Go), comme aujourd'hui. **Les outils sont copiés** (dans leur Poste ou leur projet). On ne décidera de les écarter qu'au ménage, outil par outil.

## Architecture dans l'outil
- `plan.py --regles FICHIER` ; le fichier est refusé s'il est sur le disque analysé. **Sans cette option, la sortie v1.2 est identique à l'octet** (test de référence).
- Repli pour les fichiers sans règle : `Non classé\<cible actuelle>`. Le rangement automatique est gardé.
- **Erreurs, sans plan (code 1)** : source en double, source absente, destination hors des premiers niveaux autorisés, destination modifiée par l'assainissement des noms, règle sur ou sous du régénérable sûr.
- **INCOMPLET** : règle qui ne capte aucun fichier, contenu d'une règle qui tomberait dans la destination d'une autre. (Deux destinations identiques : erreur, aucun plan.)
- **Traçabilité** : colonne « Règle » dans le CSV ; empreinte du fichier de règles dans la ligne de contrôle et dans le rapport.
- **Rapport de couverture** : pour chaque règle, fichiers et volume ; « Non classé » par branche ; règles imbriquées ; chemins de plus de 240 caractères, racine cible comprise.
- **Tests indispensables** :
  - `jobcard` contre `jobcard-api`, et `jobcard` contre `JOBCARD` ;
  - casse et NFC/NFD ;
  - règle imbriquée ;
  - deux règles vers une même destination ;
  - règle sous du régénérable ;
  - île `.git` ;
  - fichier posé à la racine d'une unité ;
  - invariant avec et sans règles ;
  - ordre des lignes indifférent ;
  - référence v1.2 sans règles ;
  - aucune ouverture de fichier.

## Séquencement
1. **Cycle 4a** — règles et rapport de couverture, en lecture seule. On itère sur la machine de Cyril jusqu'à ce que « Non classé » soit vide ou accepté.
2. **Cycle 4b** — copie 1 → 1 vérifiée vers le nouveau disque : empreinte à la lecture, relecture de la cible, reprise après interruption. D: reste intact ; le cycle est réversible en effaçant la cible.
3. Vérification indépendante, puis ouverture réelle de 2 ou 3 projets.
4. Rapport de doublons par empreinte, puis décisions sur l'historique, la fusion et un éventuel git.
5. Outils et ménage de D:, en dernier, avec mise à l'écart de 7 jours.

## Décisions proposées sur les questions ouvertes (à valider par Cyril)
1. `Photos Choupie\Telephone <prénom>\…` : rangé avec le reste de `Photos Choupie` (la collection reste entière). **Correction** : le lien de parenté (« enfant », « compagne ») était une **supposition** tirée des noms de dossiers, jamais confirmée ; il est retiré. Cyril nommera lui-même les personnes de Famille.
2. `Bonita, again !` : **2 CV de proposition commerciale** → `Travail\Capgemini\Career\` (à valider).
3. G2A : `poleemploi` est rangé **entier** sous `Programisto\Mission France Travail\` (validé par Cyril).
4. Profils annexes : **dans leur Poste daté** (Administrateur : 0,2 et 0,3 Go, surtout de l'AppData ; Default, Public, iC3Adapter : quelques Mo). Candidats au ménage plus tard ; Cyril : « des choses que je pourrais supprimer ».
5. Bulletins et coffre mypeopledoc : **`Perso\Administratif\<employeur>`** (validé par Cyril).

## Corrections apportées par l'avis hostile (v4 → v5)
| N° | Problème | Correction |
|---|---|---|
| B1 | sémantique des règles ambiguë | la destination est le nouveau nom du dossier source |
| B2 | plusieurs sources vers une destination | une règle = une destination unique ; destinations identiques = erreur, contenu mêlé = INCOMPLET |
| B3 | fusion par empreinte qui viderait les copies datées | aucune fusion à la copie |
| B4 | outils écartés = voie de perte | outils copiés, écartés plus tard au ménage |
| B5 | extraction de jobcard qui casse les workspaces | aucune extraction, copies entières (d'où le dossier client unique Iveco-CNH) |
| B6 | préfixe de chaîne (`jobcard` capte `jobcard-api`) | héritage par dossier, chemin exact |
| B7 | priorité règles / régénérable non définie | le scan décide, la règle ne change que la cible |
| B8 | le reste en Poste avale le perso | `Documents\Perso` → `Perso\À trier` par défaut |
| I1 | oublis | règles « reste » partout (PC IUT, Bordeaux, Bayonne…), rapport par branche |
| I2 | chemins relatifs à `Sauvegardes\` | relatifs à la racine du disque |
| I3 | saisie à la main | squelette généré |
| I4 | `_Historique` asymétrique | `<Projet>\<date>` |
| I5 | « À confirmer » ingérable | supprimé, AppData reste dans son profil |
| I6 | chemins longs | noms courts, compteur à 240 caractères avec la racine |
| I7 | Perso / Famille / Travail confondus | téléphone = sauvegarde (Perso\Téléphones), clés USB vérifiées, CV et mobilité à revoir |
| I8 | règle « Projets vidéo » conditionnelle | retirer la règle et refaire le scan si les dossiers sont déplacés |
