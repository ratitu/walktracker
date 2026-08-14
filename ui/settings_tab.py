import streamlit as st

from tracker import db

VERSION = "0.2.0"


def render(settings):
    st.header("Settings")

    unit = st.radio(
        "Unit of length",
        ["km", "mi"],
        horizontal=True,
        index=0 if settings.get("unit", "km") == "km" else 1,
        help="Distance and speed units used across the app.",
    )

    elevation_source = st.selectbox(
        "Elevation source",
        options=["gps", "open-elevation"],
        index=0 if settings.get("elevation_source", "gps") == "gps" else 1,
        format_func=lambda s: "GPS altitude (from file)" if s == "gps" else "Open-Elevation API (enriched)",
        help="GPS altitude reads elevation embedded in the GPX file. "
        "Open-Elevation enriches files without elevation data from a free webservice.",
    )

    st.subheader("Difficulty indicator")
    c1, c2 = st.columns(2)
    with c1:
        diff_moderate = st.number_input(
            "Moderate threshold", min_value=1.0, max_value=500.0,
            value=float(settings.get("difficulty_moderate", 50.0)), step=1.0,
        )
    with c2:
        diff_heavy = st.number_input(
            "Heavy threshold", min_value=1.0, max_value=500.0,
            value=float(settings.get("difficulty_heavy", 100.0)), step=1.0,
        )

    st.caption(f"Version {VERSION}")

    if st.button("Save settings", type="primary", use_container_width=True):
        db.save_settings(
            {
                "unit": unit,
                "elevation_source": elevation_source,
                "difficulty_moderate": diff_moderate,
                "difficulty_heavy": diff_heavy,
            }
        )
        st.success("Settings saved.")
        st.rerun()
