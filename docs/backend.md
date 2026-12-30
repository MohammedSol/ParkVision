# Exploiter le backend ParkVision

[Architecture](architecture.md) · [API](api.md) · [SQLite](storage.md) · [Analytics](analytics.md) · [Contrats Next.js](sprint-08-contracts.md)

Le parcours local ci-dessous utilise des données synthétiques sans caméra ni GPU. Pour la démonstration avec YOLOv8s, consulter la [procédure Docker](#soutenance-du-backend).

## Windows PowerShell · deux terminaux

Depuis la racine du dépôt dans les deux terminaux, utiliser Python 3.11. Les commandes ci-dessous supposent le virtualenv `.venv` déjà installé. Sur une nouvelle copie dédiée et seulement pour préparer un environnement vide, `uv sync --locked` installe les dépendances. Ne pas synchroniser le virtualenv d’un benchmark actif. Les commandes de démonstration utilisent directement l’interpréteur pour éviter toute synchronisation.

### Terminal A · créer la base puis lancer FastAPI

```powershell
$root = Join-Path $PWD (".local\demo-s7-" + [guid]::NewGuid())
$db = Join-Path $root "parkvision.sqlite3"
$frames = Join-Path $root "frames"
.\.venv\Scripts\python.exe scripts/demo_api.py "$db"
if ($LASTEXITCODE -ne 0) { throw "Initialisation impossible" }

$env:PARKVISION_DATABASE_PATH = $db
$env:PARKVISION_FRAMES_DIR = $frames
$env:PARKVISION_WORKER_STALE_AFTER_SECONDS = "15"
$ports = [System.Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners().Port
$port = 8020..8030 | Where-Object { $_ -notin $ports } | Select-Object -First 1
if (-not $port) { throw "Aucun port disponible de 8020 a 8030" }

Write-Output "Repertoire a copier dans B"
Write-Output $root
Write-Output "http://127.0.0.1:$port/docs"
Write-Output "http://127.0.0.1:$port/api/v1/cameras/CAM-01/frame"
.\.venv\Scripts\python.exe -m uvicorn parkvision_api.main:app --host 127.0.0.1 --port $port --workers 1
```

`scripts/demo_api.py` refuse un fichier existant. Il applique Alembic puis crée deux caméras. CAM-01 possède trois ROI et trois snapshots du 1er janvier 2026. CAM-02 ne possède aucune capture. Pour reprendre une démo, réutiliser le chemin initial et sauter l’initialisation. Les variables sont locales au terminal. L’API lit également `.env` via Pydantic Settings. Le worker reçoit explicitement le même chemin de base et le même dossier d’images.

### Terminal B · démarrer le worker

```powershell
$root = Read-Host "Coller le repertoire affiche par A sans guillemets"
$db = Join-Path $root "parkvision.sqlite3"
$frames = Join-Path $root "frames"
if (-not (Test-Path -LiteralPath $db -PathType Leaf)) { throw "Base absente" }
.\.venv\Scripts\python.exe -m parkvision.inference.worker --database "$db" --camera CAM-01 --frames-dir "$frames" --interval 5 --heartbeat 2 --retry-delay 2 --retries 3
```

Une seule instance par caméra. Le worker ne possède pas de verrou d’exclusivité. Le seuil de fraîcheur de démonstration est de 15 s, contre 30 s par défaut. Prévoir une marge supérieure aux intervalles de capture et de heartbeat. La commande utilise uniquement MockProvider.

### Vérification depuis Swagger ou un troisième terminal

Dans `/docs`, choisir GET, puis **Try it out**, renseigner CAM-01 et utiliser **Execute**. Ouvrir l’URL JPEG de A dans le navigateur et actualiser après cinq secondes. Pour une vérification HTTP reproductible :

```powershell
$port = Read-Host "Port affiche par A"
$api = "http://127.0.0.1:$port/api/v1"
$cam = "$api/cameras/CAM-01"
Invoke-RestMethod "$api/health/ready"
Invoke-RestMethod "$cam/status"
Invoke-RestMethod "$cam/occupancy" | ConvertTo-Json -Depth 8
Invoke-RestMethod "$cam/history?limit=3" | ConvertTo-Json -Depth 8
Invoke-RestMethod "$cam/analytics?granularity=hour&start=2026-01-01T08:00:00Z&end=2026-01-01T11:00:00Z" | ConvertTo-Json -Depth 8
Invoke-RestMethod "$api/overview" | ConvertTo-Json -Depth 8
(Invoke-WebRequest -Uri "$cam/frame" -UseBasicParsing).Headers
```

| Moment | Vérification |
|---|---|
| Avant B | Ready 200, statut worker nul, JPEG 204, CAM-02 occupancy 204. |
| Pendant B | RUNNING, ONLINE, id croissant, JPEG 200, `mock-v1` et même id que l’occupation lors d’un cycle stable. |
| Dans la fenêtre historique ci-dessus | Moyenne de 5/12 et couverture de 2/3. Pour la reproduire indépendamment de l’horloge, lire avant B. |
| Après Ctrl+C dans B uniquement | STOPPED, OFFLINE, observation obsolète et JPEG 409. Le heartbeat expire ensuite. L’historique reste accessible. |
| Après relance de B sur la même base | Nouvelle capture, statut récent et conservation des anciennes données. |

Les en-têtes et les variantes d’erreur figurent dans le [contrat HTTP](api.md). Aucun rafraîchissement automatique dans Swagger.

## Docker Compose

### Contrôles hors exécution

```powershell
docker compose config --quiet
docker compose --profile mock config --quiet
docker compose --profile mock config --services
```

Ces commandes valident la configuration, sans construire ni lancer les services. Pour examiner les droits des volumes :

```powershell
$cfg = docker compose --profile mock config --format json | ConvertFrom-Json
$cfg.services.api.volumes | Format-Table source,target,read_only
$cfg.services.worker.volumes | Format-Table source,target,read_only
```

### Soutenance du backend

Utiliser Docker Desktop en mode Linux. Les commandes ci-dessous ciblent uniquement les services backend. Garder le projet et le port pour la session. Le nom doit être inédit pour une base vierge. Le port local est à adapter si occupé.

```powershell
Set-Location -LiteralPath 'C:\Users\hanti\ParkVision'
$project = 'pv-demo-' + [guid]::NewGuid().ToString('N').Substring(0,8)
$env:PARKVISION_API_PORT = '18947'
$env:PARKVISION_SEED_DEMO = '1'
$env:PARKVISION_MOCK_CAMERA = 'CAM-01'
$env:PARKVISION_MOCK_INTERVAL = '5'
$env:PARKVISION_WORKER_STALE_AFTER_SECONDS = '30'
$env:PARKVISION_YOLO_CAMERA = 'PUCPR'
$env:PARKVISION_YOLO_INTERVAL = '12'
$env:PARKVISION_REPLAY_DIR = './.local/phase92-final'
$env:COMPOSE_PARALLEL_LIMIT = '1'
Write-Output $project
docker compose -p $project --profile mock --profile yolo config --quiet
```

Le profil réel requiert les fichiers locaux yolov8s.pt, rois.json et pklot.avi. Pour créer une nouvelle relecture FFV1 sans inférence, exécuter `.\.venv\Scripts\python.exe -m scripts.prepare_yolo_replay .local/replay-soutenance` avec PKLot disponible puis définir `$env:PARKVISION_REPLAY_DIR = './.local/replay-soutenance'`. La base hôte produite par le préparateur n’est pas montée dans Docker. Seuls le fichier de ROI, la vidéo et les poids sont montés en lecture seule.

Construction préalable pour un nouveau projet, à anticiper avant la présentation. Le cache de couches peut être partagé entre projets. Les tags des images dépendent du nom du projet.

```powershell
docker compose -p $project --profile mock build init api worker
docker compose -p $project --profile yolo build yolo
```

Démarrer la simulation et consulter Swagger. Le mode mock est continu. L’API ne charge aucun moteur IA. Le service init utilise Alembic et, si PARKVISION_SEED_DEMO vaut 1, crée CAM-01 et CAM-02 seulement lorsque le fichier SQLite est absent. Un fichier existant reçoit uniquement la migration. Le conteneur init doit terminer avec le code zéro.

```powershell
docker compose -p $project --profile mock up --no-build -d api worker
docker compose -p $project --profile mock ps -a
.\.venv\Scripts\python.exe -m scripts.check_compose_api $env:PARKVISION_API_PORT CAM-01
Write-Output "http://127.0.0.1:$env:PARKVISION_API_PORT/docs"
```

Passer à la relecture contrôlée de trois images PUCPR. Laisser le navigateur prêt sur /api/v1/cameras/PUCPR/frame. Chaque démarrage de yolo relit la vidéo et crée de nouvelles observations. Ne pas relancer pour consulter l’historique.

```powershell
docker compose -p $project --profile mock stop worker
docker compose -p $project --profile yolo up --no-build -d yolo
.\.venv\Scripts\python.exe -m scripts.check_compose_api $env:PARKVISION_API_PORT PUCPR --captures 3
docker compose -p $project --profile yolo logs --tail 20 yolo
```

Les deux workers ont une sonde basée sur le heartbeat et la dernière capture. L’API teste la disponibilité du schéma via /api/v1/health/ready. Le worker yolo n’a aucun réseau. Il enregistre une caméra absente dans une transaction à partir des polygones validés. Une caméra existante conserve sa géométrie et doit correspondre aux ROI actives. Réserver un seul worker par caméra. Une fin de vidéo produit STOPPED/OFFLINE et HTTP 409 sur frame. Les réponses history et analytics restent accessibles.

Arrêter uniquement les services de cette démonstration. Le réseau et les volumes sont conservés.

```powershell
docker compose -p $project --profile mock --profile yolo stop yolo worker api
```

Réutiliser le même nom de projet et les mêmes variables pour une reprise. Les données SQLite, WAL et SHM partagent le volume database, accessible en écriture pour les processus SQLite. Le volume frames est en lecture seule pour api et en écriture pour les workers. Ne pas supprimer ces volumes. Pour reprendre sans nouvelle inférence, démarrer api seul ou api et worker mock.

## Docker vision et supervision depuis Parking Settings

Suivre le [guide de démarrage local et Docker](camera-sources.md). Avec docker-compose.vision.yml, init applique les migrations dont camera_sources, api monte frames en écriture et web relaie les commandes. Définir la même PARKVISION_MANAGEMENT_KEY privée côté serveurs, au moins 32 caractères. Une clé absente désactive l’accès à la gestion. Le délai de grâce Compose est de 60 secondes. Privilégier Stop Monitoring avant tout arrêt du service.

Le réseau du worker CLI reste inchangé. L’API vision utilise son réseau Compose et vérifie les URL à chaque capture. Limiter également la sortie réseau au niveau hôte si nécessaire. Ne pas publier les ports au-delà du loopback, exposer le socket Docker ou ouvrir cette interface à des utilisateurs non fiables.
