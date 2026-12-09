"""Anonymous usage events that power the analytics dashboard.

Each event is one row in the Azure Table "events": the date is the
PartitionKey, so reading "the last 30 days" only touches 30 partitions.
Events never contain nicknames, sandbox usernames or photos: only a random
player ID and what happened.
"""

from __future__ import annotations

import logging
import threading
import time
import uuid
from datetime import UTC, datetime, timedelta

log = logging.getLogger(__name__)

EVENTS_TABLE = "events"


def _day(dt: datetime) -> str:
    return dt.strftime("%Y%m%d")


class MemoryEventStore:
    def __init__(self) -> None:
        self._rows: list[dict] = []
        self._lock = threading.Lock()

    def record(self, event_type: str, **props) -> None:
        now = datetime.now(UTC)
        with self._lock:
            self._rows.append({"type": event_type, "day": _day(now), "at": now.isoformat(), **props})

    def since(self, days: int) -> list[dict]:
        cutoff = _day(datetime.now(UTC) - timedelta(days=days - 1))
        with self._lock:
            return [r for r in self._rows if r["day"] >= cutoff]


class TableEventStore:
    def __init__(self, endpoint: str, table_client=None) -> None:
        if table_client is None:
            from .azure_clients import table_client as make_table_client

            table_client = make_table_client(endpoint, EVENTS_TABLE)
        self._table = table_client

    def record(self, event_type: str, **props) -> None:
        now = datetime.now(UTC)
        entity = {
            "PartitionKey": _day(now),
            "RowKey": f"{time.time_ns()}-{uuid.uuid4().hex[:6]}",
            "type": event_type,
            "at": now.isoformat(),
            **{k: v for k, v in props.items() if v is not None},
        }
        self._table.create_entity(entity)

    def since(self, days: int) -> list[dict]:
        cutoff = _day(datetime.now(UTC) - timedelta(days=days - 1))
        rows = self._table.query_entities("PartitionKey ge @cutoff", parameters={"cutoff": cutoff})
        return [{**dict(r), "day": r["PartitionKey"]} for r in rows]


class SafeEvents:
    """Wraps a store so a storage hiccup never breaks a student's page: failures are logged instead."""

    def __init__(self, store) -> None:
        self.store = store

    def record(self, event_type: str, **props) -> None:
        try:
            self.store.record(event_type, **props)
        except Exception:  # noqa: BLE001
            log.exception("Could not record analytics event", extra={"event_type": event_type})

    def since(self, days: int) -> list[dict]:
        return self.store.since(days)


def create_events(endpoint: str | None) -> SafeEvents:
    return SafeEvents(TableEventStore(endpoint) if endpoint else MemoryEventStore())
