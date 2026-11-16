# Essai réel de `copie.py` sur des copies (cycle 4b)

*Avant toute copie du vrai disque. Sur le PC du boulot, avec le disque familial branché (E: au boulot). Tout se passe dans des dossiers d'essai neufs : le disque de 1 To n'est jamais la destination, et seule l'étape 9, facultative, le touche (lecture seule, aller et retour).*

Tout se lance depuis **PowerShell**, dans le dossier `C:\Users\CyrilMOULIAN\Perso\Claude\TriSauvegardes`.

## 1. Tests automatisés
```powershell
python -m pytest -q
```
Attendu : tout réussi, sauf quelques tests ignorés (propres à Linux).

## 2. Fabriquer une source de test
```powershell
python tests\essai_reel_copie.py preparer C:\Users\CyrilMOULIAN\Perso\Claude\essai_copie\source --gros
```
Le script crée environ 340 fichiers :
- un chemin de plus de 260 caractères ;
- des noms Unicode ;
- des dates de 1970, 1979 et 2110, hors de la plage d'exFAT ;
- des noms à espace ou point final ;
- un vrai fichier `notes.partiel` ;
- un fichier de 5 Go (`--gros`, facultatif).

## 3. Plan de la source de test
```powershell
python trisauvegardes.py plan C:\Users\CyrilMOULIAN\Perso\Claude\essai_copie\source --sortie C:\Users\CyrilMOULIAN\Perso\Claude\essai_copie\rapports
```
Attendu : `plan_….csv` COMPLET. L'en-tête du rapport indique « Disque : série …, NTFS ».

## 4. Contrôle à blanc
```powershell
python trisauvegardes.py controler <PLAN.csv> C:\Users\CyrilMOULIAN\Perso\Claude\essai_copie\source E:\_essai_copie --sortie C:\Users\CyrilMOULIAN\Perso\Claude\essai_copie\rapports
```
Attendu :
- « CONFORME » ;
- source « pas en lecture seule », ce qui est normal ici ;
- destination exFAT, avec la taille des blocs et la place nécessaire.

Rien ne doit apparaître sur E:.

## 5. Copie, coupée deux fois
```powershell
python trisauvegardes.py copier <PLAN.csv> C:\Users\CyrilMOULIAN\Perso\Claude\essai_copie\source E:\_essai_copie --accepter-source-inscriptible --sortie C:\Users\CyrilMOULIAN\Perso\Claude\essai_copie\rapports
```
1. Vérifier le récapitulatif : « LaComteMemo », 5,0 To, exFAT, « NOUVEAU dossier ». Taper `COPIER`.
2. Pendant la copie du gros fichier, faire **Ctrl+C**. Attendu : « INTERROMPUE », code 130.
3. Relancer la même commande. Le récapitulatif doit dire « REPRISE ». Pendant la copie, ouvrir un **autre** PowerShell et taper `taskkill /F /IM python.exe`.
4. Relancer une dernière fois. Attendu : « COPIE TERMINÉE — À VÉRIFIER ». Le rapport peut indiquer un fichier « adopté sous preuve », et les fichiers de 1970, 1979 et 2110 en « date non conservée ».

## 6. Vérification après éjection
1. Éjecter E: (« Retirer le périphérique en toute sécurité »), puis le rebrancher.
2. Lancer :
   ```powershell
   python trisauvegardes.py verifier E:\_essai_copie --apres-ejection --sortie C:\Users\CyrilMOULIAN\Perso\Claude\essai_copie\rapports
   ```
   Attendu : **COMPLET**, code 0.

## 7. Une copie fausse est détectée puis réparée
1. Modifier un octet d'une copie :
   ```powershell
   python tests\essai_reel_copie.py corrompre E:\_essai_copie
   ```
2. `verifier` → INCOMPLÈTE. Le fichier faux est dans `E:\_essai_copie\_TriSauvegardes\rejets\`.
3. `copier` → la copie est refaite depuis la source.
4. `verifier --apres-ejection` → COMPLET.

## 8. Comparaison (facultatif, si une clé USB ou un autre disque est disponible)
1. Faire `copier` du même plan vers ce 3ᵉ volume, puis l'éjecter et le vérifier.
2. Lancer `verifier E:\_essai_copie --apres-ejection --comparer <3ᵉ volume>`. Attendu : **PROUVÉE**.

## 9. Lecture seule par diskpart (facultatif, sur une clé USB de test de préférence)
1. Dans une invite **administrateur** : `diskpart`, `list volume`, `select volume N`, `attributes volume set readonly`, `exit`.
2. Débrancher puis rebrancher le volume.
3. Lancer :
   ```powershell
   python -c "import plan; print(plan.identite_volume('X:/'))"
   ```
   Attendu : `'lecture_seule': True`.
4. Remettre en écriture avec `attributes volume clear readonly`.
5. Si le drapeau reste à `False`, refaire l'essai avec `attributes disk set readonly` après `list disk` et `select disk N`, puis noter laquelle des deux marche.

## 10. À me rapporter
- La sortie de `pytest`.
- Les lignes de titre et de bilan des rapports `controle_`, `copie_` et `verification_`, et le nombre de « date non conservée ».
- Tout message inattendu ou trace Python.
- Le résultat de l'étape 9.

Les dossiers d'essai (`essai_copie` sur C: et `E:\_essai_copie`) ne contiennent que des données de test. L'outil ne les supprime jamais : c'est à Cyril de les retirer quand l'essai est validé.

## Résultats de l'essai du 16/11/2026 (PC du boulot, Windows 11, Python 3.12, destination exFAT « LaComteMemo »)

| Étape | Résultat |
|---|---|
| 1. Tests | 321 réussis, 16 ignorés (propres à Linux) |
| 2-3. Source piégée et plan | 331 fichiers (chemin de 386 caractères, Unicode, espace et point finals, dates 1970/1979/2110, 5 Go) ; plan COMPLET |
| 4. Contrôle à blanc | Conforme ; un 1ᵉʳ essai avec E: absent a révélé une erreur brute → refus clair ajouté |
| 5. Copie | faute de frappe à la confirmation → abandon sans écriture ; copie terminée ; blocs exFAT de 256 Ko pris en compte |
| 6. Vérification après éjection | COMPLET |
| 7. Octet corrompu | détecté par l'empreinte (taille et date inchangées), déplacé dans `rejets\` (pas supprimé), recopié seul en reprise, COMPLET |
| Coupures (2ᵉ destination) | Ctrl+C dans le gros fichier → INTERROMPUE ; `taskkill /F` → reprise propre, temporaire supprimé, COMPLET après éjection |

Corrections issues de l'essai :
- **exFAT** : Windows arrondit la date de modification à la seconde paire suivante (mesuré : écart de +0,95 à +1,02 s). La tolérance passe de 10 ms à 2 s ; avant cela, tous les fichiers étaient notés « date non conservée ». Seules les dates hors de la plage d'exFAT (1970, 1979, 2110) le sont désormais.
- **Affichage** : progression pendant un gros fichier, nombre de fichiers par seconde, temps restant estimé sur les fichiers et les octets.

Restent à faire : l'étape 8 (comparaison, avec un 3ᵉ volume) et l'étape 9 (lecture seule par diskpart). Un point de performance est ouvert : 17 à 25 petits fichiers par seconde vers le disque USB exFAT, soit 11 à 16 h pour les 963 354 fichiers du disque de 1 To (le débit des gros fichiers est bon : environ 90 Mo/s).
