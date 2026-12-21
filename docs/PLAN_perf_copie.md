# Plan du cycle 4d : performance de la copie (`copie.py` 1.1)

*18 décembre 2026, version 1. Ce cycle repart de `4d2e214` (cycle 5a) et du travail du 16/11 jamais relu (`modifs-non-commitees.patch`, +178 lignes dans `copie.py` et `tests/test_copie.py`). Il tient compte de la review de Mistral du 07/12 (mesures seulement).*

## 1. Point de départ

**Le problème.** Lors de l'essai du 16/11, on copiait 17 à 25 petits fichiers par seconde vers le disque USB exFAT. Pour les 963 354 fichiers du disque de 1 To, cela fait 11 à 16 heures. Les gros fichiers, eux, passent à environ 90 Mo/s.

**Ce que disent les mesures de Mistral** : 3 000 fichiers de 2 Ko, sur C: en NTFS.
- **Le premier passage coûte surtout l'ouverture des fichiers** : 14 ms par ouverture au premier passage, moins de 1 ms ensuite. C'est très probablement l'antivirus, qui inspecte chaque fichier lu ou créé pour la première fois.
- **Le code lui-même coûte peu**, par fichier :
  - un `makedirs`, environ 0,7 ms, alors que le dossier existe presque toujours déjà ;
  - une suppression du temporaire, environ 0,2 ms, alors qu'il n'existe déjà plus ;
  - un `stat` de relecture de la date, environ 0,09 ms ;
  - un renommage, environ 2 ms, qui est nécessaire : c'est lui qui garantit qu'une copie n'apparaît que complète.
- **Son résultat « 1 031 fichiers/s sans disk_usage » est faux** : la copie s'arrêtait d'entrée, faute de place simulée.

**Conséquence, dite franchement : le gain attendu sur le code est modeste**, de l'ordre de 1 ms sur environ 40 à 50 ms par fichier vers l'USB. Le vrai livrable de ce cycle est le **chronométrage par étape**, mesuré sur le vrai disque USB. Il dira où passent les 40 à 50 ms : antivirus, exFAT, USB ou code. On décidera ensuite, sur des chiffres, si une autre piste vaut le coup.

## 2. Ce qui est repris du 16/11

1. **Chronométrage par étape**, séparé pour les fichiers de moins de 1 Mo et les autres. Les étapes mesurées :
   - le contrôle de place ;
   - le contrôle de la source ;
   - l'ouverture de la source ;
   - la création des dossiers ;
   - la création du temporaire ;
   - la boucle lecture, empreinte et écriture (lecture et écriture aussi isolées) ;
   - le recontrôle de la source ;
   - la date ;
   - le renommage ;
   - le journal.
   
   Le résultat va dans une section « Temps par étape » du rapport `copie_….md`, et une ligne par taille de fichiers dans le journal de la commande. **Purement informatif** : il ne change ni la décision ni le statut.
2. **Cache des dossiers créés** : chaque dossier de destination n'est créé qu'une fois par exécution, au lieu d'un `makedirs` par fichier.
   - Si le dossier a disparu entre-temps, le renommage échoue avec `FileNotFoundError`. Le dossier est alors oublié du cache et recréé, puis le renommage est retenté **une seule fois**.
   - Si le temporaire lui-même a disparu (antivirus…), la copie s'arrête, comme aujourd'hui pour une erreur de destination.
3. **Temporaire supprimé seulement s'il peut exister**, au lieu de chaque fois. Si la création exclusive (`xb`) rencontre quand même un temporaire, il est supprimé et la création est retentée une fois.
   - Une erreur de suivi ne peut rien abîmer, dans un sens comme dans l'autre :
     - si on le croit absent alors qu'il est là, la création exclusive échoue, et on le supprime puis on réessaie ;
     - si on le croit présent alors qu'il ne l'est pas, sa suppression ne trouve rien (`FileNotFoundError`, déjà ignorée).
   - Le temporaire reste à chemin fixe, hors de l'arbre rangé : c'est toujours la seule suppression de l'outil.

## 3. Ce qui n'est PAS repris

**La date « devinée » sur exFAT.** Le 16/11, la relecture de la date posée (`stat`) était remplacée, sur exFAT et FAT, par une prédiction : « la date est-elle dans la plage 1980-2107 ? ». On gagnait environ 0,09 ms par fichier, mais on remplaçait une **vérification** par une **supposition**, qui dépend en plus du fuseau horaire et de la façon dont Windows arrondit. La relecture reste.

## 4. Version, compatibilité

