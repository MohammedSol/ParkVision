# Architecture

**ParkVision — Real-Time Parking Occupancy Detection & Analytics** utilise `parkvision-api` comme identifiant HTTP du service.

## Sprint 0

Le paquet Python installe `parkvision` et `parkvision_api` via Hatch. Le backend charge sa configuration depuis l’environnement, démarre via le lifespan FastAPI et expose `/` et `/health` ainsi que Swagger et OpenAPI. Next.js interroge `/health` à chaque rendu serveur avec un délai maximal de 2,5 s. Le navigateur reçoit le résultat dans la page.

```mermaid
flowchart LR
    B[Navigateur] --> N[Next.js App Router]
    N -->|GET /health| A[FastAPI]
    A --> P[Pydantic Settings]
```

## Architecture cible

```mermaid
flowchart LR
    S[Image, fichier ou flux] --> A[Acquisition OpenCV]
    A --> P[Prétraitement]
    P --> R[ROI Manager]
    R --> M[AI Engine]
    M --> O[Occupancy Engine]
    O --> W[Worker indépendant]
    W --> D[(SQLite)]
    D --> API[FastAPI]
    API --> UI[Next.js]
    E[Benchmark hors ligne] -->|Choix documenté| M
```

| Module Python prévu | Responsabilité |
| --- | --- |
| acquisition, preprocessing | Sources et frames normalisées |
| roi, common | Géométrie, identifiants et contrats communs |
| models/yolo, models/faster_rcnn, models/mask_rcnn, models/resnet18 | Adaptation des sorties des modèles |
| occupancy, inference | Association, temporalité et orchestration par le worker |
| evaluation, analytics | Benchmark hors ligne et agrégats |
| storage | Persistance SQLite, transactions, SQLAlchemy et migrations |

### Acquisition Sprint 1

`parkvision.acquisition` fournit une interface `FrameSource` et trois implémentations OpenCV : `ImageSource`, `VideoFileSource` et `IpWebcamSource`. Les images locales produisent une seule frame, les fichiers vidéo s’arrêtent à la fin du fichier et les flux IP réouvrent la capture avec un nombre de tentatives configuré. Chaque capture est libérée dans un bloc `finally`.

Le contrat `Frame` contient une image NumPy `uint8` en BGR, une date UTC timezone-aware, un identifiant de source, un index démarrant à zéro et des métadonnées de type de source et de résolution. Cette convention est l’entrée attendue du Sprint 2. Les URLs de caméra sont injectées via configuration ou variable d’environnement ; aucune adresse personnelle n’est versionnée.

### ROI Manager Sprint 2

`parkvision.roi` valide des polygones nommés dans la résolution de la caméra. `RoiSet` rejette les identifiants vides ou dupliqués, les sommets répétés, les polygones colinéaires ou auto-intersectés et les sommets hors image. Le document JSON conserve `camera_id`, la résolution et chaque sommet dans son ordre d’origine. `draw_rois()` rend une copie BGR annotée et vérifie que la résolution de la frame correspond au contrat.

### Détecteurs Sprint 3

`parkvision.common.Detection` est le contrat commun des boxes `(x1, y1, x2, y2)`, classes COCO, scores et masques booléens optionnels. Les adaptateurs `YOLODetector`, `FasterRCNNDetector` et `MaskRCNNDetector` normalisent leurs sorties et filtrent les classes véhicule. Les poids et imports lourds restent paresseux ; chaque adaptateur expose `close()` et doit être libéré avant de charger le suivant.

### Datasets et ResNet18 Sprint 4

`parkvision.evaluation` définit `DatasetRecord` et un manifeste JSON versionné. Chaque entrée relie un crop à une caméra, une session, une ROI, une classe `FREE` ou `OCCUPIED` et un groupe de partition. `split_records()` mélange les groupes de façon déterministe et affecte chaque groupe à une seule partition train/validation/test afin d’éviter les fuites entre séquences.

`parkvision.models.ResNet18Classifier` expose les probabilités dans l’ordre stable `FREE`, `OCCUPIED`. `build_resnet18_for_training()` initialise ResNet18 avec les poids ImageNet, gèle le backbone, conserve les statistiques BatchNorm en mode évaluation et remplace la tête par une sortie binaire. `train_resnet18()` sauvegarde un checkpoint re-chargeable et peut journaliser les paramètres, métriques et artefacts avec MLflow. Les datasets et checkpoints restent hors Git.

Les contrats seront introduits aux sprints concernés. Les fichiers `configs/` documentent les contrats prévisionnels. Le frontend utilisera exclusivement HTTP. Le choix de transmission des images annotées relève du Sprint 7. Les écrans du Sprint 8 seront Overview, Live Monitoring, Analytics, Model Benchmark et Parking Settings.
