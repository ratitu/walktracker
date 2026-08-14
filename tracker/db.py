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


def _resolve(db_path):
    return DEFAULT_DB_PATH if db_path is None else db_path


def ensure_db(db_path=None):
    db_path = _resolve(db_path)
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.executescript(_SCHEMA)
    return db_path


@contextmanager
def connect(db_path=None):
    db_path = _resolve(db_path)
    ensure_db(db_path)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def add_trip(trip, points, db_path=None):
    with connect(db_path) as conn:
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


def list_trips(db_path=None):
    with connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM trips ORDER BY started_at DESC"
        ).fetchall()
    return [dict(r) for r in rows]


def get_trip(trip_id, db_path=None):
    with connect(db_path) as conn:
        row = conn.execute("SELECT * FROM trips WHERE id = ?", (trip_id,)).fetchone()
    if row is None:
        return None
    trip = dict(row)
    trip["points"] = json.loads(trip.pop("points_json") or "[]")
    return trip


def delete_trip(trip_id, db_path=None):
    with connect(db_path) as conn:
        conn.execute("DELETE FROM trips WHERE id = ?", (trip_id,))


def update_trip_metrics(trip_id, meta, difficulty, score, points, db_path=None):
    with connect(db_path) as conn:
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


def get_setting(key, default=None, db_path=None):
    with connect(db_path) as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    if row is None:
        return default
    value = row["value"]
    if isinstance(default, bool):
        return value == "1" or value.lower() == "true"
    if isinstance(default, int):
        return int(value)
    if isinstance(default, float):
        return float(value)
    return value


def set_setting(key, value, db_path=None):
    with connect(db_path) as conn:
        conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, str(value)),
        )


DEFAULT_SETTINGS = {
    "unit": "km",
    "difficulty_moderate": 50.0,
    "difficulty_heavy": 100.0,
    "elevation_source": "gps",
}


def load_settings(db_path=None):
    settings = dict(DEFAULT_SETTINGS)
    with connect(db_path) as conn:
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
    for r in rows:
        key, value = r["key"], r["value"]
        default = DEFAULT_SETTINGS.get(key)
        if default is None:
            continue
        if isinstance(default, bool):
            settings[key] = value == "1" or value.lower() == "true"
        elif isinstance(default, int):
            settings[key] = int(value)
        elif isinstance(default, float):
            settings[key] = float(value)
        else:
            settings[key] = value
    return settings


def save_settings(settings, db_path=None):
    for key, value in settings.items():
        set_setting(key, value, db_path=db_path)
