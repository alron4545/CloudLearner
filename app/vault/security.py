"""Small, dependency-free security helpers: CSRF tokens and response headers."""

from __future__ import annotations

import hmac
import secrets

from flask import abort, request, session

CSRF_SESSION_KEY = "_csrf"
CSRF_FORM_FIELD = "csrf_token"


def csrf_token() -> str:
    """Return this visitor's CSRF token, creating it if needed (used in every form)."""
    token = session.get(CSRF_SESSION_KEY)
    if not token:
        token = secrets.token_urlsafe(32)
        session[CSRF_SESSION_KEY] = token
    return token


def verify_csrf() -> None:
    """Reject POSTs that didn't come from one of our own forms."""
    if request.method != "POST":
        return
    expected = session.get(CSRF_SESSION_KEY)
    sent = request.form.get(CSRF_FORM_FIELD, "")
    if not expected or not hmac.compare_digest(expected, sent):
        abort(400, description="Your form expired. Go back, refresh the page and try again.")


SECURITY_HEADERS = {
    # Only load scripts, styles and images from this site. Blocks injected scripts.
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
        "frame-ancestors 'none'; form-action 'self'; base-uri 'none'; object-src 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Cross-Origin-Opener-Policy": "same-origin",
}


def apply_security_headers(response):
    for header, value in SECURITY_HEADERS.items():
        response.headers.setdefault(header, value)
    if request.is_secure:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
    return response
