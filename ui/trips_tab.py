import datetime as dt

import streamlit as st
from streamlit_folium import st_folium

from tracker import charts, db, elevation, gpx_io, metrics, service
from ui import maps, video_section, widgets


def render(settings):
    st.header("Trips")
    trips = db.list_trips()
    if not trips:
        st.info("No trips in the library yet. Open a GPX file in the **Open GPX** tab and save it to your library.")
        return

    unit = settings.get("unit", "km")
    labels = {
        t["id"]: f"#{t['id']} · {t['name']} · {widgets.fmt_distance(t['distance_m'], unit)} · {widgets.difficulty_badge(t['difficulty'])}"
        for t in trips
    }
    col_list, col_delete = st.columns([4, 1])
    with col_list:
        trip_id = st.selectbox("Trip", list(labels.keys()), format_func=lambda i: labels[i])
    with col_delete:
        st.write("")
        st.write("")
        if st.button("Delete trip", type="secondary"):
            db.delete_trip(trip_id)
            st.rerun()

    trip = db.get_trip(trip_id)
    if trip is None:
        return
    _show_trip(trip, settings)


def _show_trip(trip, settings):
    unit = settings.get("unit", "km")
    points = trip["points"]
    latlng = [(p["lat"], p["lon"]) for p in points]
    alts = [p.get("alt") for p in points]

    started = dt.datetime.fromtimestamp(trip["started_at"]).strftime("%Y-%m-%d %H:%M") if trip.get("started_at") else "—"
    st.caption(f"{trip['name']} · started {started} · {widgets.difficulty_badge(trip['difficulty'])}")

    m = maps.trip_map(latlng)
    st_folium(m, key=f"trip_map_{trip['id']}", height=420, use_container_width=True)

    extra = [
        ("Elevation loss", widgets.fmt_elevation(trip["elevation_loss_m"], unit)),
        ("Max speed", widgets.fmt_speed(trip["max_speed_mps"], unit)),
        ("Difficulty score", f"{trip['difficulty_score']:.0f}"),
        ("Source", trip["source"]),
    ]
    widgets.metric_cards(trip, settings, extra=extra)

    has_elevation = any(a is not None for a in alts)
    st.subheader("Elevation profile")
    if has_elevation:
        st.plotly_chart(charts.elevation_profile(latlng, [a or 0 for a in alts], unit), key=f"trip_{trip['id']}_elev", use_container_width=True)
    elif settings.get("elevation_source") == "open-elevation":
        st.caption("No elevation data in this trip. Fetch it from the Open-Elevation service.")
        if st.button("Fetch elevation profile (Open-Elevation)", use_container_width=True):
            with st.spinner("Fetching elevations..."):
                enriched = elevation.enrich_trip_points(points, source="open-elevation")
                meta = metrics.compute_metrics(
                    [(p["lat"], p["lon"]) for p in enriched],
                    elevations=[p["alt"] for p in enriched],
                    timestamps=[p.get("ts") for p in enriched],
                )
                difficulty, score = metrics.difficulty_label(
                    meta["distance_m"], meta["elevation_gain_m"], thresholds=service.thresholds_from(settings)
                )
                db.update_trip_metrics(trip["id"], meta, difficulty, score, enriched)
            st.rerun()
    else:
        st.caption("No elevation data in this trip.")

    video_section.render_video_section(
        points,
        latlng,
        alts if has_elevation else None,
        [p.get("ts") for p in points],
        trip["name"],
        settings,
        f"trip_{trip['id']}",
    )

    st.subheader("Interactive 3D preview")
    show_preview = st.checkbox("Show an interactive 3D preview", value=False, key=f"trip_{trip['id']}_preview_enabled")
    if show_preview:
        if has_elevation:
            st.plotly_chart(charts.replay_3d(latlng, [a or 0 for a in alts], unit), key=f"trip_{trip['id']}_replay", use_container_width=True)
        elif settings.get("elevation_source") == "open-elevation":
            st.caption("Fetch the elevation profile above to build the 3D preview.")
        else:
            st.caption("No elevation data in this trip. Showing the route with an estimated elevation for visualization.")
            st.plotly_chart(charts.replay_3d(latlng, None, unit), key=f"trip_{trip['id']}_replay", use_container_width=True)

    gpx = gpx_io.build_gpx(trip["name"], points)
    st.download_button(
        "Download GPX",
        data=gpx_io.gpx_to_xml(gpx),
        file_name=f"{trip['name'].replace(' ', '_')}.gpx",
        mime="application/gpx+xml",
        use_container_width=True,
    )
