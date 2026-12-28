# Sprint 7 · Rapport technique

## Phase 9.4

**Recette backend terminée le 27 décembre 2026. Clôture fonctionnelle proposée, validation finale en attente.** Les critères d’acceptation initiaux du Plan sont satisfaits sur une source contrôlée. Les comptes rendus suivants sont les relevés des phases précédentes. La présente section fait foi pour le déploiement final. Aucun démarrage du Sprint 8, aucune opération Git.

### Audit et périmètre

Docker Desktop était installé mais arrêté. Démarrage sur desktop-linux, Engine 29.3.1, Compose 5.1.0. Le démarrage de Docker a aussi relancé automatiquement des services tiers selon leurs politiques. Ils n’ont pas été arrêtés par la recette. Inventaire initial de 45 images, 45 conteneurs, 92 volumes locaux et 14 Go de cache. Les images parkvision-api et parkvision-web existaient déjà. Le projet de recette utilise exclusivement pv94h27 et le port 127.0.0.1:18947.

Hôte Intel Core i5-10310U, quatre processeurs logiques, 15,76 Gio de RAM dont 2,84 Gio disponibles avant Docker. Moteur Linux doté de quatre CPU et 7,64 Gio. Espace libre C de 32,93 Gio avant et 26,03 Gio après la recette. La variation globale inclut les caches et l’activité de la machine. Estimation avant autorisation de 0,6 à 1,5 Go de téléchargement, 4 à 9 Go temporaires et 10 à 45 min hors cache. Téléchargements et builds autorisés après présentation de cette estimation. Le trafic total n’a pas été instrumenté.

### Images et services réellement exécutés

| Service | Profil | Taille docker image ls | Résultat |
|---|---|---:|---|
| init | commun | 258 MB | Cible api, migration initiale et réexécution sans perte, sortie 0 |
| api | commun | 258 MB | FastAPI et Uvicorn, sonde de disponibilité du schéma healthy, sortie 0 |
| worker | mock | 258 MB | MockProvider, heartbeat et JPEG synthétiques, healthy puis sortie 0 |
| yolo | yolo | 2,32 GB | Torch 2.11.0+cpu, Torchvision 0.26.0+cpu, Ultralytics 8.4.228, healthy puis sortie 0 |

Tailles affichées par le moteur, couches partagées. Les tailles ne s’additionnent pas pour estimer le disque physique. Le service web existant est exclu de la recette, sans build ni démarrage. Le Dockerfile sépare dépendances communes et extras vision/cpu. Dans le conteneur API, aucun des modules torch, ultralytics, cv2, numpy et shapely n’est installé ou importé après import de l’application.

### Preuves de persistance et d’isolation

