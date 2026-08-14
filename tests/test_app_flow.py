import os
import tempfile
from typing import Any

import pytest
from streamlit.testing.v1 import AppTest

import tracker.db as db

from tests.fixtures import SAMPLE_GPX_BYTES, SAMPLE_GPX


@pytest.fixture(autouse=True)
def _isolate_db(monkeypatch):
    test_db = os.path.join(tempfile.mkdtemp(), "walktracker_test.db")
    monkeypatch.setattr(db, "DEFAULT_DB_PATH", test_db)
    yield


def test_app_renders_empty():
    at = AppTest.from_file("app.py", default_timeout=60)
    at.run()
    assert not at.exception
    assert any("Open a saved GPX file" in el.value for el in at.info)


def test_open_gpx_and_save_to_library():
    at = AppTest.from_file("app.py", default_timeout=60)
    at.session_state["open_gpx"] = _parsed()
    at.session_state["open_gpx_file"] = ("loop.gpx", len(SAMPLE_GPX_BYTES))
    at.run()
    assert not at.exception

    for b in at.button:
        if b.label == "Save to library":
            b.click().run()
            break
    else:
        raise AssertionError("Save to library button not found")

    assert not at.exception
    trips = db.list_trips()
    assert len(trips) == 1
    assert trips[0]["name"] == "Morning Loop"
    assert trips[0]["source"] == "gpx"
    assert trips[0]["distance_m"] > 0


def test_uploader_path_parses_into_session():
    from tracker import gpx_io

    points, name = gpx_io.parse_gpx(SAMPLE_GPX_BYTES)
    assert name == "Morning Loop"
    assert len(points) == 5


def _parsed():
    from tracker import gpx_io

    points, name = gpx_io.parse_gpx(SAMPLE_GPX_BYTES)
    return {"name": name, "points": points}
