"""The Sandbox: upload a real photo to Azure Blob Storage and watch how it's stored and retrieved."""

from __future__ import annotations

import logging
import re
import time
import uuid
from datetime import UTC, datetime

from flask import Blueprint, Response, abort, current_app, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from .images import MAX_UPLOAD_BYTES, ImageRejected, clean_image
from .sandbox_store import RETENTION, Sandbox, Upload, newest_first_key, user_key
from .security import AttemptLimiter

bp = Blueprint("sandbox", __name__, url_prefix="/sandbox")
log = logging.getLogger("vault.sandbox")

USERNAME_RE = re.compile(r"^[A-Za-z0-9_-]{3,20}$")
PIN_RE = re.compile(r"^\d{4}$")
MAX_UPLOADS_PER_USER = 12
pin_limiter = AttemptLimiter(limit=5, window=15 * 60)


def _sandbox() -> Sandbox:
    return current_app.extensions["sandbox"]


def _events():
    return current_app.extensions["events"]


def _signed_in() -> tuple[str, str] | None:
    key, name = session.get("sandbox_key"), session.get("sandbox_name")
    return (key, name) if key and name else None


def _live_uploads(key: str) -> list[Upload]:
    """List a user's photos, tidying away any the 24-hour lifecycle rule has already deleted."""
    sb = _sandbox()
    uploads = sb.meta.list_uploads(key)
    live = []
    for u in uploads:
        if u.expired:
            sb.meta.delete_upload(u)
        else:
            live.append(u)
    return live


def _find_upload(upload_id: str) -> Upload:
    me = _signed_in()
    if not me:
        abort(403)
    upload = next((u for u in _live_uploads(me[0]) if u.upload_id == upload_id), None)
    if upload is None:
        # Same answer whether it doesn't exist or belongs to someone else,
        # so nobody can probe for other people's photo IDs.
        abort(404)
    return upload


