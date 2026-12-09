import re

import pytest

from vault import create_app
from vault.store import MemoryStore


@pytest.fixture
def store():
    return MemoryStore()


@pytest.fixture
def app(store, monkeypatch):
    monkeypatch.delenv("STORAGE_TABLE_ENDPOINT", raising=False)
    monkeypatch.delenv("APPLICATIONINSIGHTS_CONNECTION_STRING", raising=False)
    return create_app(config={"TESTING": True, "SECRET_KEY": "test-secret"}, store=store)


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
