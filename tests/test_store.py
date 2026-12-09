"""Tests for progress storage. The Azure table client is faked, so no cloud account is needed."""

from azure.core.exceptions import ResourceNotFoundError

from vault.store import MemoryStore, Progress, TableStore


class FakeTableClient:
    """Stands in for azure.data.tables.TableClient."""

    def __init__(self):
        self.rows = {}

    def upsert_entity(self, entity):
        self.rows[(entity["PartitionKey"], entity["RowKey"])] = dict(entity)

    def get_entity(self, partition_key, row_key):
        try:
            return self.rows[(partition_key, row_key)]
        except KeyError as err:
            raise ResourceNotFoundError("not found") from err

    def query_entities(self, query_filter, results_per_page=None):
        return iter([])


def test_progress_round_trips_through_a_table_entity():
    p = Progress(player_id="abc", nickname="Sam", completed=[3, 1, 2], ending="study-hall")
    back = Progress.from_entity(p.to_entity())
    assert back.completed == [1, 2, 3]
    assert back.ending == "study-hall"
    assert back.nickname == "Sam"


def test_memory_store_saves_and_loads():
    store = MemoryStore()
    store.save(Progress(player_id="p1", nickname="A", completed=[1]))
    assert store.get("p1").completed == [1]
    assert store.get("missing") is None


def test_table_store_uses_the_table_client():
    fake = FakeTableClient()
    store = TableStore(endpoint="https://unused", table_client=fake)
    store.save(Progress(player_id="p1", nickname="A", completed=[1, 2]))
    assert ("player", "p1") in fake.rows
    assert store.get("p1").completed == [1, 2]
    assert store.get("nope") is None
    assert store.ping() is True


def test_table_store_ping_reports_failure():
    class Broken(FakeTableClient):
        def query_entities(self, *a, **k):
            raise RuntimeError("403 AuthorizationPermissionMismatch")

    assert TableStore(endpoint="https://unused", table_client=Broken()).ping() is False
