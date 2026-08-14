# AGENTS.md

WalkTracker: Streamlit app that opens GPX files, shows route/elevation/difficulty, stores trips in SQLite, and renders a Relive-style 3D terrain video replay of a track (MP4 via matplotlib + ffmpeg). No route recording.

## Run & test

- App: `python3 -m streamlit run app.py` (serves on port 8501).
- Tests: `QT_QPA_PLATFORM=offscreen MPLBACKEND=Agg python3 -m pytest -q` (36 tests). The env vars are required: cv2/matplotlib in this environment otherwise try to load the Qt xcb plugin and crash.
- No lint/typecheck config exists. Verification = pytest + `python3 -m compileall -q tracker ui app.py`.
- `tracker/video.py` sets `QT_QPA_PLATFORM=offscreen` and `MPLBACKEND=Agg` via `os.environ.setdefault` at import — keep those lines before any cv2/matplotlib import.

## Architecture

- `app.py` builds 4 tabs → `ui/open_tab.py` (upload GPX), `ui/trips_tab.py` (library), `ui/stats_tab.py`, `ui/settings_tab.py`. Shared UI helpers in `ui/video_section.py`, `ui/maps.py`, `ui/widgets.py`.
- Core logic in `tracker/`: `db.py` (storage layer), `service.py` (save trips, difficulty thresholds), `gpx_io.py` (parse/build GPX XML), `metrics.py`, `charts.py` (plotly), `elevation.py` (altitude enrichment), `video.py` (matplotlib MP4 renderer).
- `tracker/db.py` is a storage abstraction: `_SQLiteStore` (default, writes `data/walktracker.db`) and `_SupabaseStore` (REST via `supabase-py`). Backend selected by env `WALKTRACKER_DB=local|supabase` (default `local`); Supabase config from `SUPABASE_URL`/`SUPABASE_ANON_KEY` env vars, falling back to Streamlit secrets. Same 10-function public API for both, so callers don't care which backend is active.
- Local DB is `data/walktracker.db` — gitignored, auto-created by `db.ensure_db()`. Settings and trips live here.

## Storage & deployment

- Supabase needs the tables from `scripts/schema.sql` created once (paste into the Supabase SQL editor) — `supabase-py` can't run DDL. `ensure_db()` in supabase mode is a connectivity check that raises a clear error naming the missing-schema step.
- Supabase `trips.points` is `jsonb` (the local DB stores `points_json` as text); `get_trip` normalizes both to a `points` list. `list_trips` orders `started_at DESC` with NULLs last on both backends.
- Streamlit Community Cloud: repo dir is read-only + ephemeral, so SQLite won't persist there — use `WALKTRACKER_DB=supabase` + secrets. Deploy deps are in `requirements.txt` (numpy/scipy/matplotlib/opencv-python-headless/supabase) and apt deps in `packages.txt` (`ffmpeg`). `.streamlit/secrets.toml` is gitignored.
- On Cloud, every session runs in a fresh container: uploaded files and rendered videos don't survive; persisted data lives only in Supabase. Single shared dataset (no auth/user_id yet).

## Gotchas

- The same route is rendered in both Open GPX and Trips tabs, so every Streamlit widget needs an explicit unique `key=` (e.g. `open_gpx_map`, `trip_{id}_elev`, `trip_{id}_replay`). Duplicate widget IDs are a runtime error.
- DB-polluting tests: `tests/test_app_flow.py` and `tests/test_gpx_io.py` must monkeypatch `db.DEFAULT_DB_PATH` to a temp file (see `test_app_flow.py` fixture) or they write into the real `data/walktracker.db`. After running tests, `data/walktracker.db` should have 0 trips.
- LSP type-stub errors for cv2 (`VideoWriter_fourcc`), matplotlib 3D (`set_3d_properties`, `_offsets3d`, `buffer_rgba`), and plotly `Figure` are false positives, not runtime bugs.
- `elevation_source` setting: `gps` (default) interpolates track altitudes with scipy griddata; `open-elevation` fetches the free Open-Elevation API in batches of `MAX_BATCH=50` and can be slow or fail offline. Video terrain: open-elevation → real DEM grid; gps → interpolated track alts; no altitude data → flat terrain.
- Video rendering is slow (~0.1–0.2 s/frame). Defaults in `create_replay_video`: 480×270, fps=24, frames `min(288, max(120, fps*12))`. Keep resolution/frame counts small; throttle `progress` updates (each one round-trips to the frontend). H.264 encode needs `ffmpeg` on PATH (falls back to raw mp4v).

## Ops

- The Streamlit server on this machine runs as a systemd user unit: `systemd-run --user --unit=walktracker ...` + `systemctl --user stop/start walktracker`.
- Background processes spawned from a shell die when the command returns (cgroup teardown) — `nohup`/`tmux` won't survive; use `systemd-run --user`.
- Avoid `pkill -f "streamlit run app.py"`: the pattern matches the calling shell's own command line and kills it too.
