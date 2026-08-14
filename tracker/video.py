"""Relive-style video replay of a GPX track.

Renders the route being traced over a 3D terrain surface (colored by
elevation) with a camera that follows the head of the track, then encodes
the animation to an H.264 MP4 file.
"""

import math
import os
import subprocess
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLBACKEND", "Agg")

import numpy as np
from scipy import interpolate, ndimage

from tracker import elevation as elevation_mod
from tracker import metrics

METERS_PER_DEG_LAT = 110540.0
METERS_PER_DEG_LON = 111320.0


def _project(latlng):
    lats = np.array([p[0] for p in latlng], dtype=float)
    lons = np.array([p[1] for p in latlng], dtype=float)
    lat0 = float(lats.mean())
    lon0 = float(lons.mean())
    x = (lons - lon0) * METERS_PER_DEG_LON * math.cos(math.radians(lat0))
    y = (lats - lat0) * METERS_PER_DEG_LAT
    return x, y, lat0, lon0


def _resample(xs, ys, alts, ts, n=420):
    cum = np.concatenate([[0.0], np.cumsum(np.hypot(np.diff(xs), np.diff(ys)))])
    if cum[-1] <= 0:
        return None
    targets = np.linspace(0.0, cum[-1], n)
    xs_r = np.interp(targets, cum, xs)
    ys_r = np.interp(targets, cum, ys)
    if alts is not None:
        alts_r = np.interp(targets, cum, alts)
    else:
        alts_r = None
    if ts is not None:
        ts_r = np.interp(targets, cum, ts)
    else:
        ts_r = None
    return xs_r, ys_r, alts_r, ts_r, cum


def _grid_fill(x, y, values, xx, yy, method="linear"):
    pts = np.column_stack([x, y])
    z = interpolate.griddata(pts, values, (xx, yy), method=method)
    nan = np.isnan(z)
    if nan.any():
        zn = interpolate.griddata(pts, values, (xx, yy), method="nearest")
        z[nan] = zn[nan]
    return z


def build_terrain(xs, ys, alts, source="gps", lat0=0.0, lon0=0.0, grid=16):
    """Return (XX, YY, ZZ) terrain grid in local meters.

    source == 'open-elevation': fetch a real DEM grid around the route,
    falling back to interpolation of the track elevations on failure.
    Otherwise the terrain is interpolated from the track's own elevations
    (flat zeros when the track carries no altitude data).
    """
    span_x = max(float(xs.max() - xs.min()), 400.0)
    span_y = max(float(ys.max() - ys.min()), 400.0)
    cxp = float(xs.mean())
    cyp = float(ys.mean())
    gx = np.linspace(cxp - 0.6 * span_x, cxp + 0.6 * span_x, grid)
    gy = np.linspace(cyp - 0.6 * span_y, cyp + 0.6 * span_y, grid)
    xx, yy = np.meshgrid(gx, gy)

    zz = None
    if source == "open-elevation":
        node_lats = lat0 + yy / METERS_PER_DEG_LAT
        node_lons = lon0 + xx / (METERS_PER_DEG_LON * math.cos(math.radians(lat0)))
        fetched = elevation_mod.enrich_grid(node_lats, node_lons)
        if fetched is not None and np.isfinite(fetched).sum() > 8:
            nan = ~np.isfinite(fetched)
            if nan.any():
                valid_pts = np.column_stack([node_lats[~nan], node_lons[~nan]])
                filled = interpolate.griddata(
                    valid_pts,
                    fetched[~nan],
                    (node_lats, node_lons),
                    method="nearest",
                )
                fetched[nan] = filled[nan]
            zz = fetched

    if zz is None:
        if alts is not None and np.isfinite(alts).any():
            zz = _grid_fill(xs, ys, alts, xx, yy, method="linear")
        else:
            zz = np.zeros_like(xx)

    zz = ndimage.gaussian_filter(zz, sigma=0.8)
    return xx, yy, zz


def _sample_terrain(xs, ys, xx, yy, zz):
    z = interpolate.griddata((xx.ravel(), yy.ravel()), zz.ravel(), (xs, ys), method="linear")
    nan = np.isnan(z)
    if nan.any():
        zn = interpolate.griddata((xx.ravel(), yy.ravel()), zz.ravel(), (xs, ys), method="nearest")
        z[nan] = zn[nan]
    return z


def _h264(src, dst):
    try:
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", src,
                "-c:v", "libx264", "-preset", "veryfast",
                "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                dst,
            ],
            check=True,
            capture_output=True,
        )
        return dst
    except (OSError, subprocess.CalledProcessError):
        return src


