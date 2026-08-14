import datetime as dt

import gpxpy
import gpxpy.gpx

from tracker import metrics


def parse_gpx(data):
    """Parse GPX bytes. Returns (points, name).
    points: list of dicts with lat, lon, alt, ts (epoch), speed, accuracy.
    """
    gpx = gpxpy.parse(data)
    points = []
    name = gpx.name or "imported"

    def push(lat, lon, ele, time, speed):
        if lat is None or lon is None:
            return
        ts = None
        if time is not None:
            ts = time.timestamp()
        points.append(
            {
                "lat": lat,
                "lon": lon,
                "alt": float(ele) if ele is not None else None,
                "ts": ts,
                "speed": float(speed) if speed is not None else None,
                "accuracy": None,
            }
        )

    for track in gpx.tracks:
        for segment in track.segments:
            for pt in segment.points:
                push(pt.latitude, pt.longitude, pt.elevation, pt.time, None)
    for route in gpx.routes:
        for pt in route.points:
            push(pt.latitude, pt.longitude, pt.elevation, pt.time, None)
    for wp in gpx.waypoints:
        push(wp.latitude, wp.longitude, wp.elevation, wp.time, None)

    return points, name


def route_points_from_gpx(data):
    """Extract the route to follow: prefers gpx.routes, else gpx.tracks.
    Returns list of (lat, lon) and list of altitudes (parallel).
    """
    gpx = gpxpy.parse(data)
    route_latlng = []
    route_alt = []
    for route in gpx.routes:
        for pt in route.points:
            if pt.latitude is not None and pt.longitude is not None:
                route_latlng.append((pt.latitude, pt.longitude))
                route_alt.append(pt.elevation)
    if route_latlng:
        return route_latlng, route_alt, True
    for track in gpx.tracks:
        for segment in track.segments:
            for pt in segment.points:
                if pt.latitude is not None and pt.longitude is not None:
                    route_latlng.append((pt.latitude, pt.longitude))
                    route_alt.append(pt.elevation)
    return route_latlng, route_alt, False


def build_gpx(name, points, started_at=None, ended_at=None, elevation_source="gps"):
    gpx = gpxpy.gpx.GPX()
    gpx.name = name
    gpx.creator = "WalkTracker (Streamlit)"
    gpx_track = gpxpy.gpx.GPXTrack(name=name)
    gpx.tracks.append(gpx_track)
    segment = gpxpy.gpx.GPXTrackSegment()
    gpx_track.segments.append(segment)
    for p in points:
        time = None
        if p.get("ts") is not None:
            time = dt.datetime.fromtimestamp(p["ts"], tz=dt.timezone.utc)
        segment.points.append(
            gpxpy.gpx.GPXTrackPoint(
                latitude=p["lat"],
                longitude=p["lon"],
                elevation=p.get("alt"),
                time=time,
            )
        )
    return gpx


def gpx_to_xml(gpx):
    return gpx.to_xml(version="1.1")


def summarize_gpx(data):
    points, name = parse_gpx(data)
    if len(points) < 2:
        return None, name
    latlng = [(p["lat"], p["lon"]) for p in points]
    alts = [p.get("alt") for p in points]
    ts = [p.get("ts") for p in points]
    if all(a is None for a in alts):
        alts = None
    if all(t is None for t in ts):
        ts = None
    meta = metrics.compute_metrics(latlng, elevations=alts, timestamps=ts)
    meta["name"] = name
    return meta, name
