# Sprint 0 — Infrastructure et fondations

**Responsable** · Mohammed Solimani

**Date des vérifications locales** · 6 décembre 2026

**Projet** · ParkVision — Real-Time Parking Occupancy Detection & Analytics

## Livrables

- Paquets installables `parkvision` et `parkvision_api` via uv, profils optionnels vision, CPU, CUDA et entraînement.
- FastAPI avec configuration Pydantic, CORS, journal de démarrage, `GET /`, `GET /health` et documentation OpenAPI. Le service s’identifie comme `parkvision-api` dans les réponses. Le contrôle de santé Next.js vérifie cet identifiant.
- Next.js App Router en TypeScript strict avec Tailwind CSS et contrôle de santé côté serveur.
- Images Docker pour l’API et le web, orchestration Compose, CI GitHub Actions Python et frontend, commandes Make et équivalents PowerShell.
- Plan des sprints 0 à 8 et protocole expérimental. Le prochain sprint introduira l’acquisition vidéo.

## Arborescence

```text
.github/workflows/ci.yml
apps/
  api/parkvision_api/      config, application, routes, schémas et services
  web/                    package-lock.json, configuration, public, src
    src/                  app, components, lib, types
configs/                  exemples caméra, ROI, application et modèles
data/                     règles de stockage, samples
docs/                     architecture, datasets, développement, tests, rapports
experiments/               règles de suivi MLflow
infra/docker/              api.Dockerfile et web.Dockerfile
models/                    règles de gestion des poids
notebooks/                 espace d’exploration
scripts/                   check_environment.py et smoke_test.py
src/parkvision/             paquet Python métier
tests/                     unit, integration, smoke, fixtures
docker-compose.yml
Makefile
Plan.md
pyproject.toml
README.md
uv.lock
```

Les fichiers cachés à la racine définissent des exemples de variables, les versions d’outils et les exclusions Git et Docker.

## Environnement

| Composant | Version |
| --- | --- |
| Git | 2.56.1.windows.1 |
| Python et uv | 3.11.9 et 0.13.9 |
| Node.js et npm | Node 24.23.0 pour le projet et npm 11.20.0. Node 26.13.1 est installé sur le poste. |
| FastAPI, Uvicorn | 0.165.2, 0.55.0 |
| Pydantic, Pydantic Settings | 2.14.4, 2.16.4 |
| SQLAlchemy, Alembic | 2.1.10, 1.20.1 |
| HTTPX, Pytest, Ruff | 0.29.0, 9.2.0, 0.17.6 |
| Next.js, React, TypeScript | 16.5.0, 19.3.1, 5.9.3 |
| Tailwind CSS, ESLint | 4.3.5, 9.39.5 |
| Docker CLI, Compose | 29.9.3, 5.7.0 |

Le pilote NVIDIA 610.91 expose une RTX 4050 Laptop et une compatibilité CUDA annoncée de 13.3. Le profil CUDA 12.8 a été résolu dans le verrou. PyTorch et OpenCV restent optionnels et leurs exécutions sont prévues aux sprints concernés.

## Vérifications d’implémentation

- Installation Python avec `uv sync --locked`, verrou, imports et diagnostic d’environnement vérifiés.
- Ruff lint et format conformes. Pytest a exécuté **5 tests, 5 réussis, 0 échoué** sur configuration, imports, routes de base et CORS.
- Installation npm reproductible, lint, typecheck et build Next.js réussis sous Node 24. Le démarrage de production sous Windows et la requête réelle à FastAPI ont été vérifiés sur les ports alternatifs 13000 et 18000. La route d’accueil est rendue dynamiquement.
- Compose validé, images API et web construites, deux conteneurs sains. Vérification HTTP de Swagger et de `/health`, puis test de communication réelle par `scripts/smoke_test.py`.
- Rendu dans Edge headless vérifié sur l’accueil connecté, sur l’accueil avec l’API arrêtée, puis de nouveau après redémarrage. Le test inspecte le DOM du navigateur.
- La branche initiale est `main`. Les règles d’exclusion ont été contrôlées pour secrets, dépendances, médias, poids et SQLite. Les deux verrous figurent parmi les fichiers à versionner. Le contrôle de motifs n’a détecté aucune clé privée ni jeton GitHub ou AWS dans les fichiers du projet.
- npm signale la dépréciation d’ESLint 9. Cette version respecte les dépendances homologues des plugins utilisés par la configuration Next.js.
- Le lancement direct du serveur standalone sous Windows a révélé un module Next.js absent de l’artefact. Le build local utilise le mode standard avec `next start`. Le build Linux de l’image utilise la sortie standalone.

## Audit de clôture

- Le titre officiel figure sur l’accueil, dans les métadonnées Next.js et OpenAPI ainsi que dans le README et le plan. Le renommage des paquets `parkvision` et `parkvision_api` a été appliqué aux sources, aux imports, au packaging, aux commandes Uvicorn et à l’image Docker. La recherche dans les fichiers versionnables et leurs chemins n’a trouvé aucune référence résiduelle à l’ancienne identité.
- Python 3.11.9 et uv 0.13.9 · `uv sync --locked`, `uv lock --check`, diagnostic d’import, Ruff lint et Ruff format réussis. Pytest · **5 réussis, 0 échoué**. Le verrou existant correspond au projet renommé.
- Node 24.23.0 et npm 11.20.0 · `npm ci`, ESLint, TypeScript et build Next.js de production réussis. L’avertissement de dépréciation d’ESLint 9 reste visible à l’installation.
- Compose · validation de la configuration, reconstruction des deux images et démarrage avec les deux services `healthy`. Le smoke test a validé le titre, l’identifiant `parkvision-api`, la version `0.1.0` et la communication web → API. Swagger a répondu HTTP 200. Edge a confirmé les états connecté, indisponible après l’arrêt de l’API, puis connecté après redémarrage.
- Documentation · rendu SVG réussi pour les cinq diagrammes du README et les deux diagrammes d’architecture avec Mermaid CLI 12.2.0. Le plan contient les sprints 0 à 8, l’alternance Mohammed, Ahmed et Farah, les tâches, les tests, les critères d’acceptation et le workflow de publication sur `main`.
- Git · `git status`, `git log`, `git remote -v` et `git branch -vv` vérifiés. `git diff --check` réussi. Le tag `sprint-00-ok` est absent localement et sur `origin`.

## Publication et relais

Le commit initial `594f25c` (`safi initialize project infrastructure`) est présent sur `main` et `origin/main`. La tête distante a été vérifiée avec `git ls-remote`. La CI de ce commit a réussi. [Exécution GitHub Actions](https://github.com/MohammedSol/ParkVision/actions/runs/47709013405).

Les corrections de l’audit restent locales et non indexées. Après revue, publier le commit d’audit sur `main`, puis vérifier les jobs Python et frontend sur ce commit exact. Publier `sprint-00-ok` après leur réussite.

Ahmed pourra synchroniser `main` avec `git pull --ff-only origin main` après le tag, exécuter `uv sync --locked` et le diagnostic d’environnement, puis utiliser l’extra `vision` pour commencer le Sprint 1. Le contrat de ce sprint figure dans [Plan.md](../../Plan.md).
