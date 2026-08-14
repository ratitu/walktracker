import folium


def _new_map():
    m = folium.Map(tiles="OpenStreetMap")
    folium.TileLayer(tiles="OpenTopoMap").add_to(m)
    folium.LayerControl(collapsed=True).add_to(m)
    return m


def _fit(m, points):
    if not points:
        return
    if len(points) == 1:
        m.location = [points[0][0], points[0][1]]
        m.zoom_start = 16
        return
    lats = [p[0] for p in points]
    lons = [p[1] for p in points]
    m.fit_bounds([[min(lats), min(lons)], [max(lats), max(lons)]], padding=(30, 30))


def trip_map(points):
    """Map for a trip/route. points: [(lat, lon)]."""
    m = _new_map()
    if len(points) >= 2:
        folium.PolyLine(points, color="#e15759", weight=4, opacity=0.9, tooltip="Track").add_to(m)
    if points:
        folium.Marker(
            location=[points[0][0], points[0][1]],
            icon=folium.Icon(color="green", icon="play", prefix="fa"),
            tooltip="Start",
        ).add_to(m)
        folium.Marker(
            location=[points[-1][0], points[-1][1]],
            icon=folium.Icon(color="red", icon="flag", prefix="fa"),
            tooltip="End",
        ).add_to(m)
    _fit(m, points)
    return m
