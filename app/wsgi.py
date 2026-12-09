"""Entry point for gunicorn: `gunicorn wsgi:app`."""

from vault import create_app

app = create_app()
