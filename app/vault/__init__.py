"""The Vault: a story game that teaches high schoolers the basics of cloud computing."""

from __future__ import annotations

import logging
import os
import secrets
import time

import flask
from flask import g, request

from .content import load_glossary, load_missions
from .jargon import JargonBuster
from .logging_setup import configure_logging
from .security import apply_security_headers, csrf_token, verify_csrf
from .store import ProgressStore, create_store

log = logging.getLogger("vault")


def _setup_azure_monitor() -> None:
    """Send requests, errors and logs to Application Insights when running in Azure."""
    if not os.environ.get("APPLICATIONINSIGHTS_CONNECTION_STRING"):
        return
    from azure.monitor.opentelemetry import configure_azure_monitor

    # Must run before the Flask app object is created so requests get traced.
    configure_azure_monitor(logger_name="vault")


def create_app(config: dict | None = None, store: ProgressStore | None = None) -> flask.Flask:
    configure_logging(os.environ.get("LOG_LEVEL", "INFO"))
    _setup_azure_monitor()

    app = flask.Flask(__name__)
    app.config.update(
        SECRET_KEY=os.environ.get("FLASK_SECRET_KEY"),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("APP_ENV") == "production",
        MAX_CONTENT_LENGTH=16 * 1024,  # forms here are tiny; reject anything big
        APP_VERSION=os.environ.get("APP_VERSION", "dev"),
    )
    if config:
        app.config.update(config)

    if not app.config["SECRET_KEY"]:
        if os.environ.get("APP_ENV") == "production":
            raise RuntimeError("FLASK_SECRET_KEY must be set in production")
        # Local dev only: a random key means sessions reset when the app restarts.
        app.config["SECRET_KEY"] = secrets.token_hex(32)
        log.warning("FLASK_SECRET_KEY not set: using a temporary development key")

    app.extensions["store"] = store or create_store(
        endpoint=os.environ.get("STORAGE_TABLE_ENDPOINT"),
        client_id=os.environ.get("AZURE_CLIENT_ID"),
    )
    buster = JargonBuster(load_glossary())
    app.extensions["jargon"] = buster
    load_missions()  # fail fast at startup if the content files are broken

    @app.template_filter("jb")
    def jargon_filter(text: str):
        return buster.highlight(text, g.setdefault("jargon_seen", []))

    @app.context_processor
    def inject_helpers():
        def jargon_cards():
            return [buster.terms[t] for t in g.get("jargon_seen", [])]

        return {"csrf_token": csrf_token, "jargon_cards": jargon_cards}

    @app.before_request
    def before():
        g.start = time.perf_counter()
        verify_csrf()

    @app.after_request
    def after(response):
        apply_security_headers(response)
        if request.path.startswith("/static/"):
            return response
        log.info(
            "request",
            extra={
                "method": request.method,
                "path": request.path,
                "route": request.url_rule.rule if request.url_rule else None,
                "status": response.status_code,
                "duration_ms": round((time.perf_counter() - g.get("start", time.perf_counter())) * 1000, 1),
            },
        )
        return response

    from .routes import bp

    app.register_blueprint(bp)
    log.info("The Vault started", extra={"version": app.config["APP_VERSION"]})
    return app
