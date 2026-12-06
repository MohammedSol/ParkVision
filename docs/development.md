# Développement local

Installer Python 3.11, uv et Node.js 24 LTS. Sous Windows, ouvrir PowerShell à la racine du dépôt et utiliser `npm.cmd` si la politique d’exécution empêche le shim PowerShell. Sous Linux ou WSL2, utiliser `npm`. En WSL2, cloner dans le système de fichiers Linux pour limiter le coût des accès aux dépendances.

```powershell
uv sync --locked
npm.cmd --prefix apps/web ci
uv run --locked python scripts/check_environment.py
# Terminal 1
uv run --locked uvicorn parkvision_api.main:app --reload
# Terminal 2
npm.cmd --prefix apps/web run dev
```

Sur Linux, utiliser `make install`, `make api` et `make web` ou remplacer `npm.cmd` par `npm` dans les commandes précédentes. Copier éventuellement `.env.example` vers `.env` à la racine et `apps/web/.env.example` vers `apps/web/.env.local`. `PARKVISION_API_URL` est lu côté serveur uniquement. Compose le définit à `http://api:8000`. Une future requête directe du navigateur utiliserait une URL accessible depuis l’hôte.

Pour lancer le build de production local, exécuter `npm.cmd --prefix apps/web run build`, puis `npm.cmd --prefix apps/web run start`. L’image Docker active la sortie Next.js standalone pendant son build.

## Profils IA optionnels

```sh
uv sync --locked --extra vision
uv sync --locked --extra vision --extra cpu
uv sync --locked --extra vision --extra cpu --extra training
```

Sur Windows ou Linux x86-64, la variante GPU utilise Torch 2.11, Torchvision 0.26 et les roues CUDA 12.8. Vérifier le GPU et le pilote via `nvidia-smi`, puis exécuter les commandes suivantes. Sous WSL2, vérifier la visibilité du GPU depuis la distribution. Les extras `cpu` et `cuda` s’excluent. Les commandes `uv run` suivantes doivent conserver les extras utilisés pour éviter de resynchroniser sur l’environnement de base.

```sh
uv sync --locked --extra vision --extra cuda
uv run --locked --extra vision --extra cuda python scripts/check_environment.py
```

[Correspondances officielles PyTorch et CUDA](https://pytorch.org/get-started/previous-versions/).

## Docker

```sh
docker compose config --quiet
docker compose up --build --wait
docker compose ps
uv run --locked python scripts/smoke_test.py
docker compose down
```

## Travail séquentiel sur main

```sh
git checkout main
git pull --ff-only origin main
git status
```

Chaque responsable effectue les vérifications locales, documente les résultats et organise une revue. Il publie son commit après la revue. Les commits suivent `feat(sprint-00): initialize project infrastructure`, `feat(sprint-01): implement video acquisition`, `fix(sprint-02): correct ROI validation`, `docs(sprint-03): update model integration documentation` ou `test(sprint-04): add classification tests`.

Tags de passage de relais de `sprint-00-ok` à `sprint-08-ok`, après succès de la CI sur le commit exact. `v1.0.0` suit la validation collective. Conserver une seule branche et garder secrets, datasets, poids et bases locales hors Git.
