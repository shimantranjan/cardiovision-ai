# syntax=docker/dockerfile:1
FROM python:3.11.15-slim-bookworm AS base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HOME=/var/lib/cardiovision \
    TORCH_HOME=/var/lib/cardiovision/torch
WORKDIR /workspace

COPY requirements.txt requirements-training.txt requirements-docker.txt ./
RUN --mount=type=cache,target=/root/.cache/pip \
    export PIP_CACHE_DIR=/root/.cache/pip \
    && python -m pip install --no-deps --only-binary=:all: --index-url https://download.pytorch.org/whl/cpu \
        --constraint requirements-docker.txt torch torchvision \
    && python -m pip install --only-binary=:all: --constraint requirements-docker.txt --requirement requirements.txt

ARG APP_UID=1000
ARG APP_GID=1000
RUN test "$APP_UID" -gt 0 && test "$APP_GID" -ge 0 \
    && mkdir -p /var/lib/cardiovision /workspace/models /workspace/experiments \
    && chown "$APP_UID:$APP_GID" /var/lib/cardiovision /workspace/models /workspace/experiments \
    && chmod 700 /var/lib/cardiovision
COPY app app
COPY src src
COPY configs configs
COPY scripts scripts

USER ${APP_UID}:${APP_GID}
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=45s --retries=5 \
    CMD python -c 'import json, urllib.request; response=urllib.request.urlopen("http://127.0.0.1:8000/api/v1/health", timeout=3); assert json.load(response)["database_initialized"] is True'
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--timeout-graceful-shutdown", "15"]

FROM base AS research
USER root
RUN --mount=type=cache,target=/root/.cache/pip \
    PIP_CACHE_DIR=/root/.cache/pip python -m pip install --only-binary=:all: \
        --constraint requirements-docker.txt --requirement requirements-training.txt
ENV CARDIOVISION_RESEARCH_ENABLED=1
USER ${APP_UID}:${APP_GID}

FROM base AS runtime
ENV CARDIOVISION_RESEARCH_ENABLED=0
