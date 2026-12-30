# Pilotage local des sources et guide de soutenance

## Préparer la démonstration hors ligne

Sur le poste de soutenance, préparer avant la coupure Internet le projet installé avec les extras vision, cpu et video, Node 24, les dépendances web, le checkpoint local `yolov8s.pt`, le fichier `configs/models.yaml`, la vidéo et les ROI. Exécuter les blocs depuis la racine dans deux terminaux PowerShell. Utiliser un poste de confiance, les ports libres indiqués et un répertoire privé. La clé aléatoire reste côté serveurs dans un fichier ignoré par Git. Ne jamais la publier ni la préfixer par NEXT_PUBLIC.

### Terminal 1 — API et superviseur

```powershell
Set-Location C:\Users\hanti\ParkVision
New-Item -ItemType Directory -Force .local\defense | Out-Null
if (!(Test-Path .local\defense\manager.key)) {
  .venv\Scripts\python.exe -c "import secrets; open('.local/defense/manager.key','x').write(secrets.token_hex(32))"
}
$env:PARKVISION_MANAGEMENT_KEY = Get-Content -Raw .local\defense\manager.key
$env:PARKVISION_DATABASE_PATH = "$PWD\.local\defense\demo.sqlite"
$env:PARKVISION_FRAMES_DIR = "$PWD\.local\defense\frames"
$env:PARKVISION_CAMERA_MANAGEMENT_ENABLED = "true"
$env:PARKVISION_IMAGE_ANALYSIS_ENABLED = "true"
$env:PARKVISION_VIDEO_ANALYSIS_ENABLED = "true"
$env:PARKVISION_CAMERA_URLS = "[]"
$env:YOLO_OFFLINE = "true"
$env:YOLO_CONFIG_DIR = "$PWD\.local"
.venv\Scripts\python.exe -m alembic upgrade head
if ($LASTEXITCODE -ne 0) { throw "Migration failed" }
.venv\Scripts\python.exe -m uvicorn parkvision_api.main:app --host 127.0.0.1 --port 18541 --workers 1
```

### Terminal 2 — interface

```powershell
Set-Location C:\Users\hanti\ParkVision
$env:PARKVISION_MANAGEMENT_KEY = Get-Content -Raw .local\defense\manager.key
$env:PARKVISION_API_URL = "http://127.0.0.1:18541"
Invoke-RestMethod http://127.0.0.1:18541/api/v1/health/ready
Set-Location apps\web
# Une fois avant la soutenance ou après une modification du frontend
npm.cmd run build
if ($LASTEXITCODE -ne 0) { throw "Build failed" }
npm.cmd run start -- -H 127.0.0.1 -p 18542
```

Ouvrir http://127.0.0.1:18542/settings. Une fois les serveurs démarrés, tout le cycle de monitoring se pilote à l’écran. À la fin, choisir Stop Monitoring, attendre idle puis utiliser Ctrl+C dans chaque terminal. Les configurations persistent sans redémarrage automatique de la surveillance.

## Scénario principal

1. Dans **Camera Source Configuration**, choisir **New source**, saisir `PK-replay` et `PKLot demo`, sélectionner **Recorded Video Replay** et importer `.local/phase92-final/pklot.avi`. Formats MP4/AVI, limites par défaut 100 Mio et 120 s. En cas de démonstration répétée, sélectionner la source enregistrée.
2. Conserver **Stable** et **Loop Playback**. L’intervalle de 12 s par défaut est une attente après traitement, entre 1 et 20 s. Pour une courte démonstration sur ce poste, 3 s ont été testées. Une image source par cycle, sans synchronisation avec la vitesse d’origine.
3. **Test Connection & Preview** puis **Import JSON** avec `.local/phase92-final/rois.json`. Vérifier les 100 polygones sur 1280 × 720. Les places sont définies manuellement. Pour une nouvelle scène, dessiner les sommets puis Finish space, Redraw ou Delete. Une résolution identique ne garantit pas le même cadrage.
4. **Save Source**, puis **Start Monitoring**. Le navigateur ouvre Live sur la caméra. Attendre RUNNING, ONLINE et une observation récente. Vérifier la progression du JPEG et de l’heure. La première observation initialise chaque place. Instant Detection, Balanced et Stable exigent ensuite respectivement 1, 2 ou 3 observations concordantes pour changer d’état. Le score IoU brut peut différer de l’état confirmé. La boucle et une coupure réinitialisent la confirmation. Occlusions et mauvais cadrage peuvent produire des faux positifs ou négatifs.
5. Dans Overview vérifier les compteurs et la mention de relecture. Dans Analytics sélectionner la caméra et une période prédéfinie. Les observations sont horodatées à l’acquisition et chaque passage augmente les statistiques. Ne pas interpréter les répétitions comme une fréquentation réelle. Les agrégats incluent toutes les observations de la période. Employer un nouvel ID pour tout nouveau cadrage. Les analyses ponctuelles restent séparées.
6. Revenir à Settings. **Restart Monitoring** puis confirmer pour revenir au début. **Stop Monitoring** puis confirmer avant modification ou analyse ponctuelle. Pour modifier les ROI, retester sans remplacer le fichier pour récupérer les polygones actifs. Après expiration d’un aperçu, recommencer le test. En cas de fin de vidéo sans boucle, le worker passe à STOPPED/OFFLINE. Une valeur ancienne reste historique.

