"""Where player progress is saved.

In Azure, progress lives in Azure Table Storage. The app signs in with its
managed identity (an ID badge from Azure), so no password or storage key exists
anywhere in the code, the container, or GitHub.

Locally and in tests, an in-memory store is used instead.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Protocol

log = logging.getLogger(__name__)

TABLE_NAME = "progress"
PARTITION = "player"


@dataclass
class Progress:
    player_id: str
    nickname: str
    completed: list[int] = field(default_factory=list)
    ending: str | None = None
    created_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())

    def to_entity(self) -> dict:
        return {
            "PartitionKey": PARTITION,
            "RowKey": self.player_id,
            "nickname": self.nickname,
            "completed": ",".join(str(c) for c in sorted(self.completed)),
            "ending": self.ending or "",
            "created_at": self.created_at,
        }

    @classmethod
    def from_entity(cls, entity: dict) -> Progress:
        completed = [int(c) for c in str(entity.get("completed", "")).split(",") if c]
        return cls(
            player_id=entity["RowKey"],
            nickname=entity["nickname"],
            completed=completed,
            ending=entity.get("ending") or None,
            created_at=entity.get("created_at", ""),
        )


class ProgressStore(Protocol):
    def get(self, player_id: str) -> Progress | None: ...
    def save(self, progress: Progress) -> None: ...
    def ping(self) -> bool: ...


class MemoryStore:
    """Keeps progress in memory. Used for local development and tests."""

    def __init__(self) -> None:
        self._data: dict[str, dict] = {}
        self._lock = threading.Lock()

    def get(self, player_id: str) -> Progress | None:
        with self._lock:
            entity = self._data.get(player_id)
        return Progress.from_entity(entity) if entity else None

    def save(self, progress: Progress) -> None:
        with self._lock:
            self._data[progress.player_id] = progress.to_entity()

    def ping(self) -> bool:
        return True


class TableStore:
    """Keeps progress in Azure Table Storage, authenticated with a managed identity."""

    def __init__(self, endpoint: str, client_id: str | None = None, table_client=None) -> None:
        if table_client is None:
            from azure.data.tables import TableServiceClient
            from azure.identity import DefaultAzureCredential

            # AZURE_CLIENT_ID tells the credential which user-assigned managed
            # identity to use. Locally it falls back to your `az login` session.
            credential = DefaultAzureCredential(managed_identity_client_id=client_id)
            service = TableServiceClient(endpoint=endpoint, credential=credential)
            service.create_table_if_not_exists(TABLE_NAME)
            table_client = service.get_table_client(TABLE_NAME)
        self._table = table_client

    def get(self, player_id: str) -> Progress | None:
        from azure.core.exceptions import ResourceNotFoundError

        try:
            entity = self._table.get_entity(partition_key=PARTITION, row_key=player_id)
        except ResourceNotFoundError:
            return None
        return Progress.from_entity(dict(entity))

    def save(self, progress: Progress) -> None:
        self._table.upsert_entity(progress.to_entity())

    def ping(self) -> bool:
        try:
            # Cheap read that proves the identity + network path work.
            next(iter(self._table.query_entities("PartitionKey eq 'healthcheck'", results_per_page=1)), None)
            return True
        except Exception:  # noqa: BLE001 - readiness should report, not crash
            log.exception("Table storage readiness check failed")
            return False


def create_store(endpoint: str | None, client_id: str | None) -> ProgressStore:
    if endpoint:
        log.info("Using Azure Table Storage for progress", extra={"endpoint": endpoint})
        return TableStore(endpoint=endpoint, client_id=client_id)
    log.warning("STORAGE_TABLE_ENDPOINT not set: using in-memory progress store")
    return MemoryStore()
