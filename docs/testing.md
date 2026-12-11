# Stratégie de test

Les tests unitaires vérifient la configuration. Les tests d’intégration exécutent le cycle de vie FastAPI et envoient des requêtes via le transport ASGI de HTTPX pour vérifier le contrat JSON et CORS. Une vérification d’import couvre les paquets installés. Aucun matériel ou média externe n’est requis pour ces tests.

```powershell
uv sync --locked --extra vision
uv run --locked --extra vision ruff check .
uv run --locked --extra vision ruff format --check .
uv run --locked --extra vision pytest -q
npm.cmd --prefix apps/web ci
npm.cmd --prefix apps/web run lint
npm.cmd --prefix apps/web run typecheck
npm.cmd --prefix apps/web run build
```

Sur Linux, utiliser `npm` ou `make check`. Vérifier l’accueil avec les deux services actifs via `uv run --locked python scripts/smoke_test.py`. Arrêter uniquement l’API, actualiser le web et vérifier le message « Backend indisponible ». Relancer l’API et confirmer le retour au statut connecté. Vérifier Swagger sur `http://127.0.0.1:8000/docs`.

## Acquisition Sprint 1

Les tests automatisés créent une image et un MP4 temporaires, puis simulent les captures IP Webcam. Ils couvrent image valide/inexistante, ordre et fin de MP4, interruption, reconnexion bornée et libération des ressources.

```powershell
uv run --locked --extra vision pytest tests/unit/test_acquisition.py -q
uv run --locked --extra vision python scripts/demo_acquisition.py data/samples/reference.png --kind image
uv run --locked --extra vision python scripts/demo_acquisition.py path/to/video.mp4 --kind video
```

Pour le test manuel IP Webcam :

1. Installer une application IP Webcam sur le smartphone, démarrer le serveur et laisser le téléphone et le PC sur le même réseau Wi-Fi.
2. Relever l’URL vidéo affichée par l’application, généralement `http://<phone-ip>:<port>/video`, sans l’ajouter à Git.
3. Dans PowerShell, définir `$env:PARKVISION_CAMERA_URL` avec cette URL, puis lancer `uv run --locked --extra vision python scripts/demo_acquisition.py $env:PARKVISION_CAMERA_URL --kind ip`.
4. Vérifier que les indices et horodatages avancent. Couper le Wi-Fi du téléphone ou arrêter le serveur, puis vérifier les tentatives de reconnexion bornées. Rétablir le flux et vérifier la reprise ; arrêter avec `q`.

Ce test IP Webcam est manuel et n’est pas déclaré réussi dans le rapport tant qu’il n’a pas été exécuté sur le téléphone.

## ROI Manager Sprint 2

Les tests ROI utilisent des polygones et des frames synthétiques. Ils couvrent la persistance JSON, les identifiants, la résolution, les bornes, les doublons, la colinéarité, l’auto-intersection et le rendu sans mutation de la frame originale.

```powershell
uv run --locked --extra vision pytest tests/unit/test_roi.py -q
uv run --locked --extra vision pytest -q
```

Pour la validation manuelle, charger [parking_spaces.example.json](../configs/parking_spaces.example.json), comparer la résolution à une frame acquise, puis vérifier visuellement que chaque contour recouvre la place correspondante. Toute résolution différente doit être corrigée avant de transmettre le fichier au Sprint 3.

## Détecteurs Sprint 3

Les tests de détection utilisent des sorties simulées et vérifient le contrat commun, le seuil de confiance, le filtrage des classes véhicule, le clipping aux dimensions de l’image, la conversion des masques et la libération successive des trois adaptateurs.

```powershell
uv sync --locked --extra vision --extra cpu
uv run --locked --extra vision --extra cpu ruff check .
uv run --locked --extra vision --extra cpu ruff format --check .
uv run --locked --extra vision --extra cpu pytest -q
```

Aucun poids n’est téléchargé par les tests. Pour un test manuel avec un poids local :

```powershell
uv run --locked --extra vision --extra cpu python scripts/detect_video.py `
  data/raw/parking_test.mp4 --model yolo --weights path/to/yolo.pt --max-frames 100
```

Remplacer `yolo` par `faster-rcnn` ou `mask-rcnn` selon l’adaptateur et fournir un poids COCO compatible. Tester CPU puis CUDA séparément uniquement avec un environnement correspondant (`--extra cuda`). Ne pas versionner les poids.

## Datasets et ResNet18 Sprint 4

Les manifestes JSON utilisent les champs `path`, `camera_id`, `session_id`, `roi_id`, `label`, `timestamp` et éventuellement `group` et `split`. Les labels acceptés sont `FREE` et `OCCUPIED`. Les partitions sont faites au niveau du groupe, jamais au niveau d’une image isolée.

```powershell
uv run --locked --extra vision python scripts/prepare_cnrpark_manifest.py `
  C:\Users\HP\Downloads\CNRPark+EXT.csv `
  C:\Users\HP\Desktop\ParkVision\.local\datasets\cnrpark-patches `
  data/processed/cnrpark-ext-split.json `
  --cnr-ext-root C:\Users\HP\Desktop\ParkVision\.local\datasets\cnr-ext-patches

uv run --locked --extra vision --extra cpu --extra training pytest -q
uv run --locked --extra vision --extra cpu --extra training python scripts/train_resnet18.py `
  data/processed/cnrpark-ext-split.json `
  --output models/resnet18-occupancy.ckpt
```

Avant un entraînement réel, vérifier la source officielle, les conditions d’utilisation, la qualité des labels, les doublons et l’absence de groupes communs entre partitions. Le run d’entraînement réel et MLflow nécessitent les datasets ; les tests automatisés utilisent uniquement des contrats et modèles synthétiques.

Sur Docker, vérifier `docker compose config --quiet`, puis `docker compose up --build --wait`, `docker compose ps` et le même test HTTP. Les vérifications avec caméra, flux IP Webcam, modèles et GPU relèvent des sprints concernés.
