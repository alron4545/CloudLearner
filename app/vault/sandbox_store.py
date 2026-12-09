"""Storage for the Sandbox: photos in Blob Storage, everything else in Table Storage.

    Blob Storage   container "sandbox"     the photo bytes (one blob per upload)
    Table Storage  table "sandboxusers"    username -> hashed PIN
    Table Storage  table "uploads"         one row per photo: blob name, size, hash, trace

Both sign in with the app's managed identity. Local development and tests use the
in-memory versions instead.
"""

from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

log = logging.getLogger(__name__)

USERS_TABLE = "sandboxusers"
UPLOADS_TABLE = "uploads"
RETENTION = timedelta(hours=24)  # must match the lifecycle rule in infra/storage.tf


def user_key(username: str) -> str:
    """A fingerprint of the username, used in blob paths so real names never appear in storage URLs."""
    return hashlib.sha256(username.strip().lower().encode()).hexdigest()[:16]


def newest_first_key(upload_id: str) -> str:
    """Table rows sort by RowKey, so count *down* from a big number to list newest first."""
    return f"{10**13 - int(time.time() * 1000):013d}-{upload_id}"


# ---------------------------------------------------------------- blobs


@dataclass
class BlobResult:
    url: str
    etag: str
    ms: float


@dataclass
class BlobDownload:
    data: bytes
    content_type: str
    etag: str
    ms: float


class MemoryBlobStore:
    """Pretend blob storage for local development and tests."""

    account_url = "memory://local"

    def __init__(self, container: str = "sandbox") -> None:
        self.container = container
        self._blobs: dict[str, tuple[bytes, str, str]] = {}
        self._lock = threading.Lock()

    def url_for(self, name: str) -> str:
        return f"{self.account_url}/{self.container}/{name}"

    def put(self, name: str, data: bytes, content_type: str, metadata: dict) -> BlobResult:
        start = time.perf_counter()
        etag = '"0x' + hashlib.md5(data, usedforsecurity=False).hexdigest()[:15].upper() + '"'
        with self._lock:
            self._blobs[name] = (data, content_type, etag)
        return BlobResult(url=self.url_for(name), etag=etag, ms=(time.perf_counter() - start) * 1000)

    def get(self, name: str) -> BlobDownload | None:
        start = time.perf_counter()
        with self._lock:
            item = self._blobs.get(name)
        if not item:
            return None
        data, content_type, etag = item
        return BlobDownload(data=data, content_type=content_type, etag=etag, ms=(time.perf_counter() - start) * 1000)

    def delete(self, name: str) -> None:
        with self._lock:
            self._blobs.pop(name, None)

    def ping(self) -> bool:
        return True


class AzureBlobStore:
    """Real Azure Blob Storage, signed in with the app's managed identity."""

    def __init__(self, account_url: str, container: str, container_client=None) -> None:
        self.account_url = account_url.rstrip("/")
        self.container = container
        if container_client is None:
            from azure.storage.blob import BlobServiceClient

            from .azure_clients import credential

            service = BlobServiceClient(account_url=self.account_url, credential=credential())
            container_client = service.get_container_client(container)
        self._container = container_client

    def url_for(self, name: str) -> str:
        return f"{self.account_url}/{self.container}/{name}"

    def put(self, name: str, data: bytes, content_type: str, metadata: dict) -> BlobResult:
        from azure.storage.blob import ContentSettings

        start = time.perf_counter()
        # BlobClient.upload_blob returns the response headers (including the ETag).
        # (ContainerClient.upload_blob returns a BlobClient instead, which has no ETag.)
        result = self._container.get_blob_client(name).upload_blob(
            data,
            overwrite=False,
            content_settings=ContentSettings(content_type=content_type),
            metadata=metadata,
        )
        return BlobResult(url=self.url_for(name), etag=result.get("etag", ""), ms=(time.perf_counter() - start) * 1000)

    def get(self, name: str) -> BlobDownload | None:
        from azure.core.exceptions import ResourceNotFoundError

        start = time.perf_counter()
        try:
            downloader = self._container.download_blob(name)
            data = downloader.readall()
        except ResourceNotFoundError:
            return None
        props = downloader.properties
        return BlobDownload(
            data=data,
            content_type=props.content_settings.content_type or "application/octet-stream",
            etag=props.etag or "",
            ms=(time.perf_counter() - start) * 1000,
        )

    def delete(self, name: str) -> None:
        from azure.core.exceptions import ResourceNotFoundError

        try:
            self._container.delete_blob(name)
        except ResourceNotFoundError:
            pass

    def ping(self) -> bool:
        """Cheap read that proves the identity's blob role works."""
        try:
            next(iter(self._container.list_blobs(results_per_page=1)), None)
            return True
        except Exception:  # noqa: BLE001
            log.exception("Blob storage readiness check failed")
            return False


# ---------------------------------------------------------------- metadata