## Smartphone et caméra IP

L’administrateur configure avant lancement du terminal 1, à la place de la liste vide, les URL exactes nécessaires. Exemple à adapter avec ses propres adresses privées.

```powershell
$env:PARKVISION_CAMERA_URLS = '["http://192.168.1.20:8080/video","https://192.168.1.21/jpeg"]'
```

Choisir **Live Smartphone Stream** ou **Live IP Camera**, saisir l’URL sans secret, tester et vérifier une image récente avant de tracer les ROI. Utiliser un réseau privé maîtrisé. Désactiver brièvement le flux pour observer RECONNECTING puis le réactiver pendant les cinq tentatives espacées de 3 s. Vérifier une nouvelle heure, le retour ONLINE et l’absence d’observations pendant la coupure. Après épuisement, vérifier Last Error et redémarrer une fois la source rétablie.

HTTP(S) JPEG ou MJPEG sur IPv4 privée uniquement. Ni redirections, DNS, paramètres, identifiants intégrés, ni RTSP direct. Une caméra exclusivement RTSP doit fournir un sous-flux compatible ou passer par un relais MJPEG local de confiance configuré séparément. Ne jamais saisir un mot de passe dans l’interface. Pour HTTPS, définir PARKVISION_CAMERA_AUTH_FILE vers un fichier JSON privé, lisible uniquement par le compte de service, associant chaque URL exacte à la valeur de son en-tête Authorization. Utiliser un certificat valide pour cette IP. Le fichier doit rester hors du dépôt. Les URL sans identifiants sont stockées dans SQLite. Le proxy local suppose un utilisateur et des applications locales de confiance. Ne pas le publier sur le LAN.

## Soutenance Docker hors ligne

Depuis la racine après création de la clé, avec Docker Desktop actif et les ports 8000 et 3000 libres. Ne pas activer les profils worker ou yolo en parallèle. Le service web et l’API vision doivent embarquer la même révision. Ne pas utiliser d’ancienne image pour valider ces changements.

```powershell
$env:PARKVISION_MANAGEMENT_KEY = Get-Content -Raw .local\defense\manager.key
$env:COMPOSE_PARALLEL_LIMIT = "1"
$env:PARKVISION_API_PORT = "8000"
$env:PARKVISION_WEB_PORT = "3000"
$env:PARKVISION_CAMERA_URLS = "[]"
$env:PARKVISION_VISION_BASE = "parkvision-yolo:latest"
$compose = @("-p","pvdefense","-f","docker-compose.yml","-f","docker-compose.vision.yml")
docker compose @compose config --quiet
if ($LASTEXITCODE) { throw "Configuration invalide" }
docker compose @compose up --no-build --pull never -d --wait api web
docker compose @compose ps
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health/ready
```

Après Stop Monitoring et le retour à idle, arrêter les services si nécessaire dans le même terminal.

```powershell
docker compose @compose stop web api
```

Accès http://127.0.0.1:3000/settings. Le montage des poids est en lecture seule. Le volume frames contient aussi les enregistrements persistants dédupliqués par contenu. Surveiller sa taille, aucun effacement automatique des anciens enregistrements persistants. Pour HTTPS avec authentification, monter le fichier privé en lecture seule via une surcharge Compose locale et renseigner son chemin interne dans PARKVISION_CAMERA_AUTH_FILE du service api. Éviter de diffuser les sorties de configuration contenant des secrets.


### Préparation initiale et répétition

Sur le poste validé, conserver Docker Desktop, les trois images pvdefense, les volumes, les poids et la clé locale. Pour reconstruire avant la soutenance, exécuter le bloc de configuration ci-dessus jusqu’à config --quiet inclus, puis lancer les builds suivants avant la commande up. Cette étape peut nécessiter Internet. La base parkvision-yolo:latest doit déjà être disponible pour cette variante.

```powershell
foreach ($service in "init","api","web") {
    docker compose @compose build $service
    if ($LASTEXITCODE) { throw "Échec du build $service" }
}
```

Pour une répétition hors ligne, utiliser uniquement le bloc de démarrage. Dans Settings, choisir la source PKLot enregistrée, vérifier Recorded Video Replay, Stable, Loop Playback et 2 s. Si la base est vierge, suivre le parcours d’import plus haut. Cliquer sur Start Monitoring, attendre deux images distinctes et contrôler ONLINE et la fraîcheur. Ouvrir Overview puis Analytics en choisissant la caméra et la période du jour. Revenir dans Settings pour Restart puis Stop. Les passages successifs enrichissent l’historique. Les compteurs sont des estimations sans annotation de référence. [Résultats Docker](sprint-reports/live-monitoring.md).
