import os

import pytest

from tracker import gpx_io, video

from tests.fixtures import SAMPLE_GPX_BYTES

SETTINGS_GPS = {"elevation_source": "gps"}
SETTINGS_OPEN = {"elevation_source": "open-elevation"}


def _sample_data():
    points, name = gpx_io.parse_gpx(SAMPLE_GPX_BYTES)
    latlng = [(p["lat"], p["lon"]) for p in points]
    alts = [p.get("alt") for p in points]
    ts = [p.get("ts") for p in points]
    return latlng, alts, ts, name


def _render(tmp_path, **kwargs):
    latlng, alts, ts, name = _sample_data()
    out = str(tmp_path / "out.mp4")
    return video.create_replay_video(
        latlng,
        alts,
        ts,
        name,
        SETTINGS_GPS,
        out_path=out,
        frames=6,
        grid=8,
        width=320,
        height=180,
        **kwargs,
    )


def test_create_replay_video_with_elevation(tmp_path):
    import cv2

    out = _render(tmp_path)
    assert os.path.exists(out)
    assert os.path.getsize(out) > 0
    cap = cv2.VideoCapture(out)
    assert cap.isOpened()
    assert int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) == 6
    assert int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)) == 320
    cap.release()


def test_create_replay_video_without_elevation(tmp_path):
    latlng, alts, ts, name = _sample_data()
    out = str(tmp_path / "out_flat.mp4")
    video.create_replay_video(latlng, None, ts, name, SETTINGS_GPS, out_path=out, frames=4, grid=8, width=320, height=180)
    assert os.path.exists(out)
    assert os.path.getsize(out) > 0


def test_create_replay_video_zero_length_raises(tmp_path):
    with pytest.raises(ValueError):
        video.create_replay_video([], None, None, "x", SETTINGS_GPS, out_path=str(tmp_path / "z.mp4"))


def test_build_terrain_open_elevation_fallback(tmp_path, monkeypatch):
    monkeypatch.setattr(video.elevation_mod, "enrich_grid", lambda lats, lons, max_batches=None: None)
    latlng, alts, ts, _ = _sample_data()
    out = str(tmp_path / "out_fallback.mp4")
    video.create_replay_video(
        latlng, alts, ts, "fallback", SETTINGS_OPEN, out_path=out, frames=4, grid=8, width=320, height=180
    )
    assert os.path.exists(out)
    assert os.path.getsize(out) > 0
