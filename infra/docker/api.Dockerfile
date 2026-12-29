ARG VISION_BASE=vision-system
FROM ghcr.io/astral-sh/uv:0.13.9 AS uv
FROM python:3.11-slim AS base
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1
WORKDIR /app
RUN groupadd --gid 10001 parkvision && useradd --uid 10001 --gid parkvision parkvision \
    && mkdir -p /var/lib/parkvision/db /var/lib/parkvision/frames \
    && chown parkvision:parkvision /var/lib/parkvision/db /var/lib/parkvision/frames

FROM base AS tools
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy UV_HTTP_TIMEOUT=90 UV_HTTP_RETRIES=3 UV_CONCURRENT_DOWNLOADS=3
COPY pyproject.toml uv.lock .python-version ./
RUN --mount=type=cache,id=parkvision-uv,target=/root/.cache/uv,sharing=locked uv sync --locked --no-dev --no-install-project

FROM tools AS build
COPY src ./src
COPY apps/api ./apps/api
RUN --mount=type=cache,id=parkvision-uv,target=/root/.cache/uv,sharing=locked uv sync --locked --no-dev --no-editable

FROM base AS runtime
COPY --from=build /app/.venv /app/.venv
USER parkvision

FROM runtime AS worker
COPY infra/docker/check_worker.py ./check_worker.py
ENTRYPOINT ["python", "-m", "parkvision.inference.worker"]

FROM tools AS vision-system
RUN sed -i 's|http://deb.debian.org|https://deb.debian.org|g' /etc/apt/sources.list.d/debian.sources \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/* \
    && apt-get -o Acquire::Retries=5 update \
    && apt-get -o Acquire::Retries=5 install -y --no-install-recommends libgl1 libglib2.0-0 libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# An existing trusted ParkVision YOLO image can seed the Linux CPU environment.
FROM ${VISION_BASE} AS cpu-build
USER root
ENTRYPOINT []
WORKDIR /app
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy UV_HTTP_TIMEOUT=90 UV_HTTP_RETRIES=3 UV_CONCURRENT_DOWNLOADS=3 UV_CACHE_DIR=/root/.cache/uv
COPY pyproject.toml uv.lock .python-version ./
RUN --mount=type=cache,id=parkvision-uv,target=/root/.cache/uv,sharing=locked uv sync --locked --no-dev --no-install-project --extra vision --extra cpu --extra video
COPY src ./src
COPY apps/api ./apps/api
RUN --mount=type=cache,id=parkvision-uv,target=/root/.cache/uv,sharing=locked uv sync --locked --no-dev --no-editable --extra vision --extra cpu --extra video --reinstall-package parkvision
COPY configs/models.yaml ./configs/models.yaml
ENV YOLO_OFFLINE=true YOLO_CONFIG_DIR=/tmp/ultralytics MPLCONFIGDIR=/tmp/matplotlib HOME=/tmp
USER parkvision

FROM cpu-build AS yolo
COPY infra/docker/check_worker.py ./check_worker.py
COPY infra/docker/run_recording.py ./run_recording.py
ENTRYPOINT ["python", "run_recording.py"]

FROM cpu-build AS api-vision
COPY alembic.ini ./
COPY migrations ./migrations
COPY scripts/demo_api.py ./scripts/demo_api.py
EXPOSE 8000
CMD ["uvicorn", "parkvision_api.main:app", "--host", "0.0.0.0", "--port", "8000"]

FROM runtime AS api
COPY alembic.ini ./
COPY migrations ./migrations
COPY scripts/demo_api.py ./scripts/demo_api.py
EXPOSE 8000
CMD ["uvicorn", "parkvision_api.main:app", "--host", "0.0.0.0", "--port", "8000"]
