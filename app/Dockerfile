# The Vault - production container image
FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PORT=8080

WORKDIR /srv

# Install dependencies first so Docker can cache this layer between builds.
COPY requirements.txt .
# Pick up security fixes for the OS packages in the base image.
RUN apt-get update && apt-get upgrade -y --no-install-recommends && rm -rf /var/lib/apt/lists/*
RUN pip install --upgrade pip && pip install -r requirements.txt

COPY vault ./vault
COPY wsgi.py gunicorn.conf.py ./

# Never run as root inside the container.
RUN useradd --create-home --uid 10001 vault
USER 10001

# Build information shown on the "Behind the scenes" page (filled in by the pipeline).
ARG APP_VERSION=dev
ARG BUILD_TIME=""
ARG BUILD_RUN_URL=""
ARG REPO_URL=""
ENV APP_VERSION=${APP_VERSION} \
    BUILD_TIME=${BUILD_TIME} \
    BUILD_RUN_URL=${BUILD_RUN_URL} \
    REPO_URL=${REPO_URL}

EXPOSE 8080
CMD ["gunicorn", "--config", "gunicorn.conf.py", "wsgi:app"]
