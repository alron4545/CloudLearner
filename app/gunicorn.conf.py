"""Gunicorn settings. Values can be overridden with environment variables."""

import os

bind = f"0.0.0.0:{os.environ.get('PORT', '8080')}"
workers = int(os.environ.get("WEB_CONCURRENCY", "2"))
threads = int(os.environ.get("GUNICORN_THREADS", "4"))
timeout = 30
# Access logs are written by the app itself as structured JSON, so skip gunicorn's.
accesslog = None
errorlog = "-"
forwarded_allow_ips = "*"  # Container Apps' ingress terminates HTTPS in front of us
