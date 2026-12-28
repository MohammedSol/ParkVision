# Sprint 6 — Benchmark final PKLot et sélection

**Décision validée** · YOLOv8s est le modèle principal retenu. Le bilan scientifique est finalisé. Les réserves de recette figurent en fin de rapport. La Phase 9 reste en attente.

## Ce que change le choix

Sur le test, YOLOv8s gagne 1,83 point de Macro-F1 et 1,36 point d’Accuracy sur ResNet18. Sa latence moyenne est 2,13 fois plus faible. Il classe seulement 26 places libres comme occupées, contre 7 201 pour ResNet18. Faster R-CNN arrive dernier sur ces trois critères de sélection.

Le coût métier est une fausse disponibilité. YOLOv8s manque 11 240 des 66 469 occupations réelles, soit **16,91 %** (FN / (VP + FN)). Parmi ses 55 185 annonces de place libre, 20,37 % sont erronées. ResNet18 offre le meilleur rappel (91,63 % contre 83,09 %), manque 5 677 occupations de moins et obtient la meilleure AUC. Son taux de faux négatifs est de 8,37 %. Si la priorité devient d’éviter les fausses disponibilités, ce compromis devra être réexaminé sur de nouvelles données. La précision élevée de YOLO concerne les annonces d’occupation.

## Couverture et provenance

[Sources des jeux et poids](../datasets.md) · PKLot (UFPR), JPEG complets et polygones XML avec attribut occupied 0 ou 1. Le préparateur ignore les places sans étiquette valide. Le manifeste local `data/processed/pklot-frames.jsonl` regroupe par date toutes caméras confondues (graine 42, proportions visées 70/15/15). Les effectifs réels dépendent des groupes.

| Partition | Dates | Images | Places | Occupées | Libres |
|---|---:|---:|---:|---:|---:|
| Train, hors évaluation | 72 | 8 465 | 470 138 | — | — |
| Validation | 8 | 1 339 | 105 506 | 39 813 | 65 693 |
| Test | 17 | 2 338 | 110 440 | 66 469 | 43 971 |

Aucune date partagée. PUCPR, UFPR04 et UFPR05 comptent respectivement 923, 279 et 137 images en validation, puis 538, 1 273 et 527 en test. Les caméras restent communes et les images proches peuvent être corrélées. La part occupée passe de 37,74 % à 60,19 %. Ces résultats agrégés par place ne garantissent ni généralisation à une caméra inédite ni performance temporelle sur flux réel.

**Audit hors ligne** · Pour chaque modèle, 100 % des images et places sur chaque partition, soit 647 838 scores contrôlés. Vérification des six JSONL full, suffixe -v2 pour les détecteurs, sans suffixe pour ResNet18. Contrôle des identifiants image et ROI, doublons, étiquettes, métadonnées, scores finis dans [0,1], latences positives et concordance exacte avec les deux assemblages benchmark-{validation,test}-v2.json. Toutes les métriques recalculées concordent avec les deux rapports model-benchmark de `experiments/`. Contrôle de cohérence interne, sans inspection des pixels ni nouvelle inférence.

## Calibration et modèles

Le [pilote](sprint-06-pilot.md) de 30 images de validation a guidé le choix des profils. L’audit retrouve en mémoire les optimums de Macro-F1 sur validation complète, départagés par Accuracy puis seuil décroissant. Égalité exacte avec `experiments/pklot-macro-thresholds.json`, les deux dictionnaires de métadonnées et chaque seuil de résultat. Aucune optimisation sur test. L’égalité numérique ne prouve pas la chronologie des exécutions.

| Modèle | Score par place | Seuil validation = test |
|---|---|---:|
| YOLOv8s COCO | Maximum IoU boîte/polygone | 0.3028182733514817 |
| Faster R-CNN ResNet50 FPN COCO, Torchvision DEFAULT | Maximum de la fraction de ROI couverte × confiance, détection dès 0,10 | 2.7761454544789826e-06 |
| ResNet18 | Probabilité OCCUPIED sur rectangle englobant borné à l’image | 0.9977358351712422 |

Le seuil très faible de Faster R-CNN rend le classement sensible aux faibles recouvrements. Le projet prévoit ImageNet puis adaptation sur les crops CNRPark+EXT. Le checkpoint `models/resnet18-occupancy.ckpt` (epoch 1, FREE/OCCUPIED selon le rapport initial) ne certifie pas le corpus utilisé. Aucun entraînement sur PKLot n’est établi. La présence d’une partition train ne démontre pas son utilisation. Aucune adaptation supplémentaire dans ce bilan.

