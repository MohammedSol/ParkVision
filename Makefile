.PHONY: install api web check smoke docker

install:
	uv sync --locked
	npm --prefix apps/web ci

api:
	uv run --locked uvicorn parkvision_api.main:app --reload

web:
	npm --prefix apps/web run dev

check:
	uv run --locked ruff check .
	uv run --locked ruff format --check .
	uv run --locked pytest -q
	npm --prefix apps/web run lint
	npm --prefix apps/web run typecheck
	npm --prefix apps/web run build

smoke:
	uv run --locked python scripts/smoke_test.py

docker:
	docker compose up --build --wait
