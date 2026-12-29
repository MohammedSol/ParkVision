# ParkVision — Diagnostic des détections externes

Ce rapport décrit la recette initiale avec le mode **Stable**, qui reste le réglage par défaut. La [comparaison des trois modes vidéo](video-analysis.md#stabilisation-par-vidéo) complète ces mesures. Le panneau et les exports vidéo indiquent désormais la valeur de `confirmation_frames` et le nom du mode réellement utilisé.

## Utilisation

Dans Image Analysis ou Video Analysis, ouvrir **Detection Debug Mode** après une analyse. Les sept options pilotent les polygones, boîtes cyan, confiances YOLO, scores IoU, états bruts en pointillé, états finaux en trait plein et identifiants. Sélectionner une ligne ou un polygone pour isoler le meilleur candidat et limiter les superpositions. Le tableau conserve les deux états en texte.

En vidéo, le lecteur montre la séquence annotée. Le panneau montre la dernière image effectivement analysée à la position du lecteur. **OBSERVED** désigne la mesure, **HELD** sa réutilisation entre deux mesures. L'horodatage et l'indice, compté depuis zéro, sont ceux de l'observation. Un véhicule numéroté est une boîte dans cette observation. Son numéro ne suit pas un véhicule entre les images.

Les exports JSON et CSV du panneau concernent cette observation. Le JSON contient les polygones et toutes les boîtes en pixels source (gauche, haut, droite, bas), sans l'aperçu JPEG. Le CSV donne une ligne par place, puis les détections sans place associée. Un identifiant vide signifie que l'intersection maximale vaut zéro. Un candidat peut correspondre à plusieurs places ou rester sous le seuil. Les exports généraux de la vidéo restent disponibles séparément.

L'image fournit les détails dans `diagnostics`. Pour une vidéo, le serveur compresse un enregistrement JSON par mesure pendant l'inférence et le conserve avec la tâche temporaire. Le client lit `GET /api/v1/analyze/video/{job_id}/diagnostics/{frame}` uniquement avec le panneau ouvert. La route décode un aperçu JPEG de la source à la demande. Elle retourne 404 pour une observation inexistante ou une tâche expirée, 409 pour un résultat indisponible. L'affichage et l'export ne sollicitent pas YOLO. Le coût de stockage croît avec les observations, les ROI et les détections. La lecture à haute fréquence peut être limitée par le décodage et le réseau.

## Audit du profil officiel

- Poids locaux `yolov8s.pt` vérifiés contre `configs/models.yaml`. SHA-256 `1f47a78bf100391c2a140b7ac73a1caae18c32779be7d310658112f7ac9aa78a`.
- OpenCV fournit des tableaux BGR uint8. Ultralytics réalise le letterboxing, la conversion en RGB et la remise à l'échelle sur la taille source. ParkVision borne ensuite les boîtes xyxy à l'image. Les ROI doivent avoir la résolution de la source, sans le bandeau de rendu. Une résolution identique ne garantit pas un cadrage identique.
- Profil CPU, entrée 1280, confiance minimale 0,05, NMS 0,5, maximum 1 000 détections. Classes COCO bicycle (1), car (2), motorcycle (3), bus (5) et truck (7). Le compteur inclut toutes les boîtes retenues dans l'image, y compris hors des places et les éventuels doublons interclasses.
- Pour une ROI polygonale P et une boîte B, IoU = aire(P ∩ B) / (aire(P) + aire(B) − aire(P ∩ B)). On conserve le maximum par place. En cas d'égalité positive, le diagnostic retient la première boîte. L'occupation brute demande un maximum supérieur ou égal à **0.3028182733514817**. Sans boîte, le maximum vaut zéro et la place est déclarée libre. La confiance de détection est distincte de ce score géométrique.
- L'image utilise un moteur neuf à une observation. Le moteur vidéo initialise l'état dès la première mesure, puis confirme un changement après trois observations consécutives. Une frame HELD ne compte jamais comme une confirmation.

## Comparaison à pixels identiques

Fichiers locaux dans Downloads, dont `parking1.mp4` et `parking1_rois.json` (1920 × 1080, 189 images, 29,97 FPS, 11 places). Les références de travail proviennent d'une lecture visuelle des images avec ROI, sans validation humaine indépendante. Une place ambiguë a été exclue sur la frame 150 (A009) et une sur la vue verticale (A080). Les résultats décrivent ces fichiers uniquement.

Extraction PNG sans perte. Comparaison du détecteur direct avec association géométrique, d'Image Analysis et de Video Analysis. Dans la passe vidéo expérimentale, seuls les indices d'échantillonnage sont imposés (0, 94, 188). Le détecteur réel et le moteur temporel restent actifs. Vérification des pixels BGR décodés par empreinte et égalité exacte des boîtes, classes, confiances, IoU, associations et états bruts entre les trois voies. La passe normale à 1 FPS est distincte.

| Frame | Temps (s) | Boîtes | Classes prédites | Référence | Brut et image | Vidéo stabilisée |
|---|---:|---:|---|---:|---:|---:|
| 0 | 0,000 | 17 | 5 car, 12 truck | 0 | 0 | 0 |
| 94 | 3,136 | 45 | 24 car, 15 truck, 5 bus, 1 motorcycle | 7 | 7 | 0 |
| 188 | 6,273 | 60 | 42 car, 18 truck | 8 | 8 | 0 |

Identité des places vérifiée sur les trois images. Aucune divergence détectée dans le prétraitement, l'inférence ou la géométrie de ces cas. Le passage du brut au résultat final explique l'écart.

### Reproduction à 1 FPS

| Frame | Boîtes | Occupées de référence | Occupées brutes | Occupées finales |
|---|---:|---:|---:|---:|
| 0 | 17 | 0 | 0 | 0 |
| 30 | 16 | 0 | 0 | 0 |
| 60 | 25 | 4 | 4 | 0 |
| 90 | 32 | 6 | 6 | 0 |
| 120 | 33 | 0 | 0 | 0 |
| 150 | 35 | 2 | 2 | 0 |
| 180 | 58 | 8 | 9 | 0 |

Le contenu change rapidement. Aucune place n'accumule trois occupations consécutives. La frame 120 est vide dans la zone étudiée. A004 et A005 sont ensuite les seules places positives deux fois de suite. À la frame 180, A004 est visiblement vide, mais la boîte 58 de classe car obtient 0,050406 de confiance et 0,70432 d'IoU. Cette fausse alerte est aussi filtrée. La dernière mesure date de 6,006 s. À 6,273 s la frame 188 est HELD et les places réellement occupées ont changé, bien que leur nombre soit identique.

Sur 76 couples place-observation évalués, le brut donne 20 VP, 55 VN, 1 FP, 0 FN. Après stabilisation, 0 VP, 56 VN, 0 FP et 20 FN. Les disponibilités erronées représentent 20/76 des places annoncées libres, dont 8/11 à la dernière mesure. Ces observations corrélées ne constituent pas 76 scènes indépendantes.

## Essais exploratoires séparés du benchmark

Trois images fixes, états bruts uniquement. Une variante à la fois, YOLOv8s CPU en série. Les essais de géométrie réutilisent les boîtes standard. IoA utilise l'intersection divisée par l'aire de la place avec le même seuil numérique, sans recalibrage. Le test de position demande que le milieu du bord inférieur de la boîte appartienne à la place avec intersection positive. Les quatre tuiles couvrent chacune 56 % de chaque dimension avec recouvrement et NMS par classe à 0,5 après translation des coordonnées.

La classe positive est OCCUPIED. Le taux de fausse disponibilité (FA) vaut FN/(VN+FN). La proportion des occupations manquées vaut FN/(VP+FN). Une précision indéfinie est indiquée par un tiret. Temps mural CPU en ms, détection et association, une mesure par variante après un échauffement initial. Les temps fluctuent avec la charge et ne permettent aucun classement fiable.

| Image et variante | Boîtes | VP/VN/FP/FN | Accuracy | Precision | Recall | F1 | FA | ms |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| parking1 188 standard | 60 | 8/3/0/0 | 1 | 1 | 1 | 1 | 0 | 3581 |
| parking1 188 confiance 0,01 | 116 | 8/2/1/0 | 0,9091 | 0,8889 | 1 | 0,9412 | 0 | 1024 |
| parking1 188 tuiles | 88 | 8/3/0/0 | 1 | 1 | 1 | 1 | 0 | 2954 |
| Verticale standard | 3 | 1/90/0/36 | 0,7165 | 1 | 0,0270 | 0,0526 | 0,2857 | 3215 |
| Verticale tuiles | 12 | 2/90/0/35 | 0,7244 | 1 | 0,0541 | 0,1026 | 0,2800 | 6188 |
| Verticale position | 3 | 0/90/0/37 | 0,7087 | — | 0 | 0 | 0,2913 | 3212 |
| carPark 0 standard | 0 | 0/11/0/57 | 0,1618 | — | 0 | 0 | 0,8382 | 6385 |
| carPark 0 tuiles | 0 | 0/11/0/57 | 0,1618 | — | 0 | 0 | 0,8382 | 13474 |

Sur `images.jpg` (551 × 556, 128 ROI), deux des trois boîtes standard se superposent presque exactement avec des classes différentes (bus et car). Seule A041 présente une intersection positive, IoU 0,7666. Changer uniquement le seuil IoU ne pourra donc pas retrouver les 36 occupations manquées. Tailles 960 et 1440, confiance 0,01 et IoA conservent une seule occupation correcte. À 0,25 il n'en reste aucune.

Sur la première image de `carPark.mp4` (68 ROI), les huit variantes donnent zéro boîte de véhicule. La défaillance se situe avant l'association. L'angle, la taille apparente et le domaine visuel sont des hypothèses à isoler. Ce test ne mesure pas la performance du clip entier. Le cas oblique à 19 ROI n'a pas été reproduit faute de source originale identifiée avec certitude dans le même cadrage.

## Suite recommandée

1. Pour les accélérés, comparer différentes cadences et confirmations temporelles sur des séquences annotées avec transitions, en mesurant aussi le retard, les oscillations et les fausses occupations. Étudier la remise à zéro après une coupe. Conserver le réglage actuel tant que les effets sur des vidéos continues restent inconnus.
2. Pour les vues verticales, annoter séparément véhicules et places sur plusieurs parkings, avec validation humaine et séparation par caméra. Mesurer les erreurs du détecteur avant de calibrer l'association. Les tuiles seules restent très insuffisantes.
3. Étudier un état indéterminé lorsque la couverture du détecteur est insuffisante. Une place sans détection ne constitue pas une preuve de disponibilité. Aucun changement de politique de production dans cette étude.

## Traces locales

Le dossier de recette ignoré par Git contient `reference.json`, les PNG extraits, les superpositions JPEG, les enregistrements détaillés par image et par voie, `comparison.json` et `comparison.csv` (372 lignes par ROI et par voie au total), `summary.csv` et `experiments.csv` (24 essais). Les scripts locaux `compare.py`, `summary.py` et `experiments.py` séparent le diagnostic des données du benchmark. Pour rejouer, copier les scripts et la référence dans un nouveau dossier, garder les sources et leurs ROI dans Downloads, utiliser la racine du projet avec les dépendances vision/vidéo et les poids vérifiés. Les essais de variantes ont été effectués en conteneur CPU isolé sur les PNG et JSON de la comparaison.

Le test Playwright optionnel `tests/e2e/diagnostics.spec.ts` attend `PARKVISION_PARKING1_DIR` pointant vers le répertoire contenant le MP4 et son fichier ROI et une instance locale avec API vision activée.

## Validation de cette livraison

- `ruff check` et `ruff format --check` réussis sur 153 fichiers pour le formatage. `python -m pytest -q` a validé 168 tests en 45,23 s, avec un avertissement de dépréciation Starlette/httpx.
- Depuis `apps/web`, succès de `npm run lint`, `npm run typecheck`, `npm run check:api` et `npm run check:benchmark`. L'empreinte du benchmark est inchangée. Node signale une réinterprétation du module de vérification en ES module.
- `npm test` a validé 109 tests dans 13 fichiers en 25,16 s. `npm run test:e2e -- --workers=1` sur Chrome avec les données locales a validé 18 tests en 3,4 min lors de la dernière suite complète. Les premiers essais ont révélé des courses entre le chargement et le dépôt sur le champ caché, puis lors du redimensionnement des graphiques. La recette finale passe par le sélecteur visible et vérifie la largeur après réorganisation.
- `docker compose config -q`, construction successive de l'API vision, de l'initialisation et du web avec build Next.js de production. Initialisation terminée avec le code 0, API et web sains avant et après les tests. Seuls les conteneurs temporaires du projet de recette pvdebug ont été arrêtés.
- Contrôle des paires JSON/CSV téléchargées dans Chrome. Image PUCPR, 72 boîtes et 9 occupations brutes et finales sur 100. Vidéo PKLot à la frame 1, 82 boîtes, 11 occupations brutes et 9 finales sur 100. Vidéo parking1 à la frame 180, 58 boîtes, 9 occupations brutes et 0 finale sur 11. Identifiants de véhicules et états par ROI identiques entre formats.

## Fichiers concernés par le diagnostic

- Calcul et collecte dans `src/parkvision/evaluation/geometry.py`, `src/parkvision/inference/image_analysis.py` et `src/parkvision/inference/video_analysis.py`.
- Sous `apps/api/parkvision_api`, schémas dans `schemas/image_analysis.py`, conservation et lecture dans `services/video_analysis.py`, route dans `routers/video_analysis.py`. Contrat et types régénérés dans `docs/openapi-v1.json` et `apps/web/src/generated/openapi.ts`.
- Sous `apps/web/src`, relais `app/api/parkvision/[[...path]]/route.ts`, client `lib/api/client.ts`, composants `features/image-analysis/results.tsx` et `features/video-analysis/report.tsx`, panneau partagé `features/diagnostics/{detection-debug.tsx,model.ts,debug.css}`.
- Tests Python dans `tests/unit/test_image_analysis.py` et `tests/integration/test_video_analysis.py`. Sous `apps/web/tests`, tests `unit/detection-debug.test.tsx`, `integration/video-analysis.test.ts` et `e2e/{diagnostics,image-analysis,video-analysis}.spec.ts`.
- Documentation dans `README.md` et le présent rapport. Les données locales et les scripts d'essai ne sont pas intégrés à l'application.
