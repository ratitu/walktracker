import json
import os
import sqlite3
import threading
from contextlib import contextmanager

DEFAULT_DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "walktracker.db")

_SCRATCH_LOCK = threading.Lock()

_SCHEMA = """
CREATE TABLE IF NOT EXISTS trips (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'live',
    started_at REAL,
    ended_at REAL,
    duration_s REAL NOT NULL DEFAULT 0,
    moving_time_s REAL NOT NULL DEFAULT 0,
    distance_m REAL NOT NULL DEFAULT 0,
    elevation_gain_m REAL NOT NULL DEFAULT 0,
    elevation_loss_m REAL NOT NULL DEFAULT 0,
    min_elevation_m REAL,
    max_elevation_m REAL,
    avg_speed_mps REAL NOT NULL DEFAULT 0,
    max_speed_mps REAL NOT NULL DEFAULT 0,
    difficulty TEXT NOT NULL DEFAULT 'Easy',
    difficulty_score REAL NOT NULL DEFAULT 0,
    points_json TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

DEFAULT_SETTINGS = {
    "unit": "km",
    "difficulty_moderate": 50.0,
    "difficulty_heavy": 100.0,
    "elevation_source": "gps",
}


def _coerce(value, default):
    if isinstance(default, bool):
        return value == "1" or value.lower() == "true"
    if isinstance(default, int):
        return int(value)
    if isinstance(default, float):
        return float(value)
    return value


class _SQLiteStore:
    def ensure_db(self, db_path=None):
        db_path = DEFAULT_DB_PATH if db_path is None else db_path
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        with sqlite3.connect(db_path) as conn:
            conn.executescript(_SCHEMA)
        return db_path

    @contextmanager
    def connect(self, db_path=None):
        self.ensure_db(db_path)
        conn = sqlite3.connect(DEFAULT_DB_PATH if db_path is None else db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def add_trip(self, trip, points, db_path=None):
        with self.connect(db_path) as conn:
            cur = conn.execute(
                """
                INSERT INTO trips (
                    name, source, started_at, ended_at, duration_s, moving_time_s,
                    distance_m, elevation_gain_m, elevation_loss_m, min_elevation_m,
                    max_elevation_m, avg_speed_mps, max_speed_mps, difficulty,
                    difficulty_score, points_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    trip["name"],
                    trip["source"],
                    trip.get("started_at"),
                    trip.get("ended_at"),
                    trip.get("duration_s", 0),
                    trip.get("moving_time_s", 0),
                    trip.get("distance_m", 0),
                    trip.get("elevation_gain_m", 0),
                    trip.get("elevation_loss_m", 0),
                    trip.get("min_elevation_m"),
                    trip.get("max_elevation_m"),
                    trip.get("avg_speed_mps", 0),
                    trip.get("max_speed_mps", 0),
                    trip.get("difficulty", "Easy"),
                    trip.get("difficulty_score", 0),
                    json.dumps(points),
                ),
            )
            return cur.lastrowid

    def list_trips(self, db_path=None):
        with self.connect(db_path) as conn:
            rows = conn.execute("SELECT * FROM trips ORDER BY started_at DESC").fetchall()
        return [dict(r) for r in rows]

    def get_trip(self, trip_id, db_path=None):
        with self.connect(db_path) as conn:
            row = conn.execute("SELECT * FROM trips WHERE id = ?", (trip_id,)).fetchone()
        if row is None:
            return None
        trip = dict(row)
        trip["points"] = json.loads(trip.pop("points_json") or "[]")
        return trip

    def delete_trip(self, trip_id, db_path=None):
        with self.connect(db_path) as conn:
            conn.execute("DELETE FROM trips WHERE id = ?", (trip_id,))

    def update_trip_metrics(self, trip_id, meta, difficulty, score, points, db_path=None):
        with self.connect(db_path) as conn:
            conn.execute(
                """
                UPDATE trips SET
                    duration_s = ?, moving_time_s = ?, distance_m = ?,
                    elevation_gain_m = ?, elevation_loss_m = ?, min_elevation_m = ?,
                    max_elevation_m = ?, avg_speed_mps = ?, max_speed_mps = ?,
                    difficulty = ?, difficulty_score = ?, points_json = ?
                WHERE id = ?
                """,
                (
                    meta.get("duration_s", 0),
                    meta.get("moving_time_s", 0),
                    meta.get("distance_m", 0),
                    meta.get("elevation_gain_m", 0),
                    meta.get("elevation_loss_m", 0),
                    meta.get("min_elevation_m"),
                    meta.get("max_elevation_m"),
                    meta.get("avg_speed_mps", 0),
                    meta.get("max_speed_mps", 0),
                    difficulty,
                    score,
                    json.dumps(points),
                    trip_id,
                ),
            )

    def get_setting(self, key, default=None, db_path=None):
        with self.connect(db_path) as conn:
            row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        if row is None:
            return default
        return _coerce(row["value"], default)

    def set_setting(self, key, value, db_path=None):
        with self.connect(db_path) as conn:
            conn.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, str(value)),
            )

    def load_settings(self, db_path=None):
        settings = dict(DEFAULT_SETTINGS)
        with self.connect(db_path) as conn:
            rows = conn.execute("SELECT key, value FROM settings").fetchall()
        for r in rows:
            key, value = r["key"], r["value"]
            default = DEFAULT_SETTINGS.get(key)
            if default is None:
                continue
            settings[key] = _coerce(value, default)
        return settings

    def save_settings(self, settings, db_path=None):
        for key, value in settings.items():
            self.set_setting(key, value, db_path=db_path)


