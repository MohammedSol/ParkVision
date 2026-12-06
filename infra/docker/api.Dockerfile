FROM python:3.11-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.13.9 /uv /usr/local/bin/uv
ENV UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy
WORKDIR /app
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --locked --no-dev --no-install-project
COPY src ./src
COPY apps/api ./apps/api
RUN uv sync --locked --no-dev --no-editable

FROM python:3.11-slim
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1
WORKDIR /app
RUN groupadd --system parkvision && useradd --system --gid parkvision parkvision
COPY --from=build /app/.venv /app/.venv
USER parkvision
EXPOSE 8000
CMD ["uvicorn", "parkvision_api.main:app", "--host", "0.0.0.0", "--port", "8000"]
