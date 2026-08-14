import os
import tempfile

import pytest

import tracker.db as db


@pytest.fixture(autouse=True)
def _isolate_db(monkeypatch):
    test_db = os.path.join(tempfile.mkdtemp(), "walktracker_test.db")
    monkeypatch.setattr(db, "DEFAULT_DB_PATH", test_db)
    yield test_db


_TRIP = {
    "name": "Morning Loop",
    "source": "gpx",
    "started_at": 1704621441.0,
    "ended_at": 1704625041.0,
    "duration_s": 3600.0,
    "moving_time_s": 3000.0,
    "distance_m": 5000.0,
    "elevation_gain_m": 120.0,
    "elevation_loss_m": 120.0,
    "min_elevation_m": 50.0,
    "max_elevation_m": 170.0,
    "avg_speed_mps": 1.6,
    "max_speed_mps": 3.2,
    "difficulty": "Moderate",
    "difficulty_score": 55.0,
}

_POINTS = [
    {"lat": 51.0, "lon": 4.0, "alt": 50.0, "ts": 1704621441.0},
    {"lat": 51.1, "lon": 4.1, "alt": 60.0, "ts": 1704621500.0},
]


def _seed_trip(store, db_path=None):
    trip_id = store.add_trip(_TRIP, _POINTS, db_path=db_path)
    return trip_id


class TestLocalStoreContract:
    def test_add_list_get_roundtrip(self):
        store = db._SQLiteStore()
        trip_id = _seed_trip(store)
        trips = store.list_trips()
        assert len(trips) == 1
        assert trips[0]["name"] == "Morning Loop"
        trip = store.get_trip(trip_id)
        assert trip["points"] == _POINTS
        assert "points_json" not in trip

    def test_update_trip_metrics(self):
        store = db._SQLiteStore()
        trip_id = _seed_trip(store)
        store.update_trip_metrics(
            trip_id,
            {"duration_s": 2000.0, "distance_m": 6000.0, "min_elevation_m": 1.0},
            "Heavy",
            120.0,
            [{"lat": 0.0, "lon": 0.0}],
        )
        trip = store.get_trip(trip_id)
        assert trip["distance_m"] == 6000.0
        assert trip["duration_s"] == 2000.0
        assert trip["difficulty"] == "Heavy"
        assert trip["points"] == [{"lat": 0.0, "lon": 0.0}]

    def test_delete_trip(self):
        store = db._SQLiteStore()
        trip_id = _seed_trip(store)
        store.delete_trip(trip_id)
        assert store.list_trips() == []

    def test_get_missing_trip(self):
        store = db._SQLiteStore()
        assert store.get_trip(999) is None

    def test_settings_coercion(self):
        store = db._SQLiteStore()
        assert store.get_setting("missing", default="fallback") == "fallback"
        store.set_setting("unit", "km")
        store.set_setting("difficulty_moderate", 60.0)
        store.set_setting("elevation_source", "open-elevation")
        assert store.get_setting("unit") == "km"
        assert store.get_setting("difficulty_moderate", default=0.0) == 60.0
        assert store.get_setting("elevation_source") == "open-elevation"

    def test_load_save_settings(self):
        store = db._SQLiteStore()
        store.save_settings({"unit": "mi", "difficulty_heavy": 200.0})
        settings = store.load_settings()
        assert settings["unit"] == "mi"
        assert settings["difficulty_heavy"] == 200.0
        assert settings["elevation_source"] == "gps"

    def test_public_api_dispatch_uses_local_by_default(self):
        trip_id = db.add_trip(_TRIP, _POINTS)
        assert db.get_trip(trip_id)["points"] == _POINTS
        db.set_setting("unit", "km")
        assert db.get_setting("unit") == "km"
        assert len(db.list_trips()) == 1


class FakeResponse:
    def __init__(self, data):
        self.data = data


