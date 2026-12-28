# SQLite et migrations

Le module `src/parkvision/storage` regroupe `database.py` (moteur et sessions), `models.py` (ORM), `repositories.py` (transactions et lectures) et `errors.py`. La migration [0001](../migrations/versions/0001_initial_schema.py) est la référence SQL. Les valeurs temporelles sont converties en UTC avant écriture et relues avec le fuseau UTC. Les dates naïves sont rejetées par le type ORM.

```mermaid
erDiagram
  cameras ||--o{ parking_spaces : configure
  cameras ||--o{ occupancy_snapshots : observe
  cameras ||--o{ occupancy_aggregates : resume
  cameras ||--o| worker_status : supervise
  occupancy_snapshots ||--o{ space_observations : contient
  parking_spaces ||--o{ space_observations : concerne
```

| Table | Identité et relations | Autres colonnes et contraintes |
|---|---|---|
| `cameras` | `id` texte, clé primaire | `name`, `enabled`, `created_at`. Désactivation logique. |
| `parking_spaces` | `id` entier, FK `camera_id`, unicité caméra + `roi_id` et caméra + id | `polygon` JSON, `active`. Une édition conserve l’id interne. |
| `occupancy_snapshots` | `id` entier, FK `camera_id`, index unique caméra + `captured_at`, unicité caméra + id | `occupied_count`, `known_count`, `unknown_count`, `occupancy_ratio` nullable, `pipeline_version`. Vérification des bornes et du ratio. |
| `space_observations` | PK `(snapshot_id, space_id)`. Deux FK composées associent `camera_id` à chacun des deux identifiants | `status` (FREE, OCCUPIED, UNKNOWN), `confidence` de 0 à 1, `evidence`. Index place + snapshot. |
| `occupancy_aggregates` | `id` entier, FK `camera_id`, unicité caméra + `granularity` + `bucket_start` | `hour` ou `day`, `average_occupancy` nullable, `sample_count` positif ou nul. |
| `worker_status` | `camera_id` à la fois PK et FK | `status`, `camera_status`, `last_heartbeat`, `last_frame_at` et `last_error`. Les deux derniers champs sont facultatifs. |
| `alembic_version` | Table technique, `version_num` | Révision attendue `0001`. |

## Écriture et cohérence

1. Le repository accepte chaque capture complète d’une caméra activée avec exactement ses ROI actives. Le contrat calcule les compteurs à partir des états.
2. La clé caméra + instant UTC protège la reprise. Un rejeu identique retrouve l’id. Des données ou un pipeline différents au même instant provoquent un conflit.
3. Une seule transaction écrit le snapshot, les observations, vérifie les compteurs à la relecture puis recalcule l’heure et le jour touchés. Toute erreur annule l’ensemble. Le heartbeat et le JPEG sont publiés séparément.
4. La désactivation conserve les historiques. Les coordonnées des polygones ne sont pas versionnées. Une ancienne observation conserve l’identité de la place, sans historique de ses sommets.
5. SQLite WAL autorise plusieurs lecteurs et un écrivain. Conserver le fichier principal et ses fichiers auxiliaires dans le même répertoire local. Pour sauvegarder une base active, utiliser la sauvegarde SQLite cohérente. Copier le seul fichier principal peut perdre des écritures récentes.

## Mise en service

Sur une base de développement dédiée, depuis la racine et avec la variable `PARKVISION_DATABASE_PATH` explicitement réglée :

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m alembic check
```

L’application ne crée pas les tables au démarrage. Le [guide](backend.md) donne une autre procédure qui migre et peuple automatiquement une base vierge. Pour vérifier la réversibilité, utiliser uniquement le test sur base temporaire de `tests/integration/test_migrations.py`. La descente vers `base` supprime les tables métier.

La reconstruction `ParkingRepository(engine).refresh_aggregates(camera_id)` s’exécute hors GET. Les [calculs Analytics](analytics.md) documentent les fenêtres partielles et la signification du nombre d’échantillons. Aucun archivage ni purge automatique de l’historique n’est appliqué.

## Déploiement Docker du backend

Le volume database contient le répertoire SQLite complet, y compris les fichiers auxiliaires WAL et SHM. Le volume frames est distinct, en lecture seule pour FastAPI. Les services tournent sous UID et GID 10001. Le service init migre avant le démarrage des consommateurs. Les workers peuvent partager la base avec des identifiants de caméra distincts. Un seul producteur par caméra. Le JPEG est publié après la transaction SQLite. Une capture discordante reste inaccessible via HTTP. Les reprises utilisent le même nom de projet Compose et les mêmes volumes. Voir le [guide de soutenance](backend.md#soutenance-du-backend).