- `copie.py` passe en 1.1. Le format du journal, du marqueur et des rapports ne change pas, à part la nouvelle section. Une copie commencée en 1.0 se reprend en 1.1, et l'inverse aussi.
- Rien ne change pour la reprise, l'adoption sous preuve, la vérification et la comparaison.

## 5. Tests

**Repris du 16/11 :**
- la section « Temps par étape » dans le rapport ;
- le dossier de destination disparu en route, recréé (puis la vérification après éjection trouve les copies perdues avec lui, et la reprise les refait) ;
- le temporaire inattendu, supprimé puis réessayé ;
- le test de date bornée en silence, qui reste valable pour NTFS **et** exFAT, puisque la relecture est gardée.

**Nouveaux :**
- un seul `makedirs` par dossier de destination, compté par un espion ;
- une seule suppression du temporaire au démarrage, puis aucune suppression par fichier, comptée de la même façon ;
- le temporaire disparu avant le renommage : arrêt, aucun fichier final créé ;
- le dossier disparu **et** le temporaire disparu : arrêt ;
- un fichier qui a pris la place d'un dossier de la cible, pendant la copie : échec « collision », jamais d'écrasement ;
- une reprise après Ctrl+C, puis une reprise après arrêt brutal pendant le renommage, avec le cache vide au redémarrage ;
- le chronométrage cohérent : la somme des étapes est au plus égale à la durée de la copie, et les deux tailles sont comptées ;
- l'absence de chrono quand rien n'est copié (tout déjà fait) : pas de section vide.

**Contrôle par mutation** de chaque nouvelle garde : le cache, la relance unique, le suivi du temporaire, la suppression avant relance.

## 6. Essai réel

Il compare l'**avant** et l'**après** sur le même disque USB exFAT, avec la même source. Il faut un disque ou une clé USB en exFAT, avec quelques Go libres.

1. **Source de mesure** : `tests\essai_reel_copie.py preparer … --petits 5000` (nouvelle option). Elle ajoute 5 000 fichiers de 2 à 20 Ko, répartis dans 50 dossiers, à la source piégée habituelle. C'est assez pour mesurer, et la copie ne prend que quelques minutes.
2. **Avant** : copie avec le code actuel (`4d2e214`) vers `X:\_essai_perf_avant`. On note les fichiers par seconde donnés par le rapport.
3. **Après** : copie avec la 1.1 vers `X:\_essai_perf_apres`. On note les fichiers par seconde et la section « Temps par étape ».
4. **L'antivirus** : refaire l'étape 3 vers un 3ᵉ dossier, pour voir l'effet du premier passage sur la source, dont les fichiers ont déjà été lus.
5. **Vérification après éjection** de la copie « après » : COMPLET.
6. **Coupures** : un Ctrl+C, puis un `taskkill /F` pendant la copie « après », puis une reprise. Attendu : COMPLET après éjection.

**Décision ensuite, sur les chiffres** : soit on s'arrête là, soit on vise une étape dominante. Par exemple, si l'ouverture domine, la piste serait une exclusion antivirus du dossier de destination. Ce réglage est à demander à la DSI pour le PC du boulot, et il est hors du code.

## 7. Relecture hostile du plan (18/12)

1. **« Optimiser » sans mesure** : le gain sur le code est faible. → Le plan le dit, et fait du chronométrage le vrai livrable.
2. **Le cache masque un disque débranché** : avant, le `makedirs` de chaque fichier échouait aussitôt. → Le temporaire est créé à chaque fichier, et cette création échoue de la même façon (arrêt « destination »). Un test le vérifie.
3. **Le cache masque un dossier supprimé à la main pendant la copie** → Relance unique au renommage. Les copies perdues avec le dossier sont signalées « absentes » par la vérification, puis refaites par la reprise. Un test le vérifie.
4. **Le suivi du temporaire se trompe** → C'est sans danger dans les deux sens (§2.3). Les tests forcent les deux cas.
5. **Le chronométrage ralentit** : environ 12 appels à `perf_counter` par fichier, plus 2 par bloc de 8 Mo, soit moins de 0,01 ms. Il n'est pas désactivable, c'est voulu : la mesure sert à chaque copie réelle.
6. **Mesurer sur C: ne dit rien de l'USB** (c'est le défaut de la review de Mistral). → L'essai se fait vers le vrai disque USB exFAT, avant et après, avec la même source.
7. **Le patch du 16/11 n'a jamais été relu** → Il est relu ligne par ligne dans ce cycle, comme du code neuf.

## 8. Code (18/12) : relecture hostile et mutations