- Initialisation du volume vierge par Alembic, révision 0001 et données de démonstration. WAL actif. SQLite integrity_check ok et foreign_key_check vide. UID/GID 10001. Volume pv94h27_database en lecture/écriture pour SQLite. pv94h27_frames accessible en écriture par les workers, en lecture seule par api. Aucune suppression de volume.
- Après arrêt du mock, 18 snapshots CAM-01, 54 états, JPEG 18 de 50 139 octets identique après redémarrage de l’API. Recréation des conteneurs avec les mêmes volumes, numérotation poursuivie. Nouvel arrêt et reprise indépendants, historique 1 à 50 conservé, états du snapshot 9 identiques à l’archive HTTP. Les 50 captures incluent les trois exemples initiaux. Les 49 ratios connus alimentent les agrégats horaires et journaliers, le ratio entièrement inconnu est exclu.
- Un état unhealthy transitoire du mock a été observé pendant le build CPU. Un dépassement de 5 s a été constaté dans le journal de la sonde. Timeout porté à 15 s sans modifier la fraîcheur métier de 30 s. Après recréation, les deux profils ont atteint healthy. La première sonde YOLO a attendu la première capture pendant la période de démarrage.
- Profil yolo sans réseau, montages en lecture seule de yolov8s.pt, rois.json et pklot.avi. Source FFV1 de la Phase 9.2, relecture PKLot PUCPR de trois images de validation et 100 places. Aucun téléchargement de poids. Trois inférences sur les cinq autorisées. Les 300 scores et les 300 statuts correspondent exactement aux résultats locaux de la Phase 9.2. Occupées brutes 9, 11, 12 et confirmées 9, 9, 9. Les décisions différées restent celles de la confirmation temporelle.
- Snapshots PUCPR 51 à 53, 300 états, 9 % d’occupation moyenne dans les agrégats horaire et journalier. Après nouvelle recréation de la seule API, les trois réponses historiques ont les mêmes états que les archives HTTP. Les deux JPEG persistés sont vérifiables avec les métadonnées de leurs snapshots respectifs, CAM-01 50 (50 029 octets) et PUCPR 53 (358 496 octets). HTTP 409 après arrêt, historique accessible, STOPPED/OFFLINE sans erreur. Bilan SQLite de 53 captures et 450 états.
- [Sonde HTTP](../../scripts/check_compose_api.py) exécutée sur le mock et sur les trois observations réelles. Les douze GET répondent 200 en activité, OpenAPI identique à l’export, compteurs et provenance vérifiés. JPEG 960 × 540 avec marqueur true pour le mock, 1280 × 796 avec marqueur false pour la vidéo. Preuves hors Git dans .local/pv94mock et .local/pv94yolo.
- Les quatre conteneurs de la recette sont arrêtés avec code 0. Images et volumes conservés. [Commandes de soutenance et arrêt](../backend.md#soutenance-du-backend).

### Critères de clôture et relais

| Critère | Verdict |
|---|---|
| Migration sur base vierge | Validé dans Docker et par les tests de migration |
| Historique après redémarrage | Validé après redémarrage et recréation des conteneurs |
| Indépendance worker et accès web | Validée par processus, images et tests. L’API lit les observations sans inférence |
| Pipeline sur source contrôlée | Validé en local et dans Docker CPU |
| Perte et reprise | Tests simulés et fichier absent, caméra IP physique non validée |
| Qualité | 152 tests réussis en 36,54 s. Ruff check réussi, 138 fichiers conformes au formatage. Arbres syntaxiques identiques avant/après normalisation des trois fichiers. Verrou uv contrôlé hors ligne |
| Livrables | Documentation, OpenAPI, migrations, exemples et [contrats par écran](../sprint-08-contracts.md) disponibles |
| Validation finale et publication | En attente de validation. Revue de l’équipe et CI sur commit publié non réalisées. Aucun tag sprint-07-ok créé |

Overview, Live Monitoring et Analytics disposent de routes de lecture. Parking Settings reste en consultation seule. Model Benchmark dispose du [JSON v1 validé](../sprint-reports/sprint-06/benchmark.json), sans endpoint dédié. Le mode de distribution côté écran reste à choisir. Aucun développement du frontend. La caméra physique, l’endurance, les limites de rétention et les droits d’accès en déploiement partagé restent hors de la preuve actuelle. Le serveur est réservé à la boucle locale.

## Phase 9.3

Phase 9.2 validée avec ses limites. Recette de bout en bout réalisée sur vidéo enregistrée. Phase 9.3 validée avec ses limites.

### Source et méthode

L’inventaire distingue le MP4 du Sprint 5, les deux relectures locales FFV1 de trois images PKLot de la Phase 9.2 et les petits fichiers de test d’ordre de lecture. Le couple documenté dans scripts/demo_occupancy.py correspond à la résolution du [fichier de six ROI](../../configs/parking_demo.json). La vidéo locale data/demo/parking_demo.mp4 contient 432 images de 2560 × 1440 à 29,97 images/s, soit 14,41 s. Caméra logique demo-camera, places A01 à A06. Aucune coordonnée ajoutée.

Le [scénario de recette](../../scripts/check_video_e2e.py) décode les 432 images et soumet la dernière de chaque groupe de huit à YOLOv8s (indices 7 à 431, base zéro). Total de 54 inférences CPU avec le profil des phases 9.1 et 9.2. Le worker réel utilise un intervalle de 1 ms et le repository instrumenté interroge l’API après chaque heartbeat de nouvelle capture. Uvicorn a tourné dans un processus séparé sur 127.0.0.1:61479, port attribué par le système puis libéré. Contrôle des imports vision dans le processus API.

### Transitions et temporalité

La décision instantanée utilise l’IoU non arrondie et le seuil 0.3028182733514817. Les six places ont été vérifiées sur les 54 snapshots. Le premier état est immédiat. Les cinq changements confirmés suivent trois décisions concordantes. Les numéros de snapshot commencent à 1.

| ROI | Transition | Premier signal → confirmation | Indices vidéo | Délai entre réceptions JPEG |
|---|---|---|---|---:|
| A02 | OCCUPIED → FREE | 3 → 5 | 23 → 39 | 2,168 s |
| A02 | FREE → OCCUPIED | 7 → 9 | 55 → 71 | 2,662 s |
| A05 | FREE → OCCUPIED | 18 → 20 | 143 → 159 | 4,194 s |
| A03 | OCCUPIED → FREE | 30 → 32 | 239 → 255 | 1,772 s |
| A03 | FREE → OCCUPIED | 35 → 37 | 279 → 295 | 1,939 s |

Le délai est de deux intervalles échantillonnés, soit 16/29,97 = 0,534 s sur la vidéo. La moyenne murale entre la réception du JPEG du premier signal et celle du JPEG confirmé est de 2,547 s. Ces durées partent du premier signal observé. L’instant physique exact du mouvement n’est pas annoté. Sur A03, les JPEG 30 et 35 montrent le changement visuel avant la confirmation aux snapshots 32 et 37. Le montage temporel de la vidéo et l’échantillonnage limitent toute extrapolation à une caméra physique.

### Latence applicative et débit

| Mesure sur 54 cycles | Valeur |
|---|---:|
| Moyenne | 1 294,52 ms |
| P50 | 1 082,89 ms |
| P95 | 2 300,79 ms |
| Première observation | 4 569,9 ms |
| Fenêtre mesurée | 71,538 s |
| Débit effectif | 0,755 snapshot/s |

Horloge monotone entre le début de lecture d’un groupe de huit images et la réception HTTP complète du JPEG, avec décodage, détection, IoU, confirmation, transaction SQLite et agrégats, annotation, publication atomique, heartbeat et GET /frame. La première exécution est incluse, le chargement du modèle et le démarrage du serveur sont exclus. Les GET de contrôle supplémentaires et l’archivage entre cycles influent sur le débit global. Les mesures locales ne sont pas un benchmark CPU isolé. Le Sprint 6 mesurait le calcul scientifique sur PKLot après chauffe, sans ce chemin applicatif.

### Cohérence, REST et résilience

54 snapshots, 324 observations (296 OCCUPIED, 28 FREE, 0 UNKNOWN). Quatre captures ont 4 places occupées, vingt en ont 5 et trente en ont 6. Moyenne vérifiée de 91,358 % (minimum 66,667 %, maximum 100 %). Les agrégats SQLite horaire et journalier ont chacun 54 échantillons et correspondent au recalcul sur l’historique et aux réponses analytics.

Les douze GET du [catalogue REST](../api.md) ont renvoyé HTTP 200 en activité, racine, santé, disponibilité, liste et détail des caméras, places, supervision, occupation, historique, statistiques, synthèse et JPEG. Vérification des 54 réponses binaires, champ X-Frame-Synthetic=false, identifiant, UTC, pipeline, compteurs, états et fraîcheur. Relecture indépendante des 54 JPEG décodables de 2560 × 1516, métadonnées et empreintes conformes aux snapshots SQLite. Historique complet dans l’ordre décroissant.

- Avant la première capture, JPEG HTTP 204. Pendant la lecture, ONLINE et données fraîches, sans heartbeat expiré. À l’arrêt, STOPPED/OFFLINE, is_stale=true, historique disponible et JPEG HTTP 409 malgré un heartbeat récent.
- [Contrôle HTTP complémentaire](../../tests/integration/test_worker_http.py) sur base temporaire distincte. Le mock sert un JPEG synthétique HTTP 200. Un fichier absent déclenche RECONNECTING puis ERROR/OFFLINE après épuisement des reprises. Aucun appel au détecteur, aucun nouveau snapshot, HTTP 409 sur l’ancienne image.
- La perte puis la reprise IP sont simulées dans test_yolo_worker.py. La première et la deuxième observation de reprise restent UNKNOWN et la troisième confirme. Aucun essai de coupure physique.
- Aucun défaut applicatif confirmé nécessitant un changement du code de production. 151 tests réussis, Ruff check global réussi. Ruff format signale uniquement les trois fichiers antérieurs demo_occupancy.py, prepare_pklot_manifest.py et occupancy/engine.py.

### Reproduction PowerShell

Depuis la racine avec les profils vision, cpu et dev, le checkpoint local et les données de démonstration. Chaque nouvelle exécution effectue 54 inférences. Le répertoire doit être neuf. Le serveur temporaire est lancé et fermé par le script.

```powershell
Set-Location -LiteralPath 'C:\Users\hanti\ParkVision'
$d = Join-Path $PWD ('.local\e2e-' + [guid]::NewGuid().ToString('N'))
$env:YOLO_OFFLINE = 'true'
$env:YOLO_CONFIG_DIR = Join-Path $PWD '.local'
.\.venv\Scripts\python.exe -m scripts.check_video_e2e $d
Get-Content -LiteralPath (Join-Path $d 'summary.json')
.\.venv\Scripts\python.exe -m pytest -q --basetemp "$d\pytest"
.\.venv\Scripts\ruff.exe check .
```

Preuves du passage effectué dans `.local/phase93/` (hors Git) avec run.db, routes.json, after.json, summary.json, les paires 01 à 54 de fichiers JSON et JPEG, et le dernier JPEG atomique dans frames. Les tests automatisés utilisent des doubles sans inférence réelle supplémentaire.

## Phase 9.2

Phase 9.1 validée avec ses limites. Phase 9.2 testée sur enregistrement, en attente de validation. Phase 9.3 non commencée.

### Worker et provenance

`--provider mock` reste le défaut. Seul `--provider yolo` importe la vision et charge une fois YOLOv8s dans le worker. La configuration du Sprint 6 et les quatre threads de la Phase 9.1 sont conservés. Le worker accepte `--kind video` (fichier local), `image` ou `ip` (URL compatible avec la source IP). Il exige une caméra enregistrée et un fichier RoiSet dont les identifiants et polygones correspondent exactement aux places actives. Vérification avant inférence puis sous verrou SQLite. Les coordonnées proviennent du manifeste, sans redimensionnement des polygones.

L’heure UTC du décodage devient celle du snapshot. Pour une relecture, il s’agit de l’heure de traitement de la vidéo, sans conversion de la date PKLot en horaire de capture actuel. L’intervalle est une pause entre traitements. Les moyennes décrivent les observations traitées à cette cadence. Le moteur conserve en confidence l’IoU brute et en status la décision confirmée. Le JPEG emploie le statut confirmé, vert pour FREE, orange pour OCCUPIED, jaune pour UNKNOWN. Il ajoute un bandeau de 76 pixels en dessous de l’image, avec provenance, caméra, identifiant, UTC et compteurs.

La transaction du repository sauvegarde états et agrégats. Après commit, le fournisseur rend uniquement le snapshot lié à l’image retenue. Le stockage JPEG atomique vérifie caméra, identifiant, timestamp, version, provenance et empreinte des états. SQLite et le fichier restent deux écritures distinctes. Une image absente ou incohérente ne doit pas être affichée. FastAPI lit le résultat sans charger la vision. X-Frame-Synthetic=false indique une capture réelle, y compris un enregistrement.

La fin normale d’une vidéo après lecture mène à STOPPED/OFFLINE. OpenCV peut aussi signaler une erreur de décodage par une fin de lecture. Une source IP interrompue déclenche RECONNECTING et une nouvelle ouverture sans recharger le modèle. Après épuisement des reprises, ERROR/OFFLINE. Aucun snapshot en cas de perte, UNKNOWN interne puis trois observations pour reconfirmer. Les heartbeats continuent entre captures et pendant les délais de reprise. Une lecture ou inférence synchrone bloquée peut faire expirer le heartbeat. L’API contrôle aussi l’âge de la capture et la concordance avec last_frame_at.

### Démonstration PowerShell

Depuis la racine avec les profils vision et cpu, yolov8s.pt et les données PKLot locales. La préparation refuse un répertoire existant. Pour rejouer ensuite, conserver la base et relancer uniquement le worker, ou choisir un autre répertoire dans les deux terminaux.

Terminal 1, préparation et API

```powershell
Set-Location -LiteralPath 'C:\Users\hanti\ParkVision'
$d = Join-Path $PWD '.local\demo-yolo92'
.\.venv\Scripts\python.exe -m scripts.prepare_yolo_replay $d
if ($LASTEXITCODE -ne 0) { throw 'Préparation refusée' }
$env:PARKVISION_DATABASE_PATH = Join-Path $d 'replay.db'
$env:PARKVISION_FRAMES_DIR = Join-Path $d 'frames'
.\.venv\Scripts\python.exe -m uvicorn parkvision_api.main:app --host 127.0.0.1 --port 8000 --workers 1
```

Terminal 2, worker sur vidéo enregistrée

```powershell
Set-Location -LiteralPath 'C:\Users\hanti\ParkVision'
$d = Join-Path $PWD '.local\demo-yolo92'
$env:YOLO_OFFLINE = 'true'
$env:YOLO_CONFIG_DIR = (Resolve-Path .local).Path
.\.venv\Scripts\python.exe -m parkvision.inference.worker --provider yolo --kind video --camera PUCPR --source "$d\pklot.avi" --rois "$d\rois.json" --database "$d\replay.db" --frames-dir "$d\frames" --interval 8 --heartbeat 2
```

Ouvrir [frame](http://127.0.0.1:8000/api/v1/cameras/PUCPR/frame), [occupancy](http://127.0.0.1:8000/api/v1/cameras/PUCPR/occupancy) et [status](http://127.0.0.1:8000/api/v1/cameras/PUCPR/status) pendant la lecture. La fenêtre est courte. Avant la première image, HTTP 204. Après arrêt, HTTP 409 pour frame.

### Preuves locales

Deux relectures indépendantes de trois images sans perte FFV1 (indices validation 12 à 14, PUCPR, 100 ROI), soit six inférences. La démonstration a utilisé un worker CLI séparé, une API ASGI locale, un intervalle de 2 s et un heartbeat de 0,5 s. Les commandes interactives allongent la fenêtre de consultation. Les pixels décodés ont été comparés aux JPEG sources. Chaque passage reproduit les 300 scores et décisions brutes du Sprint 6 sans écart.

| Image | Occupées brutes | Confirmées | Décisions différées | UNKNOWN |
|---|---:|---:|---:|---:|
| 1 | 9 | 9 | 0 | 0 |
| 2 | 11 | 9 | 4 | 0 |
| 3 | 12 | 9 | 5 | 0 |

Base finale locale `.local/phase92-final/replay.db`, trois snapshots, 300 observations, un agrégat horaire et un journalier à 9 % sur trois captures chacun. Exemples locaux `.local/phase92-final/frame-3.jpg` et `.local/phase92-final/snapshot-3.json` reçus pendant RUNNING/ONLINE. Les trois réponses JPEG ont les mêmes identifiants et timestamps que les snapshots. Arrêt propre à la fin et refus du JPEG obsolète. La reconnexion IP a été testée avec captures simulées uniquement. Aucun test de caméra physique ou de conteneur.

150 tests réussis. Ruff check global réussi. Ruff format signale les trois fichiers préexistants demo_occupancy.py, prepare_pklot_manifest.py et occupancy/engine.py.

## Phase 9.1

Le [fournisseur YOLOv8s](../../src/parkvision/inference/yolo.py) implémente PredictionProvider hors de FastAPI et du worker. Le profil vision déclare PyYAML. Le profil cpu fournit les bibliothèques IA.

Construire YOLOv8sProvider(source, rois) depuis la racine avec un FrameSource et un RoiSet validé, source_id égal à camera_id. Une instance par caméra et séquence, appels séquentiels et close() en finally. Version yolov8s-iou-v1-temporal3.

- Le constructeur vérifie le [profil v1](../../configs/models.yaml) par empreinte du JSON trié, les classes, Ultralytics 8.4.228 et le SHA-256 local. Toute évolution du profil nécessite une revue de cette empreinte. Quatre threads Torch, Ultralytics et OpenCV comme le générateur du benchmark, réglage global au processus. YOLODetector charge yolov8s.pt une fois.
- Image entière BGR uint8 aux dimensions des ROI, CPU, imgsz 1280, confiance 0,05. Prétraitement Ultralytics, NMS par classe à 0,5 et maximum 1 000 selon les défauts locaux. Filtre bicycle 1, car 2, motorcycle 3, bus 5 et truck 7.
- evaluation.geometry.scores applique le maximum IoU boîte/polygone du Sprint 6. La branche iou_scores du moteur évite le recouvrement historique du Sprint 5. Score ≥ 0.3028182733514817 pour OCCUPIED, sinon FREE. Une image valide sans véhicule détecté donne des scores nuls.
- OccupancyEngine accepte le premier état puis exige trois observations consécutives pour changer vers FREE ou OCCUPIED. Le snapshot métier utilise le timestamp fourni converti en UTC et recalcule ses compteurs. confidence contient le score IoU brut courant (evidence max-iou), qui peut diverger du statut confirmé.
- Une image inutilisable, une fin de flux ou une erreur d’acquisition déclarée entraîne UNKNOWN immédiatement dans le moteur et SourceUnavailableError sans snapshot. Si la source continue, les deux premières observations concordantes de reprise restent UNKNOWN avec ratio null. Un itérateur épuisé nécessite une nouvelle source. Les erreurs du modèle remontent séparément.

### Vérification réelle limitée

Le [contrôle manuel](../../scripts/check_yolo_provider.py) lit trois images de validation PUCPR du 12 septembre 2012 et les scores archivés de yolo-validation-full-v2.jsonl. Une sélection avec géométries différentes a été refusée avant inférence. Les indices 12 à 14 partagent 100 ROI.

| Heure | Occupées brutes | Occupées publiées | États modifiés par confirmation | Écart maximal IoU initial |
|---|---:|---:|---:|---:|
| 07:07:55 | 9 | 9 | 0 | 5,46 × 10⁻⁷ |
| 07:13:08 | 11 | 9 | 4 | 2,10 × 10⁻⁶ |
| 07:18:22 | 12 | 9 | 5 | 5,66 × 10⁻⁷ |

Premier passage, 300/300 décisions brutes identiques et aucun UNKNOWN. Le contrôle numérique initial échoue sur la deuxième image (tolérance 10⁻⁶). Après alignement des threads, une nouvelle instance sur les deux dernières images reproduit exactement les 200 scores et décisions. Elle publie 11 puis 11 occupations sans UNKNOWN car son historique débute sur la deuxième image. Cinq appels réels au total. La séquence complète n’a pas été rejouée après correction.

144 tests réussis, dont 13 nouveaux cas simulés. test_no_vision_imports génère OpenAPI en interdisant les imports vision. Ruff check global, formatage des trois nouveaux fichiers Python et uv lock --check hors ligne réussis. Le moteur conserve ses écarts de formatage antérieurs.

## Bilan historique de Phase 8

**Statut : ouvert.** Responsable prévu par [Plan.md](../../Plan.md#sprint-7--backend-et-stockage) : Ahmed. Le backend synthétique a été validé localement. L’intégration du pipeline de vision réel et la recette en conteneurs restent à faire. Aucun tag de clôture.

## Livrables et niveau de preuve

| Périmètre | Vérification | Verdict |
|---|---|---|
| Contrats et configuration | États, dates UTC, compteurs, valeurs nulles et imports isolés | Local validé |
| Stockage | Migration Alembic 0001 sur base vierge, clés étrangères, rollback, historique relu après réouverture, reprise sans doublon | Local validé |
| HTTP | 12 routes GET dont 10 sous /api/v1, Swagger et schémas de réponse | ASGI et démonstrations locales |
| Analytics | Agrégats UTC, reconstruction idempotente, bornes, périodes inconnues et rollback | Local validé |
| Worker | Source simulée, arrêt propre, reprises limitées, expiration de la supervision et lectures concurrentes sur deux moteurs SQLite | Local validé sur le mock |
| Images | JPEG synthétique, contrôle de cohérence, remplacement atomique, refus après arrêt | Local validé sur le mock |
| Docker | Configuration standard et profil mock, cibles distinctes, volumes SQLite et images, lecture seule côté API pour les images | Statique uniquement |
| Vision réelle | Modèle, caméra physique, perte de flux et reprise en conditions réelles | Non commencé |

Les vérifications manuelles rapportées par l’utilisateur couvrent Swagger, les captures toutes les cinq secondes, STOPPED et OFFLINE après Ctrl+C, l’expiration du heartbeat, l’affichage du JPEG, l’évolution des annotations et le retour 409 après arrêt. Les régressions de Phase 8 ont été exécutées avec des données synthétiques, sans démarrage de serveur réseau.

## Audit et corrections

- Une caméra désactivée entre deux cycles conservait une capture qualifiée de récente jusqu’à la prochaine mise à jour du worker. Le test a obtenu 200 sur le JPEG après désactivation. La règle commune considère désormais l’observation obsolète sur occupancy, status et overview, et la lecture JPEG retourne 409. Les états déclarés du processus restent les derniers reçus.
- Sur frame, les définitions locales 409 et 503 remplaçaient le modèle d’erreur commun dans OpenAPI. Le modèle JSON ErrorResponse est explicite et contrôlé par le test HTTP.
- Les anciennes descriptions du stockage, de la fraîcheur et du transport JPEG ont été actualisées. Le formatage de errors.py a été normalisé.
- Les validations de dates sont présentes aux frontières HTTP et stockage. Elles permettent un 422 lisible et protègent également les appels internes. Aucune refonte des couches ni changement du schéma SQLite.
- L’accès est local et en lecture seule côté HTTP. CORS ne remplace pas l’authentification. Aucun audit offensif et aucune certification de sécurité. Protéger les répertoires et ne pas publier cette API telle quelle sur Internet.

## Recette reproductible depuis la racine

Utiliser le virtualenv déjà installé. Ce bloc PowerShell se limite au backend, en isolant les bases et en restaurant le réglage pytest.

```powershell
$unit = @(
    "tests/unit/test_config.py"
    "tests/unit/test_contracts.py"
    "tests/unit/test_storage.py"
    "tests/unit/test_analytics.py"
    "tests/unit/test_worker.py"
    "tests/unit/test_frame_store.py"
)
$scope = @(
    "apps/api/parkvision_api"
    "src/parkvision/contracts"
    "src/parkvision/inference"
    "src/parkvision/storage"
    "src/parkvision/analytics"
    "migrations"
    "scripts/demo_api.py"
    "tests/integration"
) + $unit
$old = $env:PYTEST_DISABLE_PLUGIN_AUTOLOAD
try {
    $env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = "1"
    .\.venv\Scripts\python.exe -m pytest -q -p anyio.pytest_plugin tests/integration $unit --basetemp=".pytest_cache/phase8-$([guid]::NewGuid())"
} finally {
    $env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = $old
}
.\.venv\Scripts\ruff.exe check $scope
.\.venv\Scripts\ruff.exe format --check $scope
uv lock --check --offline --no-cache
docker compose config --quiet
docker compose --profile mock config --quiet
```

Résultat de la recette ciblée : **66 tests réussis en 20,17 s**, 50 fichiers Python conformes à Ruff, verrou uv cohérent et deux configurations Compose valides. La durée n’est pas une mesure de performance. Les tests couvrent les chemins d’erreurs et de désactivation ajoutés dans un test existant. Aucun build Docker, aucune exécution de conteneur, aucun entraînement ni inférence réelle.

## Passage au Sprint 8

- [Architecture et transport JPEG](../architecture.md), [stockage et relations](../storage.md), [statistiques](../analytics.md).
- [Windows et Docker](../backend.md), [référence HTTP](../api.md), [export OpenAPI v1](../openapi-v1.json).
- [Contrats Next.js par écran](../sprint-08-contracts.md). Overview, Monitoring simulé et Analytics disposent des lectures nécessaires. Settings reste en consultation. Les résultats Benchmark sont disponibles dans le JSON du Sprint 6.
