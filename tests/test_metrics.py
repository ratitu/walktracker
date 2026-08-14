import math

from tracker import metrics


def test_haversine_known_distance():
    # Roughly the distance between two points 1 degree of longitude apart at the equator
    d = metrics.haversine_m(0.0, 0.0, 0.0, 1.0)
    assert abs(d - 111195.0) < 500.0


def test_track_length_accumulates():
    points = [(0.0, 0.0), (0.0, 0.001), (0.0, 0.002)]
    expected = metrics.haversine_m(0.0, 0.0, 0.0, 0.001) * 2
    assert abs(metrics.track_length_m(points) - expected) < 1e-6


def test_elevation_gain_and_loss():
    assert metrics.elevation_gain_and_loss([100.0, 120.0, 110.0, 130.0]) == (40.0, 10.0)
    assert metrics.elevation_gain_and_loss([0.0, 0.0]) == (0.0, 0.0)


def test_compute_metrics_speeds():
    points = [(0.0, 0.0), (0.0, 0.001), (0.0, 0.002)]
    ts = [0.0, 60.0, 120.0]
    meta = metrics.compute_metrics(points, timestamps=ts)
    assert meta["points"] == 3
    assert meta["duration_s"] == 120.0
    assert meta["moving_time_s"] == 120.0
    assert meta["distance_m"] > 0
    assert abs(meta["avg_speed_mps"] * 120.0 - meta["distance_m"]) < 1e-6


def test_compute_metrics_excludes_pause_gap():
    points = [(0.0, 0.0), (0.0, 0.001), (0.0, 0.002)]
    ts = [0.0, 600.0, 660.0]
    meta = metrics.compute_metrics(points, timestamps=ts)
    assert meta["duration_s"] == 660.0
    assert meta["moving_time_s"] == 60.0


def test_difficulty_labels():
    assert metrics.difficulty_label(5000.0, 50.0)[0] == "Easy"
    assert metrics.difficulty_label(8000.0, 200.0)[0] == "Moderate"
    assert metrics.difficulty_label(16000.0, 1000.0)[0] == "Heavy"


def test_difficulty_monotonic():
    scores = [metrics.difficulty_score(d, g) for d, g in [(1000, 0), (5000, 100), (10000, 800)]]
    assert scores == sorted(scores)
