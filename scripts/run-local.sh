#!/usr/bin/env bash
# Run The Vault on your computer at http://localhost:8080 (progress is kept in memory).
set -euo pipefail
cd "$(dirname "$0")/../app"
python3 -m venv .venv
. .venv/bin/activate
pip install -q -r requirements-dev.txt
export FLASK_SECRET_KEY="local-dev-only"
# One worker: the in-memory store isn't shared between processes (Mission 3's lesson!).
export WEB_CONCURRENCY=1
exec gunicorn --config gunicorn.conf.py wsgi:app