**Relecture du patch du 16/11**, ligne par ligne, comme du code neuf. Trois corrections :
1. **Nouvel essai après un dossier disparu.** Si c'est un **fichier** qui avait pris la place du dossier, la recréation échouait avec `FileExistsError`, et cette erreur était attrapée par le cas « nom déjà pris (casse ou nom court) ». Le message était donc trompeur. → Échec « un fichier occupe la place d'un dossier de la cible », temporaire retiré, rien d'écrasé.
2. **Sous Linux**, un fichier à la place d'un dossier donne `NotADirectoryError`, et non `FileNotFoundError`. → Les deux sont traités pareil.
3. **Code mort.** Le retrait du dossier du cache puis sa remise en cache s'annulaient : le dossier y reste simplement. Les mutations l'ont montré.

**Retiré du patch** : la date devinée sur exFAT (`PLAGE_DATES`). Le test de date bornée en silence tourne désormais sur exFAT, avec relecture.

**Contrôle par mutation** des nouvelles gardes, sans bytecode en cache. **13 mutations, 11 détectées.** Les deux survivantes sont équivalentes par construction, grâce à l'auto-réparation décrite au §2.3 :
- « ne jamais supprimer le temporaire avant de le recréer » : la création exclusive le trouve, le supprime et réessaie ;
- « croire au départ qu'il n'y a pas de temporaire » : il est de toute façon supprimé explicitement au démarrage de chaque copie.

**Tests** : 439 réussis sous Linux (1 ignoré), dont 9 nouveaux pour ce cycle et 1 pour `preparer --petits`.

## 9. Essai réel du 18/12 (clé USB NTFS F:, PC du boulot) : premières mesures

Source : 5 330 fichiers (58,1 Mo) sur C:, copiés vers trois dossiers neufs de F:.

| Copie | Version | Durée | Fichiers/s |
|---|---|---:|---:|
| `_essai_perf_avant` | 1.0 | 504 s | 10,6 |
| `_essai_perf_apres` | 1.1 | 320 s | 16,7 |
| `_essai_perf_apres2` | 1.1 | 390 s | 13,7 |

**Ce n'est pas un gain du code.**
- La 1.0 passait en premier : elle a payé la première lecture de la source par l'antivirus.
- Les deux passages de la 1.1, avec le même code, diffèrent eux-mêmes de 20 %.
- Les étapes que le code a réduites coûtent maintenant 0,14 à 0,28 ms (dossiers), sur 59 à 73 ms par fichier.

C'est ce que le plan annonçait : un gain de code modeste, et un chronométrage qui sert à comprendre.

**Où passe le temps** (ms par fichier, passage `_apres` puis `_apres2`) :

| Côté | Étape | `_apres` | `_apres2` |
|---|---|---:|---:|
| Source (C:) | lecture | 24,2 | 15,4 |
| Source (C:) | ouverture | 0,5 | 17,7 |
| Destination (clé) | fermeture et empreinte (lecture-écriture moins lecture et écriture) | ≈ 16 | ≈ 23 |
| Destination (clé) | renommage | 9,5 | 9,1 |
| Destination (clé) | date, posée puis relue | 5,3 | 4,4 |
| Destination (clé) | création du temporaire | 2,0 | 1,7 |
| Code | dossiers, journal, contrôles, place | < 1,5 | < 1,5 |

**Ce qu'on en tire :**
1. **Côté source, 15 à 40 ms par fichier.** Lire un fichier de 2 à 20 Ko sur un SSD prend normalement moins de 1 ms. Ce coût, qui change d'un passage à l'autre, est presque sûrement l'**antivirus**, qui inspecte chaque fichier ouvert. Lors de la vraie copie, la source sera `D:`, et ses fichiers seront inspectés de la même façon. La piste est une exclusion antivirus, à demander à la DSI. Elle est hors du code.
2. **Côté destination, environ 30 ms par fichier sur cette clé** : écriture effective à la fermeture, renommage, date. C'est typique d'une clé USB bon marché avec de petits fichiers. La vraie destination sera un disque dur, le MyBook en NTFS ou DisqueFamilial en exFAT, au comportement différent. **À mesurer sur l'un d'eux** avant toute autre décision.
3. **Le code n'est plus en cause** : moins de 1,5 ms par fichier en tout.

**Exactitude** : 0 échec, 0 écart et aucune date perdue sur les trois copies. La vérification de `_essai_perf_apres` trouve 5 330 copies identiques (sans éjection : « cache possible »).

**Reste à faire avant le commit** : les coupures avec la 1.1 (Ctrl+C, `taskkill /F`, reprise), puis une vérification après éjection. Le suivi du temporaire et le cache changent la façon de reprendre.
