import os
import tempfile

import pytest

from tracker import charts, db, gpx_io, metrics, service

from tests.fixtures import SAMPLE_GPX_BYTES


@pytest.fixture(autouse=True)
def _isolate_db(monkeypatch):
    test_db = os.path.join(tempfile.mkdtemp(), "walktracker_test.db")
    monkeypatch.setattr(db, "DEFAULT_DB_PATH", test_db)
    yield


def test_parse_gpx_points_and_name():
    points, name = gpx_io.parse_gpx(SAMPLE_GPX_BYTES)
    assert name == "Morning Loop"
    assert len(points) == 5
    assert points[0]["lat"] == 48.8566
    assert points[0]["lon"] == 2.3522
    assert points[0]["alt"] == 35.0
    assert points[0]["ts"] is not None
    assert points[-1]["alt"] == 40.0


def test_summarize_gpx():
    meta, name = gpx_io.summarize_gpx(SAMPLE_GPX_BYTES)
    assert name == "Morning Loop"
    assert meta is not None
    assert meta["points"] == 5
    assert meta["distance_m"] > 0
    assert meta["duration_s"] == 12 * 60
    assert meta["elevation_gain_m"] == 10.0
    assert meta["elevation_loss_m"] == 5.0


def test_gpx_round_trip_build():
    points, name = gpx_io.parse_gpx(SAMPLE_GPX_BYTES)
    gpx = gpx_io.build_gpx(name, points)
    xml = gpx_io.gpx_to_xml(gpx)
    assert "<gpx" in xml
    parsed, parsed_name = gpx_io.parse_gpx(xml.encode("utf-8"))
    assert parsed_name == name
    assert len(parsed) == len(points)


def test_save_imported_gpx_round_trip():
    points, name = gpx_io.parse_gpx(SAMPLE_GPX_BYTES)
    settings = {"unit": "km", "elevation_source": "gps", "difficulty_moderate": 50.0, "difficulty_heavy": 100.0}
    trip_id = service.save_imported_gpx(points, name, settings)

    trip = db.get_trip(trip_id)
    assert trip is not None
    assert trip["name"] == "Morning Loop"
    assert trip["source"] == "gpx"
    assert trip["distance_m"] > 0
    assert trip["duration_s"] == 12 * 60
    assert len(trip["points"]) == 5

    labels, score = metrics.difficulty_label(
        trip["distance_m"], trip["elevation_gain_m"],
        thresholds=service.thresholds_from(settings),
    )
    assert labels in (metrics.DIFFICULTY_EASY, metrics.DIFFICULTY_MODERATE, metrics.DIFFICULTY_HEAVY)
    assert abs(score - trip["difficulty_score"]) < 1e-6


def test_replay_3d_without_elevation_uses_estimate():
    points = [(48.8566, 2.3522), (48.8576, 2.3532), (48.8586, 2.3542)]
    fig = charts.replay_3d(points, None)
    assert len(fig.data) == 1
    assert len(fig.data[0].z) == len(points)
    assert len(fig.frames) > 0

    z = fig.data[0].z
    assert all(v is not None for v in z)


def test_replay_3d_with_elevation_uses_given_values():
    points = [(48.8566, 2.3522), (48.8576, 2.3532), (48.8586, 2.3542)]
    elevs = [10.0, 20.0, 30.0]
    fig = charts.replay_3d(points, elevs)
    assert list(fig.data[0].z) == elevs


def test_save_imported_gpx_without_elevation():
    points, name = gpx_io.parse_gpx(SAMPLE_GPX_BYTES)
    for p in points:
        p["alt"] = None
    settings = {"unit": "km", "elevation_source": "gps", "difficulty_moderate": 50.0, "difficulty_heavy": 100.0}
    trip_id = service.save_imported_gpx(points, name, settings)

    trip = db.get_trip(trip_id)
    assert trip is not None
    assert trip["elevation_gain_m"] == 0.0
    assert trip["elevation_loss_m"] == 0.0
    assert trip["min_elevation_m"] is None
    assert trip["max_elevation_m"] is None
