import streamlit as st

from tracker import charts, db, metrics
from ui import widgets


def render(settings):
    st.header("Stats")
    trips = db.list_trips()
    if not trips:
        st.info("No data yet. Open a GPX file in the **Open GPX** tab and save it to your library.")
        return

    unit = settings.get("unit", "km")
    total_distance = sum(t["distance_m"] for t in trips)
    total_duration = sum(t["duration_s"] for t in trips)
    total_gain = sum(t["elevation_gain_m"] for t in trips)
    longest = max(trips, key=lambda t: t["distance_m"])

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Total distance", widgets.fmt_distance(total_distance, unit))
    c2.metric("Trips", len(trips))
    c3.metric("Total time", metrics.format_duration(total_duration))
    c4.metric("Total elevation gain", widgets.fmt_elevation(total_gain, unit))
    c5.metric("Longest trip", f"{widgets.fmt_distance(longest['distance_m'], unit)}")

    st.subheader("Distance per week")
    st.plotly_chart(charts.weekly_distance_chart(trips, unit), use_container_width=True)

    st.subheader("Walking streak")
    streaks = charts.compute_streaks(trips)
    c1, c2, c3 = st.columns(3)
    c1.metric("Current streak", f"{streaks['current_streak_days']} day(s)")
    c2.metric("Longest streak", f"{streaks['longest_streak_days']} day(s)")
    c3.metric("Days with a walk", streaks["total_days"])

    st.subheader("Trips")
    df = charts.trip_stats_frame(trips)
    df["date"] = df["date"].astype(str)
    df = df.rename(
        columns={
            "name": "Name",
            "date": "Date",
            "distance_km": "Distance (km)",
            "duration_s": "Duration (s)",
            "elevation_gain_m": "Elevation gain (m)",
            "avg_speed_kmh": "Avg speed (km/h)",
            "difficulty": "Difficulty",
        }
    )
    st.dataframe(df.drop(columns=["id"]), use_container_width=True, hide_index=True)
