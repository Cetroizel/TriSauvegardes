# Plan — photos et vidéos du disque de 1 To, puis sauvegarde rangée, tout sur G:

*15 novembre 2026, version 3. Elle simplifie la v2 après les réponses de Cyril. L'instance isolée, le transit et la fusion sont abandonnés. Il n'y a pas de code à écrire côté TriPhotos (commit `f0378ac`).*

## 1. Point de départ et but
**Point de départ.** La photothèque finale n'existe pas encore. Il y a eu des scans et des essais, mais aucune photothèque définitive. Il n'y a donc rien à fusionner.

**But.** Tout finit sur G: (4 To) :
- `G:\Phototheque` : toutes les photos et vidéos, y compris celles du disque de 1 To ;
- la **sauvegarde rangée** de TriSauvegardes : tout le reste du disque de 1 To, sans les photos déjà dans la photothèque.

## 2. Décisions de Cyril (15/11)
- **Une seule photothèque, une seule base.** Le disque de 1 To devient une source de plus de la base principale de TriPhotos (option A du LISEZMOI §15), à côté des autres. Ni instance isolée, ni transit, ni fusion. Disparaissent du même coup : la date douteuse « blanchie » par la fusion, la place du transit, et la suppression du transit sans délai.
- **Ordre : TriPhotos d'abord, TriSauvegardes ensuite.** TriPhotos construit la photothèque, puis met à l'écart sur le disque de 1 To les photos qui y sont entrées (les compagnons étant mis à l'abri avant). TriSauvegardes analyse ensuite ce qui reste et le copie rangé. Il n'y a donc pas de double copie des photos.
- **Photos des dossiers « Famille »** : dans la photothèque.
- **« Projets vidéo »**, caméscope et caméra d'action : copiés entiers par TriSauvegardes. Ils sont exclus de TriPhotos, pour qu'un montage ne soit pas éparpillé par date.
- **Dossiers illisibles** : sans objet. Le scan du 14/11 compte 0 erreur d'accès.
- **Délai avant suppression définitive** : Cyril trouve que l'attente lui fait perdre le courage de supprimer. Le projet impose 7 jours. Proposition : garder les 7 jours, avec un rappel programmé pour la commande finale (à confirmer).

## 3. Étapes

| N° | Étape | Condition de passage |
|---|---|---|
| 0 | Choisir le PC : celui de la base principale (PC perso, `G:\TriPhotos`). Y brancher le disque de 1 To et G:. Relever la place libre de G:. Copier la base principale (§16) | Place libre ≥ besoin (section 4) |
| 1 | Qualifier l'outil : expliquer les 5 erreurs de copie de l'essai n° 1, `pytest` vert, mini-essai chemins longs et OneDrive. Aucun essai réel ne vise le disque de 1 To (`essai_1.ps1` écrit sur `D:`) | Tout vert |
| 2 | Exclusions de TriPhotos, dérivées de `regles_D.csv` : `Travail\…` et `Études\…` exclus ; `Perso\…` et `Famille\…` imbriqués dessous gardés (`inclure_toujours`) ; régénérable exclu ; « Projets vidéo » exclus. `date_telephone_fiable = false` pour ce disque | Liste relue |
| 3 | Inventorier toutes les sources, dont le disque de 1 To (`scan --exclure`) | Médias comptés et rapprochés du scan TriSauvegardes ; erreurs expliquées |
| 4 | Plan unique ; revue chiffrée sans regarder les photos (`rapport`, `exporter exclus`, « Images diverses » par dossier) | « NON pris en compte » vide ou accepté nommément |
| 5 | Essai sur échantillon, puis annulation | Résultat conforme |
| 6 | `appliquer` vers `G:\Phototheque` ; `controle --complet` | `COMPLET` |
| 7 | `sauvegarde` de la photothèque sur un **autre disque physique** que G:, puis `--verifier` | `PROUVÉE` |
| 8 | Ménage TriPhotos sur le disque de 1 To : mise à l'écart, puis suppression définitive après 7 jours | Essais réels du ménage refaits (hors disque de 1 To) ; relecture avant la première mise à l'écart |
| 9 | TriSauvegardes : nouveau scan et plan du reste (quarantaine TriPhotos exclue), puis copie vérifiée (cycle 4b) vers G: | Plan COMPLET, copie vérifiée |
| 10 | 2ᵉ copie de la sauvegarde rangée sur l'autre disque physique, puis ménage final du disque de 1 To | Deux copies prouvées |

## 4. Place sur G:
- **Photothèque** : 1 140 Go prévus le 8/11 hors disque de 1 To, plus les photos nouvelles de ce disque (au plus environ 450 Go, moins ce qui est déjà connu).
- **Sauvegarde rangée sans les photos** : de l'ordre de 150 à 200 Go.
- **Total** : de l'ordre de 1,8 To au pire, plus ce que G: contient déjà.

## 5. Questions ouvertes
1. Le disque de 1 To est-il un disque externe, qu'on peut emporter sur le PC perso ?
2. Quel « autre disque physique » pour la copie de secours ? Le 2ᵉ disque de 4 To contient lui-même d'anciennes sauvegardes, donc c'est aussi une source.
3. Rappel programmé à J+7 pour la suppression définitive : oui ou non ?
