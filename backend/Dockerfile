# syntax=docker/dockerfile:1
#
# Production image for the AthleteOS (Zamor) API, the migration step and the jobs scheduler.
# One image, three commands (docker-compose.prod.yml, docs/DEPLOYMENT.md):
#
#   API        (default CMD) uvicorn, UVICORN_WORKERS processes (default 2)
#   migrate    alembic upgrade head
#   jobs       python -m app.jobs.scheduler
#
#   docker build -t zamor-backend backend
#
# No secrets go into this image: configuration comes from the environment at run time
# (env_file in docker-compose.prod.yml), and .dockerignore keeps .env*, local databases, caches
# and tests out of the build context. Dependencies are installed from uv.lock exactly, without
# the dev group.

ARG PYTHON_IMAGE=python:3.12.15-slim-bookworm
ARG UV_IMAGE=ghcr.io/astral-sh/uv:0.12.7

FROM ${UV_IMAGE} AS uv

# ---- build: a virtualenv with the locked runtime dependencies --------------------------------------
FROM ${PYTHON_IMAGE} AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY alembic.ini ./
COPY alembic ./alembic
COPY app ./app
COPY knowledge_base ./knowledge_base
# Bytecode at build time: the runtime filesystem is read-only in docker-compose.prod.yml.
RUN /opt/venv/bin/python -m compileall -q app alembic

# ---- runtime: the venv, the app and the knowledge base; no build tools, no uv -----------------------
FROM ${PYTHON_IMAGE} AS runtime
RUN groupadd --system --gid 10001 zamor \
    && useradd --system --uid 10001 --gid zamor --no-create-home --home-dir /nonexistent \
       --shell /usr/sbin/nologin zamor \
    && mkdir -p /var/lib/zamor/imports \
    && chown zamor:zamor /var/lib/zamor/imports \
    && chmod 700 /var/lib/zamor/imports
WORKDIR /app
COPY --from=build /opt/venv /opt/venv
COPY --from=build /app /app
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_ENV=production \
    IMPORT_TMP_DIR=/var/lib/zamor/imports \
    UVICORN_WORKERS=2
USER zamor
EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=3 \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4)"]

# --no-proxy-headers: the app resolves the client IP itself (app.api.deps.get_client_ip: it
# believes X-Forwarded-For only from TRUSTED_PROXY_IPS and takes the rightmost entry). Letting
# uvicorn rewrite request.client from the same header first would handle it twice.
# --no-access-log: access lines carry paths and query strings; the app logs ids and counts only.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers \"${UVICORN_WORKERS}\" --no-proxy-headers --no-server-header --no-access-log --timeout-graceful-shutdown 30"]
