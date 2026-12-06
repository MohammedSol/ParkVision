# Sprint 0 — Infrastructure et fondations

**Responsable** · Mohammed Solimani

**Date des vérifications locales** · 6 décembre 2026

## Livrables

- Paquets installables `smartpark` et `smartpark_api` via uv, profils optionnels vision, CPU, CUDA et entraînement.
- FastAPI avec configuration Pydantic, CORS, journal de démarrage, `GET /`, `GET /health` et documentation OpenAPI.
- Next.js App Router en TypeScript strict avec Tailwind CSS et contrôle de santé côté serveur.
- Images Docker pour l’API et le web, orchestration Compose, CI GitHub Actions Python et frontend, commandes Make et équivalents PowerShell.
- Plan des sprints 0 à 8 et protocole expérimental. Le prochain sprint introduira l’acquisition vidéo.

## Arborescence

```text
.github/workflows/ci.yml
apps/
  api/smartpark_api/      config, application, routes, schémas et services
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
src/smartpark/             paquet Python métier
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

## Résultats locaux

- Installation Python avec `uv sync --locked`, verrou, imports et diagnostic d’environnement vérifiés.
- Ruff lint et format conformes. Pytest a exécuté **5 tests, 5 réussis, 0 échoué** sur configuration, imports, routes de base et CORS.
- Installation npm reproductible, lint, typecheck et build Next.js réussis sous Node 24. Le démarrage de production sous Windows et la requête réelle à FastAPI ont été vérifiés sur les ports alternatifs 13000 et 18000. La route d’accueil est rendue dynamiquement.
- Compose validé, images API et web construites, deux conteneurs sains. Vérification HTTP de Swagger et de `/health`, puis test de communication réelle par `scripts/smoke_test.py`.
- Rendu dans Edge headless vérifié sur l’accueil connecté, sur l’accueil avec l’API arrêtée, puis de nouveau après redémarrage. Le test inspecte le DOM du navigateur.
- La branche initiale est `main`. Les règles d’exclusion ont été contrôlées pour secrets, dépendances, médias, poids et SQLite. Les deux verrous figurent parmi les fichiers à versionner. Le contrôle de motifs n’a détecté aucune clé privée ni jeton GitHub ou AWS dans les fichiers du projet.
- npm signale la dépréciation d’ESLint 9. Cette version respecte les dépendances homologues des plugins utilisés par la configuration Next.js.
- Le lancement direct du serveur standalone sous Windows a révélé un module Next.js absent de l’artefact. Le build local utilise le mode standard avec `next start`. Le build Linux de l’image utilise la sortie standalone.

## Publication et relais

Git est prêt pour le premier commit manuel. Configurer `origin` avec l’URL du dépôt GitHub, effectuer la revue, publier `main` et vérifier les deux jobs sur le commit exact. La CI distante reste à exécuter. Publier `sprint-00-ok` après revue et CI verte.

Ahmed pourra synchroniser `main` avec `git pull --ff-only origin main` après le tag, exécuter `uv sync --locked` et le diagnostic d’environnement, puis utiliser l’extra `vision` pour commencer le Sprint 1. Le contrat de ce sprint figure dans [Plan.md](../../Plan.md).
