FROM python:3.11-slim AS tools
COPY --from=ghcr.io/astral-sh/uv:0.13.9 /uv /usr/local/bin/uv
ENV UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy
WORKDIR /app
COPY pyproject.toml uv.lock .python-version ./
FROM tools AS build
RUN uv sync --locked --no-dev --no-install-project
COPY src ./src
COPY apps/api ./apps/api
RUN uv sync --locked --no-dev --no-editable

FROM python:3.11-slim AS runtime
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1
WORKDIR /app
RUN groupadd --gid 10001 parkvision && useradd --uid 10001 --gid parkvision parkvision \
    && mkdir -p /var/lib/parkvision/db /var/lib/parkvision/frames \
    && chown parkvision:parkvision /var/lib/parkvision/db /var/lib/parkvision/frames
COPY --from=build /app/.venv /app/.venv
COPY infra/docker/check_worker.py ./check_worker.py
USER parkvision

FROM runtime AS worker
ENTRYPOINT ["python", "-m", "parkvision.inference.worker"]

FROM tools AS cpu-build
COPY src ./src
COPY apps/api ./apps/api
RUN UV_HTTP_TIMEOUT=300 UV_HTTP_RETRIES=5 uv sync --locked --no-dev --no-editable --extra vision --extra cpu

FROM runtime AS yolo
USER root
RUN sed -i 's|http://deb.debian.org|https://deb.debian.org|g' /etc/apt/sources.list.d/debian.sources \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/* \
    && apt-get -o Acquire::Retries=5 update \
    && apt-get -o Acquire::Retries=5 install -y --no-install-recommends libgl1 libglib2.0-0 libgomp1 \
    && rm -rf /var/lib/apt/lists/*
COPY --from=cpu-build /app/.venv /app/.venv
COPY configs/models.yaml ./configs/models.yaml
COPY infra/docker/run_recording.py ./run_recording.py
ENV YOLO_OFFLINE=true YOLO_CONFIG_DIR=/tmp/ultralytics MPLCONFIGDIR=/tmp/matplotlib HOME=/tmp
USER parkvision
ENTRYPOINT ["python", "run_recording.py"]

FROM runtime AS api
COPY alembic.ini ./
COPY migrations ./migrations
COPY scripts/demo_api.py ./scripts/demo_api.py
EXPOSE 8000
CMD ["uvicorn", "parkvision_api.main:app", "--host", "0.0.0.0", "--port", "8000"]
