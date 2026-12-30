# API REST de ParkVision · Sprint 7

[Contrat OpenAPI exporté](openapi-v1.json) · [Démarrage et déploiement](backend.md) · [Consommation Next.js](sprint-08-contracts.md)

Sur le serveur choisi, ouvrir `/docs` pour Swagger, `/redoc` pour ReDoc et `/openapi.json` pour le schéma généré. Les douze routes applicatives utilisent GET, sans corps ni authentification. Réserver cette démonstration à la machine locale. Les URL de documentation sont hors décompte.

## Analyse vidéo

Les sept routes [Video Analysis](video-analysis.md) sous `/api/v1/analyze/video` gèrent la prévisualisation, le lancement asynchrone, le suivi, les résultats, les diagnostics, la lecture MP4 et l’annulation. Le profil vision est requis. La tâche accepte `confirmation_frames` (1, 2 ou 3, par défaut 3). Les résultats et diagnostics renvoient ce nombre et `stabilization_mode`.

## Analyse statique

Le [POST multipart d’analyse d’image](image-analysis.md) s’ajoute aux douze GET du Sprint 7. Le service est désactivé par défaut (503). Le corps contient un fichier `image` et un champ texte `rois`. Le résultat reste indépendant de SQLite.

Le détecteur traite une seule demande à la fois. Sur un conflit de calcul (409), l’en-tête `X-Vision-Owner` indique `monitoring`, `video` ou `image`. Une deuxième requête image simultanée peut être refusée dès la réception du fichier (503 avec `X-Vision-Owner: image`). Un 503 sans cet en-tête ne suffit pas à conclure à un conflit.

Depuis Image Analysis, ouvrir Parking Settings pour arrêter la surveillance et attendre `idle`, ou Video Analysis pour annuler le traitement et attendre son état terminal. Le nouvel onglet retrouve la tâche via `active_video_job` dans l’inventaire protégé, sans exposer son identifiant dans le message d’erreur. Si la gestion des sources est désactivée, utiliser l’onglet vidéo d’origine. Une analyse d’image déjà lancée se termine côté serveur même si son onglet est fermé. Relancer ensuite l’analyse dans l’onglet initial.

## Catalogue

Dans ce tableau, **C** signifie `/api/v1/cameras/{id}`. Remplacer `{id}` par un identifiant de caméra encodé comme segment d’URL, par exemple `CAM-01`. La dernière colonne donne les codes métier usuels. Toutes les routes versionnées héritent aussi des réponses d’erreur communes décrites plus bas.

| GET | Paramètres en plus du chemin | Réponse 200 | Autres codes usuels |
|---|---|---|---|
| `/` | Aucun | ServiceInfo, identifiant et version | — |
| `/health` | Aucun | Health, mêmes champs et `status=ok` | — |
| `/api/v1/health/ready` | Aucun | Ready, `status=ready` si connexion et six tables présentes | 503 |
| `/api/v1/cameras` | Aucun | Tableau CameraResponse ordonné par id, inclut les désactivées | 503 |
| **C** | Aucun | CameraResponse | 404, 503 |
| **C**`/spaces` | Aucun | Tableau SpaceResponse par roi_id, inclut les places inactives | 404, 503 |
| **C**`/status` | Aucun | WorkerResponse, supervision et fraîcheur | 404, 503 |
| **C**`/occupancy` | Aucun | LatestResponse, dernier snapshot enregistré | 204, 404, 503 |
| **C**`/history` | `start`, `end`, `limit`, `offset` | HistoryResponse | 404, 422, 503 |
| **C**`/analytics` | `start`, `end`, `granularity`, `high_threshold` | AnalyticsResponse | 404, 422, 503 |
| `/api/v1/overview` | Aucun | OverviewResponse, dernière observation de chaque caméra | 503 |
| **C**`/frame` | Aucun | JPEG annoté du dernier snapshot valide | 204, 404, 409, 503 |

## Conventions et paramètres