Mask R-CNN COCO est exclu du classement pour coût CPU excessif, avec 38 890,37 ms/image au pilote selon le bilan initial. Aucun résultat complet comparable ne lui est attribué.

## Comparatif

Scores en %, classe positive OCCUPIED. F1+ et F1− désignent occupée et libre. Macro-F1 est leur moyenne. BA est la moyenne des rappels des deux classes. Aucun UNKNOWN (0 %) dans les six résultats. Les scores géométriques ne sont pas des probabilités calibrées.

| Partition | Modèle | Macro-F1 | Accuracy | Précision | Rappel | FNR | F1+ | F1− | BA | ROC-AUC |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| validation | YOLOv8s | 91.612 | 92.465 | 99.710 | 80.265 | 19.735 | 88.937 | 94.287 | 90.062 | 91.080 |
| validation | ResNet18 | 92.454 | 92.945 | 91.748 | 89.340 | 10.660 | 90.528 | 94.380 | 92.235 | 97.446 |
| validation | Faster R-CNN | 76.672 | 79.288 | 79.579 | 60.686 | 39.314 | 68.860 | 84.484 | 75.624 | 77.787 |
| test | YOLOv8s | 89.691 | 89.799 | 99.953 | 83.090 | 16.910 | 90.745 | 88.638 | 91.515 | 91.523 |
| test | ResNet18 | 87.863 | 88.443 | 89.427 | 91.631 | 8.369 | 90.515 | 85.210 | 87.627 | 95.380 |
| test | Faster R-CNN | 74.295 | 74.475 | 85.966 | 68.825 | 31.175 | 76.446 | 72.143 | 75.920 | 80.888 |

### Matrices de confusion

Lignes réelles et colonnes prédites dans l’ordre FREE, OCCUPIED. Chaque ligne du tableau donne la matrice [[VN, FP], [FN, VP]]. L’échelle de couleur est propre à chaque matrice.

| Partition | Modèle | VN | FP | FN | VP | Total |
|---|---|---:|---:|---:|---:|---:|
| validation | YOLOv8s | 65600 | 93 | 7857 | 31956 | 105506 |
| validation | ResNet18 | 62494 | 3199 | 4244 | 35569 | 105506 |
| validation | Faster R-CNN | 59493 | 6200 | 15652 | 24161 | 105506 |
| test | YOLOv8s | 43945 | 26 | 11240 | 55229 | 110440 |
| test | ResNet18 | 36770 | 7201 | 5563 | 60906 | 110440 |
| test | Faster R-CNN | 36503 | 7468 | 20722 | 45747 | 110440 |

![Six matrices de confusion](sprint-06/confusion.png)

### Coût CPU

Chaque image compte une fois. Le générateur prévoit trois images de chauffe par lancement. La lecture JPEG est exclue. Le temps inclut détection et scores ou découpe et classification de toutes les places. Les FPS sont dérivés de la moyenne. Mémoire maximale inconnue pour les six mesures (null). Le matériel précis et la charge ne sont pas consignés. Ces coûts ne mesurent pas la chaîne applicative complète.

| Partition | Modèle | Moyenne ms | p50 ms | p95 ms | FPS |
|---|---|---:|---:|---:|---:|
| validation | YOLOv8s | 567.095 | 555.902 | 715.990 | 1.763 |
| validation | ResNet18 | 4848.124 | 4992.443 | 8333.559 | 0.206 |
| validation | Faster R-CNN | 3724.384 | 3661.750 | 4336.774 | 0.269 |
| test | YOLOv8s | 831.165 | 766.424 | 1526.410 | 1.203 |
| test | ResNet18 | 1773.842 | 1168.084 | 3833.901 | 0.564 |
| test | Faster R-CNN | 3160.560 | 3043.274 | 3715.053 | 0.316 |

![Qualité et latence comparées](sprint-06/comparison.png)

### Test moins validation

| Modèle | Macro-F1 (points) | Accuracy (points) | Rappel (points) | Moyenne (ms) |
|---|---:|---:|---:|---:|
| YOLOv8s | -1.92 | -2.67 | +2.82 | +264.07 |
| ResNet18 | -4.59 | -4.50 | +2.29 | -3074.28 |
| Faster R-CNN | -2.38 | -4.81 | +8.14 | -563.82 |

