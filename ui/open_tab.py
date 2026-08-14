import streamlit as st
from streamlit_folium import st_folium

from tracker import charts, elevation, gpx_io, metrics, service
from ui import maps, video_section, widgets


def render(settings):
    st.header("Open GPX")

    uploaded = st.file_uploader("Open a GPX track file", type=["gpx", "xml"])
    if uploaded is not None:
        file_id = (uploaded.name, uploaded.size)
        if st.session_state.get("open_gpx_file") != file_id:
            data = uploaded.getvalue()
            points, name = gpx_io.parse_gpx(data)
            st.session_state["open_gpx"] = {"name": name, "points": points}
            st.session_state["open_gpx_file"] = file_id
            st.rerun()

    opened = st.session_state.get("open_gpx")
    if not opened:
        st.info("Open a saved GPX file above to view its route, elevation profile and difficulty.")
        return

    _show_gpx(opened, settings)


def _points_from(opened):
    points = opened["points"]
    latlng = [(p["lat"], p["lon"]) for p in points]
    alts = [p.get("alt") for p in points]
    ts = [p.get("ts") for p in points]
    if all(a is None for a in alts):
        alts = None
    if all(t is None for t in ts):
        ts = None
    return latlng, alts, ts


def _show_gpx(opened, settings):
    name = opened["name"]
    points = opened["points"]
    latlng, alts, ts = _points_from(opened)

    if len(latlng) < 2:
        st.error("This GPX file contains too few points to display a route.")
        return

    st.caption(f"File: **{name}** · {len(latlng)} points")

    m = maps.trip_map(latlng)
    st_folium(m, key="open_gpx_map", height=420, use_container_width=True)

    meta = metrics.compute_metrics(latlng, elevations=alts, timestamps=ts)
    thresholds = service.thresholds_from(settings)
    difficulty, score = metrics.difficulty_label(meta["distance_m"], meta["elevation_gain_m"], thresholds=thresholds)

    unit = settings.get("unit", "km")
    extra = [
        ("Difficulty", widgets.difficulty_badge(difficulty)),
        ("Difficulty score", f"{score:.0f}"),
    ]
    if ts:
        extra.append(("Avg speed", widgets.fmt_speed(meta["avg_speed_mps"], unit)))
    widgets.metric_cards(meta, settings, extra=extra)

    has_elevation = alts is not None
    st.subheader("Elevation profile")
    if has_elevation:
        st.plotly_chart(charts.elevation_profile(latlng, alts, unit), key="open_gpx_elev", use_container_width=True)
    elif settings.get("elevation_source") == "open-elevation":
        st.caption("No elevation data in this GPX file. Fetch it from the Open-Elevation service.")
        if st.button("Fetch elevation profile (Open-Elevation)", use_container_width=True):
            with st.spinner("Fetching elevations..."):
                enriched = elevation.enrich_trip_points(points, source="open-elevation")
            st.session_state["open_gpx"] = {"name": name, "points": enriched}
            st.rerun()
    else:
        st.caption("No elevation data in this GPX file.")

    video_section.render_video_section(points, latlng, alts, ts, name, settings, "open_gpx")

    st.subheader("Interactive 3D preview")
    show_preview = st.checkbox("Show an interactive 3D preview", value=False, key="open_gpx_preview_enabled")
    if show_preview:
        if has_elevation:
            st.plotly_chart(charts.replay_3d(latlng, alts, unit), key="open_gpx_replay", use_container_width=True)
        elif settings.get("elevation_source") == "open-elevation":
            st.caption("Fetch the elevation profile above to build the 3D preview.")
        else:
            st.caption(
                "No elevation data in this GPX file. Showing the route with an estimated elevation for visualization."
            )
            st.plotly_chart(charts.replay_3d(latlng, None, unit), key="open_gpx_replay", use_container_width=True)

    if st.button("Save to library", type="primary", use_container_width=True):
        trip_id = service.save_imported_gpx(points, name, settings)
        st.success(f"Saved as trip #{trip_id}. View it in the **Trips** tab.")
