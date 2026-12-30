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

## Cible après intégration du modèle réel (en attente)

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
    UI[Next.js] -->|HTTP| API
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

Le Sprint 7 fournit des contrats HTTP de lecture et des JPEG synthétiques ou annotés sur vidéo. Voir le [passage au Sprint 8](sprint-08-contracts.md).

## Backend et fournisseurs

```mermaid
flowchart LR
    Client[Swagger ou client HTTP] -->|GET| Routes[Routeurs FastAPI v1]
    Routes --> Services[Services et schémas Pydantic]
    Services --> Lectures[ParkingRepository par requête]
    Lectures --> DB[(SQLite WAL)]
    Worker[Worker autonome] --> Mock[MockProvider]
    Mock --> Snapshot[OccupancySnapshot]
    Worker --> YOLO[YOLOv8s CPU et confirmation temporelle]
    YOLO --> Snapshot
    Snapshot --> Ecriture[ParkingRepository du worker]
    Ecriture --> DB
    Worker -->|heartbeat| DB
    Ecriture -->|id après commit| Image[Rendu Pillow ou OpenCV]
    Image -->|remplacement atomique| JPEG[Dernier JPEG par caméra]
    Routes -->|lecture et contrôle| JPEG
```

Le point d’entrée HTTP est `parkvision_api.main:create_app`. Le lifespan crée un moteur pour le processus et le libère à la fermeture. `dependencies.py` fournit une session par requête. Les routeurs délèguent les lectures à `services` et traduisent les erreurs via `handlers.py`. La couche métier légère de `parkvision.contracts` calcule les compteurs sur des états immuables. Le serveur ne lance ni le worker ni une inférence. Les lectures publiques sont décrites dans [API](api.md). L’API ne fournit aucune route de modification.

`parkvision.inference.worker` s’exécute séparément avec son propre moteur SQLite. Il relit la caméra et les ROI actives, demande un snapshot à `PredictionProvider`, puis valide et enregistre les observations et les agrégats dans une transaction. Le [schéma](storage.md) décrit les contraintes et la reprise. Les [statistiques](analytics.md) sont calculées en UTC. Le code du moteur de vision des sprints précédents reste indépendant de cette démonstration.

### Supervision

- Une instance par caméra. Le processus publie STARTING puis RUNNING. Le mock passe ONLINE à la première observation. Sur indisponibilité de la source, RECONNECTING signale une reprise en cours. Aucune capture FREE de substitution. Le dernier résultat sauvegardé garde sa date.
- Délais par défaut en secondes : capture 5, heartbeat 2, reprise 2, trois nouvelles tentatives après l’échec initial. La planification utilise une horloge monotone et des attentes interruptibles. Le temps de traitement s’ajoute à l’intervalle. Le heartbeat partage la boucle de capture. Un appel bloqué peut le retarder.
- Le worker conserve la capture en attente pendant les reprises d’écriture. Sur épuisement des tentatives ou erreur fatale, il tente de publier ERROR et OFFLINE. Ctrl+C ou caméra désactivée conduit à STOPPED et OFFLINE au prochain contrôle. En cas de perte de SQLite, ce dernier état peut ne pas être écrit.
- Une ligne de supervision par caméra, mise à jour séparément des snapshots. Un processus tué brutalement peut laisser RUNNING et ONLINE en base. Ne pas en déduire une activité sans vérifier le heartbeat.
- `heartbeat_stale` vaut true si l’âge du heartbeat atteint le seuil, ou si la date est future. Sans heartbeat, la valeur est null. Le seuil `PARKVISION_WORKER_STALE_AFTER_SECONDS` est de 30 secondes par défaut.
- Sans capture, `is_stale` vaut null. Une capture de caméra désactivée est immédiatement obsolète. Pour une caméra activée sans supervision la fraîcheur est inconnue. Sinon, false exige RUNNING, ONLINE, absence d’erreur, dates du heartbeat et de la capture dans la fenêtre autorisée et égalité entre `last_frame_at` et le timestamp du snapshot. Dans les autres cas, true. Une observation récente reste une donnée enregistrée.

### Transport des images

Après commit, le worker YOLO annote la capture avec OpenCV et joint un bandeau de provenance. Le worker mock rend le plan des ROI en 960 × 540 avec Pillow, les trois états et la mention SYNTHETIC / MOCK. Le module `frame_store.py` valide le JPEG. Un commentaire JPEG embarque caméra, id, instant UTC, pipeline, indicateur synthétique et empreinte des états. Une somme SHA-256 couvre les métadonnées et le contenu. Ce contrôle détecte les altérations accidentelles et ne constitue pas une signature d’origine.

Le nom de fichier est dérivé de la caméra par SHA-256. Le worker ferme le fichier temporaire dans le répertoire cible puis appelle `os.replace`, avec jusqu’à quatre essais sur refus d’accès. Une image par caméra, aucun archivage JPEG. Les fichiers temporaires sont nettoyés en fin d’opération sauf interruption brutale. L’API refuse les fichiers non ordinaires, les liens multiples et les contenus dépassant 4 Mio. Elle contrôle l’identité du fichier ouvert, l’intégrité, le dernier snapshot et la fraîcheur.

SQLite et les fichiers ne partagent pas de transaction. Entre commit et publication, une incohérence peut produire 409. Un échec de rendu journalisé laisse l’historique intact. Un heartbeat récent n’atteste donc pas la disponibilité du JPEG. Utiliser les [en-têtes de corrélation](api.md), sans cache. Restreindre les droits du dossier partagé aux services concernés.

### Exploitation

Le [guide local et Docker](backend.md) décrit les chemins, volumes et commandes. Les deux processus doivent voir le même fichier SQLite, les fichiers WAL et SHM et le même répertoire d’images. Seul le worker publie les images. Voir le [rapport de validation](sprint-reports/sprint-07.md) pour distinguer les contrôles locaux des essais encore attendus.

## Variante vision avec supervision locale

Dans cette variante, le serveur Next.js relaie les commandes locales à FastAPI. Le superviseur SourceManager vit dans le processus API vision unique. Il réserve le verrou de calcul partagé avec les analyses image et vidéo avant de créer un thread Worker. Le détecteur est chargé à la demande et conservé entre deux tâches. ManagedProvider utilise un moteur temporel indépendant par session et réutilise le calcul des scores IoU et le rendu existants.

La commande HTTP est asynchrone. La phase du superviseur décrit le thread. Le heartbeat SQLite et la dernière observation décrivent le résultat opérationnel. Stop demande l’arrêt coopératif, attend la fin du traitement courant, ferme le lecteur et libère le verrou. Restart recrée le fournisseur après arrêt. Le cycle de vie FastAPI rejoint le thread à la fermeture. Un arrêt forcé peut laisser un état périmé. Contrôler la fraîcheur avant de conclure que la caméra est connectée.

Le verrou est local au processus. Ne pas répliquer cette API ni démarrer le worker CLI en parallèle. Seul le mode vision écrit dans le volume frames depuis l’API. Les profils séparés restent disponibles pour les autres déploiements. Voir le [guide opérateur](camera-sources.md).
