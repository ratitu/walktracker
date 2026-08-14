import datetime as dt
import math

import pandas as pd
import plotly.graph_objects as go


def _dist_cumulative_m(points):
    from tracker.metrics import points_to_meters

    if not points:
        return []
    cum = [0.0]
    for d in points_to_meters(points):
        cum.append(cum[-1] + d)
    return cum


def elevation_profile(points, elevations, unit="km"):
    """Elevation profile chart. points: [(lat, lon)], elevations: [m]."""
    if not points:
        return go.Figure()

    cum = _dist_cumulative_m(points)
    divisor = 1000.0 if unit == "km" else 1609.344
    x = [c / divisor for c in cum]
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=x,
            y=elevations,
            mode="lines",
            name="Elevation",
            line=dict(color="#2ca02c", width=2),
            fill="tozeroy",
            fillcolor="rgba(44,160,44,0.15)",
            hovertemplate="Distance: %{x:.2f}<br>Elevation: %{y:.0f} m<extra></extra>",
        )
    )
    fig.update_layout(
        height=300,
        margin=dict(l=10, r=10, t=20, b=10),
        xaxis_title=f"Distance ({unit})",
        yaxis_title="Elevation (m)",
        yaxis=dict(rangemode="tozero"),
        hovermode="x unified",
    )
    return fig


def estimated_elevation(points, amplitude_m=40.0, wavelength_m=1200.0):
    """Synthetic elevation for tracks without altitude data (visualization only)."""
    cum = _dist_cumulative_m(points)
    return [amplitude_m * (0.5 + 0.5 * math.sin(2 * math.pi * c / wavelength_m)) for c in cum]


def replay_3d(points, elevations=None, unit="km"):
    """3D track replay (drone-style). Animated with play button.

    elevations may be None: a synthetic elevation is used so a replay can
    be built even for tracks without altitude data.
    """
    if not points:
        return go.Figure()
    if elevations is None:
        elevations = estimated_elevation(points)

    cum = _dist_cumulative_m(points)
    lons = [p[1] for p in points]
    lats = [p[0] for p in points]

    def make_trace(end):
        idx = list(range(end + 1))
        return go.Scatter3d(
            x=[lons[i] for i in idx],
            y=[lats[i] for i in idx],
            z=[elevations[i] for i in idx],
            mode="lines",
            line=dict(color="#ff7f0e", width=5),
            name="Track",
            hovertemplate="Lon: %{x:.5f}<br>Lat: %{y:.5f}<br>Alt: %{z:.0f} m<extra></extra>",
        )

    fig = go.Figure(data=[make_trace(len(points) - 1)])

    step = max(1, len(points) // 60)
    frames = []
    for end in range(0, len(points), step):
        frames.append(go.Frame(data=[make_trace(end)], name=str(end)))
    fig.frames = frames

    sliders = [
        dict(
            steps=[
                dict(method="animate", args=[[f.name], {"mode": "immediate", "frame": {"duration": 120, "redraw": True}}], label=f.name)
                for f in frames
            ],
            transition=dict(duration=0),
        )
    ]
    fig.update_layout(
        height=450,
        margin=dict(l=10, r=10, t=40, b=10),
        scene=dict(
            xaxis_title="Lon",
            yaxis_title="Lat",
            zaxis_title="Elevation (m)",
            aspectmode="data",
        ),
        sliders=sliders,
        updatemenus=[
            dict(
                type="buttons",
                showactive=False,
                x=1.02,
                y=1.05,
                buttons=[
                    dict(label="Play", method="animate", args=[None, {"frame": {"duration": 120, "redraw": True}, "transition": {"duration": 0}}]),
                    dict(label="Pause", method="animate", args=[[None], {"frame": {"duration": 0, "redraw": False}, "mode": "immediate"}]),
                ],
            )
        ],
    )
    return fig


def trip_stats_frame(trips):
    rows = []
    for t in trips:
        rows.append(
            {
                "id": t["id"],
                "name": t["name"],
                "date": dt.datetime.fromtimestamp(t["started_at"]).date() if t.get("started_at") else None,
                "distance_km": t["distance_m"] / 1000.0,
                "duration_s": t["duration_s"],
                "elevation_gain_m": t["elevation_gain_m"],
                "avg_speed_kmh": t["avg_speed_mps"] * 3.6,
                "difficulty": t["difficulty"],
            }
        )
    return pd.DataFrame(rows)


def weekly_distance_chart(trips, unit="km"):
    df = trip_stats_frame(trips)
    if df.empty:
        return go.Figure()
    divisor = 1.0 if unit == "km" else 1.609344
    label = "km" if unit == "km" else "mi"
    df = df.dropna(subset=["date"])
    df["week"] = pd.to_datetime(df["date"]).dt.to_period("W").astype(str)
    weekly = df.groupby("week")["distance_km"].sum().reset_index()
    weekly["distance"] = weekly["distance_km"] * divisor
    fig = go.Figure(
        go.Bar(
            x=weekly["week"],
            y=weekly["distance"],
            marker_color="#1f77b4",
            hovertemplate="%{x}<br>%{y:.2f} " + label + "<extra></extra>",
        )
    )
    fig.update_layout(
        height=300,
        margin=dict(l=10, r=10, t=20, b=10),
        xaxis_title="Week",
        yaxis_title=f"Distance ({label})",
    )
    return fig


def compute_streaks(trips):
    """Return dict with total_days, current_streak_days, longest_streak_days, last_walk_date."""
    days = set()
    for t in trips:
        if t.get("started_at"):
            days.add(dt.datetime.fromtimestamp(t["started_at"]).date())
    if not days:
        return {"total_days": 0, "current_streak_days": 0, "longest_streak_days": 0, "last_walk_date": None}

    all_dates = sorted(days)
    longest = 1
    cur = 1
    for a, b in zip(all_dates[:-1], all_dates[1:]):
        if (b - a).days == 1:
            cur += 1
            longest = max(longest, cur)
        else:
            cur = 1

    last = all_dates[-1]
    today = dt.date.today()
    current = 0
    probe = today
    if last == today:
        current = 1
        probe = today - dt.timedelta(days=1)
    while probe in days:
        current += 1
        probe -= dt.timedelta(days=1)

    return {
        "total_days": len(all_dates),
        "current_streak_days": current,
        "longest_streak_days": longest,
        "last_walk_date": last,
    }