def _render(status: int = 200, **ctx):
    sb = _sandbox()
    me = _signed_in()
    uploads = _live_uploads(me[0]) if (me and sb.enabled) else []
    return (
        render_template(
            "sandbox.html",
            sandbox=sb,
            me=me,
            uploads=uploads,
            max_uploads=MAX_UPLOADS_PER_USER,
            retention_hours=int(RETENTION.total_seconds() // 3600),
            welcome=session.pop("sandbox_welcome", None),
            **ctx,
        ),
        status,
    )


@bp.get("/")
def home():
    return _render()


@bp.post("/enter")
def enter():
    sb = _sandbox()
    if not sb.enabled:
        return _render(503)
    username = request.form.get("username", "").strip()
    pin = request.form.get("pin", "").strip()
    if not USERNAME_RE.fullmatch(username):
        return _render(400, error="Usernames are 3-20 letters, numbers, dashes or underscores.")
    if not PIN_RE.fullmatch(pin):
        return _render(400, error="Your PIN must be exactly 4 digits.")

    key = user_key(username)
    if pin_limiter.locked(key):
        return _render(429, error="Too many wrong PINs. Wait 15 minutes and try again.")

    existing = sb.meta.get_user(key)
    if existing is None:
        sb.meta.create_user(key, username, generate_password_hash(pin))
        _events().record("sandbox_user_created")
        welcome = "new"
    elif check_password_hash(existing["pin_hash"], pin):
        pin_limiter.reset(key)
        welcome = "back"
    else:
        pin_limiter.fail(key)
        return _render(401, error="That PIN doesn't match this username. (Or someone else already picked it!)")

    session["sandbox_key"] = key
    session["sandbox_name"] = existing["display_name"] if existing else username
    session["sandbox_welcome"] = welcome
    return redirect(url_for("sandbox.home"))


@bp.post("/leave")
def leave():
    session.pop("sandbox_key", None)
    session.pop("sandbox_name", None)
    return redirect(url_for("sandbox.home"))


@bp.post("/upload")
def upload():
    sb = _sandbox()
    me = _signed_in()
    if not sb.enabled:
        return _render(503)
    if not me:
        return redirect(url_for("sandbox.home"))
    key, name = me
    existing = _live_uploads(key)
    if len(existing) >= MAX_UPLOADS_PER_USER:
        return _render(400, error=f"You've hit the {MAX_UPLOADS_PER_USER}-photo limit. Delete one first.")

    file = request.files.get("photo")
    if not file or not file.filename:
        return _render(400, error="Choose a photo first.")
    received_at = time.perf_counter()
    raw = file.read(MAX_UPLOAD_BYTES + 1)
    original_name = re.sub(r"[^A-Za-z0-9._ -]", "_", file.filename)[:60]

    try:
        img = clean_image(raw)
    except ImageRejected as err:
        _events().record("sandbox_rejected")
        return _render(400, error=str(err))

    duplicate = next((u for u in existing if u.sha256 == img.sha256), None)
    upload_id = uuid.uuid4().hex[:12]
    blob_name = f"{key}/{upload_id}.jpg"
    try:
        stored = sb.blobs.put(
            blob_name,
            img.data,
            img.content_type,
            metadata={"sha256": img.sha256, "uploaded_via": "the-vault-sandbox"},
        )
    except Exception as err:  # noqa: BLE001 - show students a friendly message, log the details
        code = getattr(err, "error_code", None) or type(err).__name__
        log.exception("sandbox_blob_upload_failed", extra={"error_code": str(code)})
        return _render(502, error=f"Azure Blob Storage refused the upload ({code}). The error has been logged.")
    row_key = newest_first_key(upload_id)

    trace = [
        {
            "title": "Your browser sent the photo",
            "body": "The photo travelled to the app over HTTPS, so nobody in between could read it.",
            "facts": [
                ["File name", original_name],
                ["Size received", f"{img.original_size:,} bytes"],
                ["Type your browser claimed", file.mimetype or "unknown"],
            ],
        },
        {
            "title": "The app checked it's really an image",
            "body": "File names can lie, so the app opened the actual pixels. A renamed virus would fail here.",
            "facts": [
                ["Real format detected", img.original_format],
                ["Original size", f"{img.original_width} × {img.original_height} pixels"],
            ],
        },
        {
            "title": "Hidden metadata removed",
            "body": (
                "Phone photos secretly carry extra info called metadata (EXIF): the phone model, the time, "
                "and often the GPS location where it was taken. All of it was deleted before storage."
            ),
            "facts": [
                ["Metadata fields removed", str(len(img.removed_metadata))],
                ["Examples", ", ".join(img.removed_metadata[:6]) or "none found"],
                ["GPS location found", "Yes, and it's gone now" if img.had_location else "No"],
            ],
        },
        {
            "title": "Resized and saved as a clean JPEG",
            "body": "Big photos were shrunk so storage stays cheap and pages load fast.",
            "facts": [
                ["Stored size", f"{img.width} × {img.height} pixels, {len(img.data):,} bytes"],
                ["Processing time", f"{img.ms:.0f} ms"],
            ],
        },
        {
            "title": "Calculated a fingerprint (SHA-256 hash)",
            "body": (
                "A hash is a fingerprint for data: change one pixel and the whole thing changes. It's used to "
                "check the file wasn't damaged and to spot duplicates."
            ),
            "facts": [
                ["SHA-256", img.sha256],
                ["Duplicate?", "Yes, you've uploaded this exact photo before" if duplicate else "No, it's new"],
            ],
        },
        {
            "title": "The app proved who it is",
            "body": (
                "To talk to Blob Storage, the app used its managed identity. Azure gave it a short-lived access "
                "token. No password or storage key exists anywhere."
            ),
            "facts": [
                ["Identity", _mask(sb.identity_client_id) if sb.identity_client_id else "local development"],
                ["Permission it used", "Storage Blob Data Contributor (on this one container only)"],
            ],
        },
        {
            "title": "Saved to Blob Storage",
            "body": (
                "The photo became a blob inside a private storage container. Its name uses a fingerprint of your "
                "username, so your real username never appears in a storage address."
            ),
            "facts": [
                ["Container", sb.blobs.container],
                ["Blob name", blob_name],
                ["Full address", stored.url],
                ["ETag (version stamp)", stored.etag.strip('"')],
                ["Upload time", f"{stored.ms:.0f} ms"],
            ],
        },
        {
            "title": "Wrote a row in the database",
            "body": "A row in Table Storage remembers which photos are yours, so the app can find them next time.",
            "facts": [
                ["Table", "uploads"],
                ["PartitionKey (you)", key],
                ["RowKey (this photo)", row_key],
                ["Auto-delete", f"in {int(RETENTION.total_seconds() // 3600)} hours (data retention rule)"],
            ],
        },
    ]

    record = Upload(
        upload_id=upload_id,
        owner_key=key,
        row_key=row_key,
        blob_name=blob_name,
        original_name=original_name,
        size=len(img.data),
        width=img.width,
        height=img.height,
        sha256=img.sha256,
        created_at=datetime.now(UTC).isoformat(),
        trace=trace,
    )
    try:
        sb.meta.add_upload(record)
    except Exception as err:  # noqa: BLE001
        sb.blobs.delete(blob_name)  # don't leave an orphaned blob behind
        code = getattr(err, "error_code", None) or type(err).__name__
        log.exception("sandbox_metadata_failed", extra={"error_code": str(code)})
        return _render(502, error=f"Saving the photo's details failed ({code}). The error has been logged.")
    total_ms = (time.perf_counter() - received_at) * 1000
    is_ci = name.lower().startswith("ci-smoke")
    if not is_ci:
        _events().record("sandbox_upload", bytes=len(img.data), had_location=img.had_location)
    log.info(
        "sandbox_upload",
        extra={"upload_id": upload_id, "bytes": len(img.data), "ms": round(total_ms, 1), "ci": is_ci},
    )
    return redirect(url_for("sandbox.trace", upload_id=upload_id, new=1))


@bp.get("/uploads/<upload_id>")
def trace(upload_id: str):
    sb = _sandbox()
    if not sb.enabled:
        return _render(503)
    upload = _find_upload(upload_id)
    # Fetch it again right now so the retrieval steps show real, live numbers.
    download = sb.blobs.get(upload.blob_name)
    retrieval = [
        {
            "title": "Your browser asked the app for the photo",
            "body": "The page asks the app, not Blob Storage. The storage address is private, so the app goes for you.",
            "facts": [["Address your browser uses", url_for("sandbox.image", upload_id=upload.upload_id)]],
        },
        {
            "title": "The app checked the photo is yours",
            "body": "That's authorization. You're signed in to the sandbox, and this photo's row is in your partition.",
            "facts": [["Signed in as", session.get("sandbox_name", "")], ["Owner partition", upload.owner_key]],
        },
        {
            "title": "Looked up the row in the database",
            "body": "The row says which blob holds the photo.",
            "facts": [["Found blob name", upload.blob_name]],
        },
        {
            "title": "Downloaded the blob with the managed identity",
            "body": "Same ID badge as before, but now it's reading instead of writing.",
            "facts": [
                ["Download time (just now)", f"{download.ms:.0f} ms" if download else "missing"],
                ["Bytes", f"{len(download.data):,}" if download else "0"],
                ["ETag matches the upload?", "Yes" if download and download.etag == _saved_etag(upload) else "Check"],
            ],
        },
        {
            "title": "Sent it to your browser",
            "body": "With 'private' caching, so shared computers and proxies don't keep a copy.",
            "facts": [["Cache-Control", "private, max-age=300"]],
        },
    ]
    return render_template(
        "sandbox_trace.html",
        upload=upload,
        retrieval=retrieval,
        is_new=request.args.get("new") == "1",
        direct_url=sb.blobs.url_for(upload.blob_name),
        direct_is_real=sb.blobs.url_for(upload.blob_name).startswith("https://"),
        me=_signed_in(),
    )


@bp.get("/image/<upload_id>")
def image(upload_id: str):
    upload = _find_upload(upload_id)
    download = _sandbox().blobs.get(upload.blob_name)
    if download is None:
        abort(404)
    resp = Response(download.data, mimetype="image/jpeg")
    resp.headers["Cache-Control"] = "private, max-age=300"
    resp.headers["Content-Disposition"] = "inline"
    return resp


@bp.post("/uploads/<upload_id>/delete")
def delete(upload_id: str):
    upload = _find_upload(upload_id)
    sb = _sandbox()
    sb.blobs.delete(upload.blob_name)
    sb.meta.delete_upload(upload)
    return redirect(url_for("sandbox.home"))


def _mask(value: str) -> str:
    return f"{value[:8]}…" if value else ""


def _saved_etag(upload: Upload) -> str:
    for step in upload.trace:
        for label, value in step.get("facts", []):
            if label.startswith("ETag"):
                return f'"{value}"' if not value.startswith('"') else value
    return ""