@dataclass
class Upload:
    upload_id: str
    owner_key: str
    row_key: str
    blob_name: str
    original_name: str
    size: int
    width: int
    height: int
    sha256: str
    created_at: str
    trace: list = field(default_factory=list)

    @property
    def expires_at(self) -> datetime:
        return datetime.fromisoformat(self.created_at) + RETENTION

    @property
    def expired(self) -> bool:
        return datetime.now(UTC) >= self.expires_at

    def to_entity(self) -> dict:
        return {
            "PartitionKey": self.owner_key,
            "RowKey": self.row_key,
            "upload_id": self.upload_id,
            "blob_name": self.blob_name,
            "original_name": self.original_name,
            "size": self.size,
            "width": self.width,
            "height": self.height,
            "sha256": self.sha256,
            "created_at": self.created_at,
            "trace": json.dumps(self.trace),
        }

    @classmethod
    def from_entity(cls, e: dict) -> Upload:
        return cls(
            upload_id=e["upload_id"],
            owner_key=e["PartitionKey"],
            row_key=e["RowKey"],
            blob_name=e["blob_name"],
            original_name=e.get("original_name", ""),
            size=int(e.get("size", 0)),
            width=int(e.get("width", 0)),
            height=int(e.get("height", 0)),
            sha256=e.get("sha256", ""),
            created_at=e["created_at"],
            trace=json.loads(e.get("trace") or "[]"),
        )


class MemorySandboxStore:
    def __init__(self) -> None:
        self._users: dict[str, dict] = {}
        self._uploads: dict[str, dict[str, dict]] = {}
        self._lock = threading.Lock()

    def get_user(self, key: str) -> dict | None:
        return self._users.get(key)

    def create_user(self, key: str, display_name: str, pin_hash: str) -> None:
        with self._lock:
            self._users[key] = {"display_name": display_name, "pin_hash": pin_hash}

    def add_upload(self, upload: Upload) -> None:
        with self._lock:
            self._uploads.setdefault(upload.owner_key, {})[upload.row_key] = upload.to_entity()

    def list_uploads(self, key: str) -> list[Upload]:
        rows = self._uploads.get(key, {})
        return [Upload.from_entity(rows[k]) for k in sorted(rows)]

    def delete_upload(self, upload: Upload) -> None:
        with self._lock:
            self._uploads.get(upload.owner_key, {}).pop(upload.row_key, None)

    def count_all(self) -> int:
        return sum(len(v) for v in self._uploads.values())


class TableSandboxStore:
    def __init__(self, endpoint: str, users_client=None, uploads_client=None) -> None:
        if users_client is None or uploads_client is None:
            from .azure_clients import table_client

            users_client = table_client(endpoint, USERS_TABLE)
            uploads_client = table_client(endpoint, UPLOADS_TABLE)
        self._users = users_client
        self._uploads = uploads_client

    def get_user(self, key: str) -> dict | None:
        from azure.core.exceptions import ResourceNotFoundError

        try:
            return dict(self._users.get_entity(partition_key="user", row_key=key))
        except ResourceNotFoundError:
            return None

    def create_user(self, key: str, display_name: str, pin_hash: str) -> None:
        self._users.create_entity(
            {"PartitionKey": "user", "RowKey": key, "display_name": display_name, "pin_hash": pin_hash}
        )

    def add_upload(self, upload: Upload) -> None:
        self._uploads.create_entity(upload.to_entity())

    def list_uploads(self, key: str) -> list[Upload]:
        rows = self._uploads.query_entities("PartitionKey eq @pk", parameters={"pk": key})
        return sorted((Upload.from_entity(dict(r)) for r in rows), key=lambda u: u.row_key)

    def delete_upload(self, upload: Upload) -> None:
        from azure.core.exceptions import ResourceNotFoundError

        try:
            self._uploads.delete_entity(partition_key=upload.owner_key, row_key=upload.row_key)
        except ResourceNotFoundError:
            pass


@dataclass
class Sandbox:
    """Everything the sandbox needs, bundled so it's easy to swap in fakes for tests."""

    blobs: object
    meta: object
    identity_client_id: str | None = None
    enabled: bool = True
    disabled_reason: str = ""


def create_sandbox(app_env: str | None, blob_endpoint: str | None, table_endpoint: str | None, container: str):
    import os

    if blob_endpoint and table_endpoint:
        return Sandbox(
            blobs=AzureBlobStore(blob_endpoint, container),
            meta=TableSandboxStore(table_endpoint),
            identity_client_id=os.environ.get("AZURE_CLIENT_ID"),
        )
    if app_env == "production":
        # Never fall back to memory in Azure: with several app copies running,
        # each would have its own memory and photos would "disappear" (Mission 3!).
        log.warning("Sandbox disabled: STORAGE_BLOB_ENDPOINT not set")
        return Sandbox(
            blobs=None,
            meta=None,
            enabled=False,
            disabled_reason="The sandbox's blob storage isn't connected yet. Run terraform apply to create it.",
        )
    return Sandbox(blobs=MemoryBlobStore(container), meta=MemorySandboxStore())