- Temps en UTC, sérialisés en ISO 8601 avec `Z`. Fournir des bornes avec fuseau, par exemple `2026-01-01T08:00:00Z`. Encoder le signe plus d’un décalage en `%2B`. Intervalle `[start, end)`, bornes facultatives, début strictement antérieur à la fin.
- Historique décroissant par date et identifiant. `limit` entier de 1 à 500, défaut 50. `offset` entier positif ou nul, défaut 0. Pour continuer sans décalage dû aux nouvelles captures, reprendre le dernier `timestamp` comme `end`, `offset=0`, avec le même `start`. Le contrat ne fournit pas de total.
- Analytics croissant par début de période UTC. `granularity=hour` par défaut ou `day`. `high_threshold` dans [0,1], défaut 0,8. Sans bornes, tout l’historique est lu. Pour une fenêtre partielle, seules ses captures sont comptées.
- Les taux sont des fractions. `0` signifie zéro mesuré, `null` signifie indéterminé. Les compteurs sont entiers. Un tableau vide est une réponse valide.
- `/health` confirme que le processus répond. `/api/v1/health/ready` vérifie les tables, sans vérifier chaque colonne, le worker, le flux ou les images.

## Exemples de réponses

Exemples synthétiques indépendants. Retrouver les types, champs requis et valeurs nullables dans `components.schemas` de l’[export](openapi-v1.json).

### Service et configuration

```json
{"service":"parkvision-api","version":"0.1.0","status":"ok"}
```

`/` omet `status`. La disponibilité du stockage renvoie `{"status":"ready"}`.

```json
{"id":"CAM-01","name":"Demo parking","enabled":true,"created_at":"2026-01-01T07:00:00Z"}
```

La liste des caméras est un tableau de ces objets. Les coordonnées des polygones sont des paires de pixels dans le repère de configuration, distinct du rendu JPEG redimensionné.

```json
[{"camera_id":"CAM-01","roi_id":"A01","polygon":[[0,0],[90,0],[90,100],[0,100]],"active":true}]
```

### Supervision et observation

```json
{"camera_id":"CAM-01","worker_status":"RUNNING","camera_status":"ONLINE","last_heartbeat":"2026-01-01T10:00:02Z","heartbeat_stale":false,"last_frame_at":"2026-01-01T10:00:00Z","observation_at":"2026-01-01T10:00:00Z","pipeline_version":"mock-v1","is_stale":false,"stale_after_seconds":30,"last_error":null}
```

