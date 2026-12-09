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


# Endpoints that browsers call with navigator.sendBeacon (no form, no token). They
# only ever count anonymous things, so a forged request can't do any harm.
CSRF_EXEMPT_PATHS = {"/api/jargon-open"}


def rotate_csrf_token() -> None:
    """Issue a fresh token after signing in, so an old token can't be reused."""
    session[CSRF_SESSION_KEY] = secrets.token_urlsafe(32)


def verify_csrf() -> None:
    """Reject POSTs that didn't come from one of our own forms."""
    if request.method != "POST" or request.path in CSRF_EXEMPT_PATHS:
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


class AttemptLimiter:
    """Slows down password/PIN guessing: after `limit` failures, lock that key for `window` seconds.

    Kept in memory, so each copy of the app counts separately. That's fine for
    stopping casual guessing; a bigger app would keep the counts in a shared store.
    """

    def __init__(self, limit: int = 5, window: int = 15 * 60) -> None:
        import threading

        self.limit = limit
        self.window = window
        self._fails: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def _recent(self, key: str, now: float) -> list[float]:
        return [t for t in self._fails.get(key, []) if now - t < self.window]

    def locked(self, key: str) -> bool:
        import time

        with self._lock:
            return len(self._recent(key, time.time())) >= self.limit

    def fail(self, key: str) -> None:
        import time

        now = time.time()
        with self._lock:
            self._fails[key] = [*self._recent(key, now), now]

    def reset(self, key: str) -> None:
        with self._lock:
            self._fails.pop(key, None)