class FakeTable:
    def __init__(self, client, name):
        self.client = client
        self._backing = client.tables[name]
        self._working = list(self._backing)

    def select(self, *cols):
        return self

    def eq(self, key, value):
        self._working[:] = [r for r in self._working if r.get(key) == value]
        return self

    def limit(self, n):
        self._working[:] = self._working[:n]
        return self

    def order(self, column, desc=False, nullsfirst=False):
        def sort_key(r):
            value = r.get(column)
            return value if value is not None else float("-inf")

        self._working[:] = sorted(self._working, key=sort_key, reverse=desc)
        return self

    def insert(self, payload):
        self._insert_payload = payload
        return self

    def update(self, payload):
        self._update_payload = payload
        return self

    def delete(self):
        self._delete = True
        return self

    def upsert(self, payload, on_conflict=None):
        self._upsert_payload = payload
        self._upsert_on_conflict = on_conflict
        return self

    def execute(self):
        if getattr(self, "_delete", False):
            self._backing[:] = [
                r for r in self._backing if not any(r is w for w in self._working)
            ]
            return FakeResponse([])
        if getattr(self, "_insert_payload", None) is not None:
            row = dict(self._insert_payload)
            row["id"] = self.client.next_id
            self.client.next_id += 1
            self._backing.append(row)
            return FakeResponse([row])
        if getattr(self, "_upsert_payload", None) is not None:
            payload = self._upsert_payload
            for row in self._backing:
                if row.get(self._upsert_on_conflict) == payload.get(self._upsert_on_conflict):
                    row.update(payload)
                    return FakeResponse([row])
            row = dict(payload)
            row["id"] = self.client.next_id
            self.client.next_id += 1
            self._backing.append(row)
            return FakeResponse([row])
        if getattr(self, "_update_payload", None) is not None:
            for row in self._working:
                row.update(self._update_payload)
            return FakeResponse(list(self._working))
        return FakeResponse(list(self._working))


class FakeClient:
    def __init__(self):
        self.tables = {"trips": [], "settings": []}
        self.next_id = 1

    def table(self, name):
        return FakeTable(self, name)


@pytest.fixture
def supabase_store():
    store = db._SupabaseStore()
    store._client = FakeClient()
    return store


class TestSupabaseStore:
    def test_add_get_list_roundtrip(self, supabase_store):
        trip_id = supabase_store.add_trip(_TRIP, _POINTS)
        trip = supabase_store.get_trip(trip_id)
        assert trip["points"] == _POINTS
        assert trip["name"] == "Morning Loop"
        assert "points_json" not in trip
        trips = supabase_store.list_trips()
        assert len(trips) == 1

    def test_add_then_second_trip_gets_distinct_ids(self, supabase_store):
        first = supabase_store.add_trip(_TRIP, _POINTS)
        second = supabase_store.add_trip(_TRIP, _POINTS)
        assert first != second
        assert supabase_store.get_trip(first)["id"] == first
        assert supabase_store.get_trip(second)["id"] == second

    def test_get_missing_trip(self, supabase_store):
        assert supabase_store.get_trip(42) is None

    def test_update_trip_metrics(self, supabase_store):
        trip_id = supabase_store.add_trip(_TRIP, _POINTS)
        supabase_store.update_trip_metrics(
            trip_id,
            {"duration_s": 2000.0, "distance_m": 6000.0},
            "Heavy",
            120.0,
            [{"lat": 1.0}],
        )
        trip = supabase_store.get_trip(trip_id)
        assert trip["distance_m"] == 6000.0
        assert trip["difficulty"] == "Heavy"
        assert trip["points"] == [{"lat": 1.0}]

    def test_delete_trip(self, supabase_store):
        trip_id = supabase_store.add_trip(_TRIP, _POINTS)
        supabase_store.delete_trip(trip_id)
        assert supabase_store.list_trips() == []

    def test_settings_coercion(self, supabase_store):
        assert supabase_store.get_setting("missing", default="fallback") == "fallback"
        supabase_store.set_setting("difficulty_moderate", 60.0)
        assert supabase_store.get_setting("difficulty_moderate", default=0.0) == 60.0
        settings = supabase_store.load_settings()
        assert settings["difficulty_moderate"] == 60.0
        assert settings["unit"] == "km"

    def test_ensure_db_raises_clear_error_when_unreachable(self, monkeypatch):
        store = db._SupabaseStore()

        class ExplodingClient:
            def table(self, name):
                raise RuntimeError("connection refused")

        store._client = ExplodingClient()
        with pytest.raises(RuntimeError, match="scripts/schema.sql"):
            store.ensure_db()


def test_config_reads_env_var(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://x.supabase.co")
    assert db._config("SUPABASE_URL") == "https://x.supabase.co"


def test_backend_dispatch_from_env(monkeypatch):
    monkeypatch.delenv("WALKTRACKER_DB", raising=False)
    assert isinstance(db._backend(), str)
    assert db._backend() == "local"
    monkeypatch.setenv("WALKTRACKER_DB", "supabase")
    assert db._backend() == "supabase"
    assert isinstance(db._store(), db._SupabaseStore)
    monkeypatch.setenv("WALKTRACKER_DB", "local")
    assert isinstance(db._store(), db._SQLiteStore)
