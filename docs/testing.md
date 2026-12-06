# Stratégie de test

Les tests unitaires vérifient la configuration. Les tests d’intégration exécutent le cycle de vie FastAPI et envoient des requêtes via le transport ASGI de HTTPX pour vérifier le contrat JSON et CORS. Une vérification d’import couvre les paquets installés. Aucun matériel ou média externe n’est requis pour ces tests.

```powershell
uv sync --locked
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked pytest -q
npm.cmd --prefix apps/web ci
npm.cmd --prefix apps/web run lint
npm.cmd --prefix apps/web run typecheck
npm.cmd --prefix apps/web run build
```

Sur Linux, utiliser `npm` ou `make check`. Vérifier l’accueil avec les deux services actifs via `uv run --locked python scripts/smoke_test.py`. Arrêter uniquement l’API, actualiser le web et vérifier le message « Backend indisponible ». Relancer l’API et confirmer le retour au statut connecté. Vérifier Swagger sur `http://127.0.0.1:8000/docs`.

Sur Docker, vérifier `docker compose config --quiet`, puis `docker compose up --build --wait`, `docker compose ps` et le même test HTTP. Les vérifications avec caméra, flux IP Webcam, modèles et GPU relèvent des sprints concernés.
