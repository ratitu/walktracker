import streamlit as st

from tracker import metrics

DIFFICULTY_COLORS = {
    metrics.DIFFICULTY_EASY: ("green", "🟢"),
    metrics.DIFFICULTY_MODERATE: ("orange", "🟡"),
    metrics.DIFFICULTY_HEAVY: ("red", "🔴"),
}


def fmt_distance(meters, unit="km"):
    if unit == "mi":
        return f"{meters / 1609.344:.2f} mi"
    return f"{meters / 1000.0:.2f} km"


def fmt_speed(mps, unit="km"):
    if unit == "mi":
        return f"{mps * 2.23694:.1f} mph"
    return f"{mps * 3.6:.1f} km/h"


def fmt_elevation(meters, unit="km"):
    if unit == "mi":
        return f"{meters * 3.28084:.0f} ft"
    return f"{meters:.0f} m"


def difficulty_badge(difficulty):
    color, icon = DIFFICULTY_COLORS.get(difficulty, ("gray", "⚪"))
    return f":{color}[{icon} {difficulty}]"


def metric_cards(meta, settings, extra=None):
    unit = settings.get("unit", "km")
    points = meta["points"]
    if isinstance(points, (list, tuple)):
        points = len(points)
    cols = st.columns(5)
    cols[0].metric("Distance", fmt_distance(meta["distance_m"], unit))
    cols[1].metric("Duration", metrics.format_duration(meta["duration_s"]))
    cols[2].metric("Avg speed", fmt_speed(meta["avg_speed_mps"], unit))
    cols[3].metric("Elevation gain", fmt_elevation(meta["elevation_gain_m"], unit))
    cols[4].metric("Points", int(points))
    if extra:
        ecols = st.columns(len(extra))
        for col, (label, value) in zip(ecols, extra):
            col.metric(label, value)