ResNet18 domine en validation sur Macro-F1 et Accuracy. Les trois rappels progressent en test, mais les trois Macro-F1 baissent. Le F1 libre de ResNet18 chute de 94,38 % à 85,21 %. Les variations de latence, notamment pour la classification par place, doivent se lire avec la densité moyenne de 78,8 puis 47,2 places/image. Le p95 YOLO dépasse 1,5 seconde en test. Aucune garantie de temps réel.

## Contrat Phase 9

[Configuration versionnée](../../configs/models.yaml) · Résoudre selected_model dans candidates, puis appliquer pipeline. Sources vérifiées dans scripts/generate_benchmark_predictions.py, evaluation/pklot.py, models/detectors.py, common/detections.py et evaluation/geometry.py sous src/parkvision pour les modules.

1. Charger `yolov8s.pt` COCO sur CPU. SHA-256 local `1f47a78bf100391c2a140b7ac73a1caae18c32779be7d310658112f7ac9aa78a`. Les JSONL attestent le nom, sans empreinte historique.
2. Fournir l’image entière OpenCV BGR uint8 à la résolution du manifeste. Ultralytics effectue le letterbox rectangulaire avec conservation du ratio et padding au pas réseau, imgsz 1280, conversion RGB BCHW float32 et division par 255. Une image par appel. Ne pas effectuer une seconde normalisation.
3. Confiance minimale 0,05. NMS par classe avec IoU 0,5 et maximum 1 000 détections selon les défauts locaux de predict (Ultralytics 8.4.228). Ces valeurs et le prétraitement sont déduits du code installé, sans trace de version dans les prédictions. Après NMS, conserver bicycle 1, car 2, motorcycle 3, bus 5, truck 7.
4. Dans les coordonnées originales, calculer pour chaque polygone le maximum des aires intersection / union avec les boîtes xyxy, sans pondération par confiance. Sans intersection, score zéro. Décider OCCUPIED si score ≥ 0.3028182733514817, FREE sinon. Ce seuil diffère de l’IoU NMS. Aucun lissage temporel évalué.

## Reproduction et recette

Depuis la racine, avec environnement projet, PyYAML, Matplotlib et fichiers locaux, exécuter `python scripts/audit_sprint06.py`. Le script écrit uniquement les deux figures et [benchmark.json](sprint-06/benchmark.json) sous docs. Pour le Sprint 8, lire splits.validation ou splits.test, puis results par candidate. Les ratios sont entre 0 et 1, les temps en ms/image et les compteurs entiers. Afficher « non mesurée » pour null. Les fichiers sources locaux ignorés par Git sont nécessaires à un nouvel audit.

| Critère initial | Constat |
|---|---|
| Sprint 5 et manifeste commun | Tests d’occupation réussis, manifeste et isolation par date contrôlés. Validation administrative antérieure non attestée ici. |
| Quatre pipelines et miniature | Trois complets, quatrième limité au pilote CPU. Tests sur fixtures et audit des trois candidats. Dérogation requise. |
| Critères, seuils et verrouillage | Seuils conformes. Arbitrage qualité/latence approuvé après comparaison des trois sur test. Aucun poids de décision préenregistré démontré. Le test a participé au choix et ne constitue plus une confirmation indépendante du gagnant. Une nouvelle confirmation nécessiterait des données inédites. |
| Un seul défaut et avant/après | YOLOv8s seul configuré. Avant/après adaptation sans objet. |
| Chronométrage et mémoire cible | FPS et latences disponibles. Mémoire et identité du matériel cible non établies. Réserve à accepter ou mesure ultérieure à autoriser. |
| Tests et qualité | 36 tests ciblés puis 131 tests au total réussis avec répertoire temporaire local. Ruff check global réussi. Ruff format signale trois fichiers préexistants hors modifications (demo_occupancy.py, prepare_pklot_manifest.py, occupancy/engine.py). |
| Passage de relais | Rapport, figures, contrat et export prêts. Aucun changement applicatif. Tag sprint-06-ok non créé. |

**Clôture formelle en attente d’acceptation des réserves.** La validation de YOLOv8s est acquise. Toute intégration en Phase 9 nécessite une autorisation explicite distincte.
