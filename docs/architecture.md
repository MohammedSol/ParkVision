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

Les contrats seront introduits aux sprints concernés. Les fichiers `configs/` documentent les contrats prévisionnels. Le frontend utilisera exclusivement HTTP. Le choix de transmission des images annotées relève du Sprint 7. Les écrans du Sprint 8 seront Overview, Live Monitoring, Analytics, Model Benchmark et Parking Settings.