Les états et dates du worker valent `null` avant son premier signal. `observation_at` et `pipeline_version` viennent de la dernière capture sauvegardée, même sans worker. Voir les [règles de supervision](architecture.md#supervision).

```json
{
  "id": 5, "camera_id": "CAM-01", "pipeline_version": "mock-v1",
  "timestamp": "2026-01-01T10:00:00Z",
  "states": {
    "A01": {"roi_id":"A01","status":"OCCUPIED","confidence":1.0,"evidence":"mock"},
    "A02": {"roi_id":"A02","status":"FREE","confidence":1.0,"evidence":"mock"},
    "A03": {"roi_id":"A03","status":"UNKNOWN","confidence":0.0,"evidence":"mock"}
  },
  "occupied_count":1,"known_count":2,"unknown_count":1,"occupancy_ratio":0.5,
  "source":"last_saved","is_stale":false
}
```

`states` est un dictionnaire par ROI. `confidence` est entre 0 et 1. `evidence` est une justification technique. `history.items` contient ces mêmes snapshots sans `source` ni `is_stale`. Exemple pour une caméra sans historique :

```json
{"items":[],"limit":50,"offset":0}
```

### Statistiques et synthèse

```json
{
  "camera_id":"CAM-01","granularity":"hour","method":"mean_of_non_null_snapshot_rates","high_threshold":0.5,
  "summary":{"snapshot_count":1,"sample_count":1,"coverage":1.0,"average_occupancy":0.5,"minimum":0.5,"maximum":0.5},
  "periods":[{"bucket_start":"2026-01-01T10:00:00Z","snapshot_count":1,"sample_count":1,"coverage":1.0,"average_occupancy":0.5,"minimum":0.5,"maximum":0.5,"high_occupancy":true}]
}
```

```json
{
  "source":"last_saved","is_stale":false,"camera_count":1,"enabled_camera_count":1,
  "totals":{"active_spaces":3,"occupied":1,"free":1,"unknown":1,"unobserved":0,"occupancy_ratio":0.5},
  "cameras":[{"camera_id":"CAM-01","enabled":true,"timestamp":"2026-01-01T10:00:00Z","pipeline_version":"mock-v1","is_stale":false,"active_spaces":3,"occupied":1,"free":1,"unknown":1,"unobserved":0,"occupancy_ratio":0.5}]
}
```

Les moyennes, la couverture et les cas vides sont définis dans [Analytics](analytics.md).

### JPEG et erreurs

Le marqueur `X-Frame-Synthetic` vaut `true` pour le schéma mock et `false` pour une capture annotée par YOLOv8s, y compris une vidéo enregistrée. Vérifier le bandeau RECORDING, IMAGE ou IP SOURCE pour la provenance. Les couleurs décrivent les états confirmés. La valeur confidence de max-iou est le score géométrique instantané. Comparer X-Snapshot-Id et X-Frame-Timestamp aux champs id et timestamp de la réponse occupancy.

`/frame` renvoie du binaire, jamais du JSON en succès. En-têtes de la démonstration :

```http
Content-Type: image/jpeg
Cache-Control: no-store, max-age=0
X-Content-Type-Options: nosniff
X-Snapshot-Id: 5
X-Frame-Timestamp: 2026-01-01T10:00:00Z
X-Pipeline-Version: mock-v1
X-Frame-Synthetic: true
```

| Code | Interprétation et conduite |
|---|---|
| 204 | Aucune capture pour occupancy, ou capture ou fichier absent pour frame. Corps vide, ne pas appeler `json()`. |
| 404 | Ressource inconnue. Exemple `{"detail":"Camera or space not found"}`. |
| 409 | Conflit, JPEG obsolète, désynchronisé ou non vérifiable. Masquer l’image et relire le statut. |
| 422 | Validation FastAPI, `detail` est un tableau avec `loc`, `msg` et `type`. Corriger le paramètre indiqué. |
| 500 | Incohérence ou erreur interne. `{"detail":"Internal server error"}`. |
| 503 | Stockage ou image indisponible. Exemple `{"detail":"Frame unavailable"}`. Réessayer avec délai borné. |

Les 404, 409, 500 et 503 sont déclarés en commun sous `/api/v1`. Leur présence dans OpenAPI ne signifie pas qu’une route de lecture provoque normalement un conflit. Pour ces erreurs, `detail` est une chaîne. Ne pas utiliser sa formulation comme identifiant métier.

## Recette Docker

Le scénario [check_compose_api](../scripts/check_compose_api.py) vérifie les douze chemins GET, compare le document OpenAPI à l’export versionné et contrôle les en-têtes JPEG, les compteurs et la fraîcheur. Voir le [guide de soutenance](backend.md#soutenance-du-backend). Les endpoints sont les mêmes pour la simulation et la vidéo enregistrée. Les accès restent locaux et sans authentification.

## Gestion locale des sources

Toutes les routes ci-dessous existent dans le contrat v1. Le proxy Next.js ajoute X-Management-Key à partir de PARKVISION_MANAGEMENT_KEY. Aucune clé ne doit être fournie par le navigateur. Hôte local obligatoire et origine identique obligatoire en écriture. L’API attend des requêtes serveur sans Origin pour les POST de gestion, JSON strict avec longueur connue, maximum 2 Mio. La prévisualisation vidéo conserve son contrat multipart distinct.

| Méthode et chemin | Usage |
| --- | --- |
| POST /api/v1/analyze/video/preview | Champ video, retourne upload_id et première image |
| POST /api/v1/sources/test | kind et un seul de upload_id, camera_url ou existing. Retourne ticket, dimensions, first_frame |
| POST /api/v1/sources | camera_id, name, ticket, rois en chaîne JSON, interval de 1 à 20, confirmation_frames de 1 à 3, loop. Inclure revision pour modifier |
| GET /api/v1/sources | Paramètres autorisés, active, phase, busy, active_video_job, network_enabled |
| POST /api/v1/sources/{camera_id}/{action} | Corps {}, start, stop ou restart. HTTP 202 indique une demande acceptée |
| GET /api/v1/cameras/{id}/status | Heartbeat, erreur, dernière observation et état caméra |

Le ticket expire après 30 minutes et est consommé après sauvegarde. Une configuration active doit être arrêtée avant modification. Réserver un nouvel identifiant pour changer de type. En cas de 403 vérifier la clé et la destination autorisée, de 409 vérifier la concurrence, la révision ou l’expiration, de 422 contrôler format, géométrie et résolution. Un 503 peut indiquer le mode léger. Le statut de la caméra confirme le résultat du démarrage. Les pipelines gérés portent le suffixe replay, phone ou ip suivi de -t1, -t2 ou -t3. Leurs JPEG ont X-Frame-Synthetic=false, ce qui inclut aussi les relectures.