def create_replay_video(
    latlng,
    alts,
    ts,
    name,
    settings,
    out_path=None,
    progress=None,
    fps=24,
    frames=None,
    grid=16,
    width=480,
    height=270,
):
    """Render a Relive-style MP4 of the track. Returns the video file path."""
    import cv2
    from matplotlib import pyplot as plt

    if len(latlng) < 2:
        raise ValueError("At least two track points are required.")

    xs, ys, lat0, lon0 = _project(latlng)
    if alts is not None:
        alts_arr = np.array([float(a) if a is not None else np.nan for a in alts])
    else:
        alts_arr = None

    resampled = _resample(xs, ys, alts_arr, np.asarray(ts, dtype=float) if ts is not None else None)
    if resampled is None:
        raise ValueError("The track has zero length.")
    xs_r, ys_r, alts_r, ts_r, cum = resampled

    source = settings.get("elevation_source", "gps")
    xx, yy, zz = build_terrain(xs_r, ys_r, alts_r, source=source, lat0=lat0, lon0=lon0, grid=grid)
    zs = _sample_terrain(xs_r, ys_r, xx, yy, zz)

    cum_r = np.concatenate([[0.0], np.cumsum(np.hypot(np.diff(xs_r), np.diff(ys_r)))])
    n = len(xs_r)
    frame_count = frames or min(288, max(120, int(fps * 12)))
    frame_count = max(2, frame_count)

    total_dur = (ts_r[-1] - ts_r[0]) if ts_r is not None and ts_r[-1] >= ts_r[0] else None

    span = max(float(xs_r.max() - xs_r.min()), float(ys_r.max() - ys_r.min()), 500.0)
    window = span * 0.55
    xmin_t = float(xs_r.min()) - span * 0.03
    xmax_t = float(xs_r.max()) + span * 0.03
    ymin_t = float(ys_r.min()) - span * 0.03
    ymax_t = float(ys_r.max()) + span * 0.03
    zmin = float(zz.min())
    zmax = float(zz.max())
    z_span = max(zmax - zmin, 30.0)

    if out_path is None:
        out_path = os.path.join(tempfile.gettempdir(), f"walktracker_{name or 'track'}.mp4")
    out_path = os.path.abspath(out_path)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)

    tmp_fd, tmp_path = tempfile.mkstemp(suffix=".mp4")
    os.close(tmp_fd)

    fig = plt.figure(figsize=(width / 100.0, height / 100.0), dpi=100)
    fig.patch.set_facecolor("#0d1117")
    ax = fig.add_subplot(111, projection="3d")
    ax.set_axis_off()

    surface = ax.plot_surface(
        xx, yy, zz,
        cmap="terrain",
        linewidth=0,
        antialiased=False,
        shade=False,
        vmin=zmin,
        vmax=zmax,
        alpha=0.95,
    )

    writer = cv2.VideoWriter(tmp_path, cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height))
    line, = ax.plot([], [], [], color="#ff7f0e", lw=3, zorder=6)
    glow, = ax.plot([], [], [], color="#ffd700", lw=4, zorder=7)
    head_mark = ax.scatter([], [], [], color="#e31a1c", s=70, zorder=8)
    start_mark = ax.scatter([], [], [], color="#1f77b4", s=45, zorder=7)
    title_t = fig.text(
        0.02, 0.94, "", fontsize=14, color="white",
        fontweight="bold", ha="left", va="top",
        bbox=dict(boxstyle="round,pad=0.3", fc="#111111", ec="none", alpha=0.65),
    )
    stats_t = fig.text(
        0.02, 0.88, "", fontsize=11, color="white", ha="left", va="top",
        bbox=dict(boxstyle="round,pad=0.3", fc="#111111", ec="none", alpha=0.65),
    )
    water_t = fig.text(
        0.98, 0.03, "WalkTracker", fontsize=9, color="#bbbbbb", ha="right", va="bottom",
        bbox=dict(boxstyle="round,pad=0.3", fc="#111111", ec="none", alpha=0.6),
    )
    try:
        for fi in range(frame_count):
            p = fi / (frame_count - 1)
            i = int(round(p * (n - 1)))

            head = max(0, i - 12)
            line.set_data(xs_r[: i + 1], ys_r[: i + 1])
            line.set_3d_properties(zs[: i + 1])
            glow.set_data(xs_r[head : i + 1], ys_r[head : i + 1])
            glow.set_3d_properties(zs[head : i + 1])
            head_mark._offsets3d = (xs_r[i : i + 1], ys_r[i : i + 1], zs[i : i + 1])
            start_mark._offsets3d = (xs_r[0:1], ys_r[0:1], zs[0:1])

            look = min(n - 1, i + int(n * 0.02))
            dx = xs_r[look] - xs_r[i]
            dy = ys_r[look] - ys_r[i]
            d = math.hypot(dx, dy) or 1.0
            cx = min(max(xs_r[i] + dx / d * window * 0.22, xmin_t), xmax_t)
            cy = min(max(ys_r[i] + dy / d * window * 0.22, ymin_t), ymax_t)
            half = window / 2.0
            ax.set_xlim(cx - half, cx + half)
            ax.set_ylim(cy - half, cy + half)
            ax.set_zlim(zmin - z_span * 0.05, zmax + z_span * 0.05)
            ax.set_box_aspect((1.0, 1.0, z_span * 2.2 / window))
            ax.view_init(elev=48 + 10 * math.sin(p * math.pi * 3), azim=200 + p * 70)

            dist_km = cum_r[i] / 1000.0
            if total_dur:
                dur_s = ts_r[i] - ts_r[0]
            else:
                dur_s = p * (total_dur or 0.0)
            title_t.set_text(str(name or "Track"))
            stats_t.set_text(f"{dist_km:.2f} km   ·   {metrics.format_duration(dur_s)}")

            fig.canvas.draw()
            buf = np.asarray(fig.canvas.buffer_rgba())[:, :, :3]
            frame_bgr = buf[:, :, ::-1].copy()
            writer.write(frame_bgr)

            if progress is not None and ((fi + 1) % max(1, frame_count // 20) == 0 or fi + 1 == frame_count):
                progress.progress((fi + 1) / frame_count, text=f"Rendering frame {fi + 1}/{frame_count}…")
    finally:
        writer.release()
        plt.close(fig)

    final = _h264(tmp_path, out_path)
    if final != out_path:
        final = out_path
        try:
            os.replace(tmp_path, out_path)
        except OSError:
            pass
    else:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
    return out_path
