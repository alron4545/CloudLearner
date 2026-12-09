import re

import pytest

from vault import admin, create_app, sandbox
from vault.events import MemoryEventStore, SafeEvents
from vault.sandbox_store import MemoryBlobStore, MemorySandboxStore, Sandbox
from vault.store import MemoryStore

ADMIN_PASSWORD = "correct-horse-battery-staple"


@pytest.fixture
def store():
    return MemoryStore()


@pytest.fixture
def events():
    return SafeEvents(MemoryEventStore())


@pytest.fixture
def sb():
    return Sandbox(blobs=MemoryBlobStore(), meta=MemorySandboxStore(), identity_client_id="11111111-aaaa")


@pytest.fixture(autouse=True)
def reset_limiters():
    for limiter in (sandbox.pin_limiter, admin.ip_limiter, admin.global_limiter):
        limiter._fails.clear()


@pytest.fixture
def app(store, sb, events, monkeypatch):
    monkeypatch.delenv("STORAGE_TABLE_ENDPOINT", raising=False)
    monkeypatch.delenv("STORAGE_BLOB_ENDPOINT", raising=False)
    monkeypatch.delenv("APPLICATIONINSIGHTS_CONNECTION_STRING", raising=False)
    return create_app(
        config={"TESTING": True, "SECRET_KEY": "test-secret", "ADMIN_PASSWORD": ADMIN_PASSWORD},
        store=store,
        sandbox=sb,
        events=events,
    )


@pytest.fixture
def client(app):
    return app.test_client()


def get_csrf(client, path="/"):
    html = client.get(path).get_data(as_text=True)
    match = re.search(r'name="csrf_token" value="([^"]+)"', html)
    assert match, f"no CSRF token found on {path}"
    return match.group(1)


@pytest.fixture
def player(client):
    """A client that has already started the game."""
    token = get_csrf(client)
    resp = client.post("/start", data={"nickname": "TestNinja", "csrf_token": token})
    assert resp.status_code == 302
    return client