class _SupabaseStore:
    def __init__(self):
        self._client = None

    def _sb(self):
        if self._client is None:
            url = _config("SUPABASE_URL")
            key = _config("SUPABASE_ANON_KEY")
            if not url or not key:
                raise RuntimeError(
                    "WALKTRACKER_DB=supabase requires SUPABASE_URL and SUPABASE_ANON_KEY "
                    "(set them as environment variables or Streamlit secrets)."
                )
            from supabase import create_client

            self._client = create_client(url, key)
        return self._client

    def ensure_db(self, db_path=None):
        try:
            self._sb().table("settings").select("key").limit(1).execute()
        except Exception as exc:
            raise RuntimeError(
                "Supabase storage is unreachable or the schema is missing. "
                "Create the tables by running scripts/schema.sql in the Supabase SQL editor."
            ) from exc
        return None

    @contextmanager
    def connect(self, db_path=None):
        raise NotImplementedError("connect() is SQLite-only; use the db.* helpers instead.")

    def add_trip(self, trip, points, db_path=None):
        res = self._sb().table("trips").insert({**trip, "points": points}).execute()
        return res.data[0]["id"]

    def list_trips(self, db_path=None):
        res = (
            self._sb()
            .table("trips")
            .select("*")
            .order("started_at", desc=True, nullsfirst=False)
            .execute()
        )
        return [dict(r) for r in res.data]

    def get_trip(self, trip_id, db_path=None):
        res = (
            self._sb()
            .table("trips")
            .select("*")
            .eq("id", trip_id)
            .limit(1)
            .execute()
        )
        if not res.data:
            return None
        trip = dict(res.data[0])
        points = trip.get("points")
        if isinstance(points, str):
            points = json.loads(points or "[]")
        trip["points"] = points or []
        return trip

    def delete_trip(self, trip_id, db_path=None):
        self._sb().table("trips").delete().eq("id", trip_id).execute()

    def update_trip_metrics(self, trip_id, meta, difficulty, score, points, db_path=None):
        payload = {
            "duration_s": meta.get("duration_s", 0),
            "moving_time_s": meta.get("moving_time_s", 0),
            "distance_m": meta.get("distance_m", 0),
            "elevation_gain_m": meta.get("elevation_gain_m", 0),
            "elevation_loss_m": meta.get("elevation_loss_m", 0),
            "min_elevation_m": meta.get("min_elevation_m"),
            "max_elevation_m": meta.get("max_elevation_m"),
            "avg_speed_mps": meta.get("avg_speed_mps", 0),
            "max_speed_mps": meta.get("max_speed_mps", 0),
            "difficulty": difficulty,
            "difficulty_score": score,
            "points": points,
        }
        self._sb().table("trips").update(payload).eq("id", trip_id).execute()

    def get_setting(self, key, default=None, db_path=None):
        res = (
            self._sb()
            .table("settings")
            .select("value")
            .eq("key", key)
            .limit(1)
            .execute()
        )
        if not res.data:
            return default
        return _coerce(res.data[0]["value"], default)

    def set_setting(self, key, value, db_path=None):
        self._sb().table("settings").upsert(
            {"key": key, "value": str(value)}, on_conflict="key"
        ).execute()

    def load_settings(self, db_path=None):
        settings = dict(DEFAULT_SETTINGS)
        res = self._sb().table("settings").select("key", "value").execute()
        for r in res.data:
            key, value = r["key"], r["value"]
            default = DEFAULT_SETTINGS.get(key)
            if default is None:
                continue
            settings[key] = _coerce(value, default)
        return settings

    def save_settings(self, settings, db_path=None):
        for key, value in settings.items():
            self.set_setting(key, value, db_path=db_path)


def _config(key):
    value = os.environ.get(key)
    if value:
        return value
    try:
        import streamlit as st

        return st.secrets.get(key, None)
    except Exception:
        return None


def _backend():
    return os.environ.get("WALKTRACKER_DB", "local").strip().lower()


def _store():
    if _backend() == "supabase":
        return _SupabaseStore()
    return _SQLiteStore()


def ensure_db(db_path=None):
    return _store().ensure_db(db_path)


@contextmanager
def connect(db_path=None):
    with _store().connect(db_path) as conn:
        yield conn


def add_trip(trip, points, db_path=None):
    return _store().add_trip(trip, points, db_path)


def list_trips(db_path=None):
    return _store().list_trips(db_path)


def get_trip(trip_id, db_path=None):
    return _store().get_trip(trip_id, db_path)


def delete_trip(trip_id, db_path=None):
    return _store().delete_trip(trip_id, db_path)


def update_trip_metrics(trip_id, meta, difficulty, score, points, db_path=None):
    return _store().update_trip_metrics(trip_id, meta, difficulty, score, points, db_path)


def get_setting(key, default=None, db_path=None):
    return _store().get_setting(key, default, db_path)


def set_setting(key, value, db_path=None):
    return _store().set_setting(key, value, db_path)


def load_settings(db_path=None):
    return _store().load_settings(db_path)


def save_settings(settings, db_path=None):
    return _store().save_settings(settings, db_path)
