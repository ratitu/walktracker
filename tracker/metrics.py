import math

EARTH_RADIUS_M = 6371008.8

DIFFICULTY_EASY = "Easy"
DIFFICULTY_MODERATE = "Moderate"
DIFFICULTY_HEAVY = "Heavy"

# Default difficulty thresholds (Shenandoah NP score = sqrt(elev_gain_ft * 2 * dist_mi))
DEFAULT_DIFFICULTY_THRESHOLDS = {DIFFICULTY_MODERATE: 50.0, DIFFICULTY_HEAVY: 100.0}


def haversine_m(lat1, lon1, lat2, lon2):
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(a))


def initial_bearing_deg(lat1, lon1, lat2, lon2):
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dlambda = math.radians(lon2 - lon1)
    x = math.sin(dlambda) * math.cos(phi2)
    y = math.cos(phi1) * math.sin(phi2) - math.sin(phi1) * math.cos(phi2) * math.cos(dlambda)
    return (math.degrees(math.atan2(x, y)) + 360.0) % 360.0


def points_to_meters(points):
    """points: list of (lat, lon) tuples -> cumulative distance per consecutive pair."""
    return [haversine_m(a[0], a[1], b[0], b[1]) for a, b in zip(points[:-1], points[1:])]


def track_length_m(points):
    return sum(points_to_meters(points))


def elevation_gain_and_loss(elevations):
    """elevations: list of floats (meters) or None. Returns (gain_m, loss_m)."""
    gain = 0.0
    loss = 0.0
    for a, b in zip(elevations[:-1], elevations[1:]):
        if a is None or b is None:
            continue
        diff = b - a
        if diff > 0:
            gain += diff
        else:
            loss += -diff
    return gain, loss


def compute_metrics(points, elevations=None, timestamps=None, exclude_pause_gap_s=120.0):
    """
    Compute track metrics.
    points: list of (lat, lon)
    elevations: optional list of meters matching points
    timestamps: optional list of epoch seconds matching points
    Returns dict with distance_m, elevation gain/loss, speeds, duration, moving time, etc.
    """
    n = len(points)
    if n == 0:
        return _empty_metrics()
    if n == 1:
        m = _empty_metrics()
        m["points"] = 1
        if elevations:
            m["elevation_gain_m"] = 0.0
            m["elevation_loss_m"] = 0.0
            m["min_elevation_m"] = min(elevations)
            m["max_elevation_m"] = max(elevations)
        return m

    dists = points_to_meters(points)
    distance_m = sum(dists)

    segment_speeds = []
    if timestamps and len(timestamps) == n:
        for (a, b), d in zip(zip(timestamps[:-1], timestamps[1:]), dists):
            dt = b - a
            if dt and dt > 0:
                segment_speeds.append(d / dt)

    duration_s = 0.0
    moving_time_s = 0.0
    if timestamps and len(timestamps) == n:
        duration_s = max(0.0, timestamps[-1] - timestamps[0])
        moving_time_s = sum(
            max(0.0, b - a)
            for (a, b), d in zip(zip(timestamps[:-1], timestamps[1:]), dists)
            if b - a <= exclude_pause_gap_s
        )

    avg_speed = distance_m / moving_time_s if moving_time_s > 0 else 0.0
    max_speed = max(segment_speeds) if segment_speeds else 0.0
    avg_speed_all = distance_m / duration_s if duration_s > 0 else 0.0

    gain, loss = 0.0, 0.0
    min_elev = max_elev = None
    if elevations and len(elevations) == n:
        present = [e for e in elevations if e is not None]
        if present:
            gain, loss = elevation_gain_and_loss(elevations)
            min_elev = min(present)
            max_elev = max(present)

    return {
        "points": n,
        "distance_m": distance_m,
        "duration_s": duration_s,
        "moving_time_s": moving_time_s,
        "avg_speed_mps": avg_speed,
        "avg_speed_all_mps": avg_speed_all,
        "max_speed_mps": max_speed,
        "elevation_gain_m": gain,
        "elevation_loss_m": loss,
        "min_elevation_m": min_elev,
        "max_elevation_m": max_elev,
    }


def _empty_metrics():
    return {
        "points": 0,
        "distance_m": 0.0,
        "duration_s": 0.0,
        "moving_time_s": 0.0,
        "avg_speed_mps": 0.0,
        "avg_speed_all_mps": 0.0,
        "max_speed_mps": 0.0,
        "elevation_gain_m": 0.0,
        "elevation_loss_m": 0.0,
        "min_elevation_m": None,
        "max_elevation_m": None,
    }


def difficulty_score(distance_m, elevation_gain_m):
    """Shenandoah NP score = sqrt(elev_gain_ft * 2 * dist_mi)."""
    dist_mi = distance_m / 1609.344
    gain_ft = elevation_gain_m * 3.28084
    return math.sqrt(max(0.0, gain_ft * 2.0 * dist_mi))


def difficulty_label(distance_m, elevation_gain_m, thresholds=None):
    thresholds = thresholds or DEFAULT_DIFFICULTY_THRESHOLDS
    score = difficulty_score(distance_m, elevation_gain_m)
    if score >= thresholds.get(DIFFICULTY_HEAVY, 100.0):
        return DIFFICULTY_HEAVY, score
    if score >= thresholds.get(DIFFICULTY_MODERATE, 50.0):
        return DIFFICULTY_MODERATE, score
    return DIFFICULTY_EASY, score


def mps_to_pace_sec_per_km(mps):
    if mps <= 0:
        return 0.0
    return 1000.0 / mps


def format_duration(total_seconds):
    total_seconds = int(total_seconds)
    h, rem = divmod(total_seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}"


def distance_to_route(points, lat, lon):
    """Minimum distance in meters from (lat, lon) to the polyline defined by points."""
    if not points:
        return None
    if len(points) == 1:
        return haversine_m(points[0][0], points[0][1], lat, lon)

    def seg_dist_m(p1, p2):
        x1, y1 = p1[1], p1[0]
        x2, y2 = p2[1], p2[0]
        x, y = lon, lat
        dx, dy = x2 - x1, y2 - y1
        if dx == 0 and dy == 0:
            return haversine_m(p1[0], p1[1], lat, lon)
        t = ((x - x1) * dx + (y - y1) * dy) / (dx * dx + dy * dy)
        t = max(0.0, min(1.0, t))
        cx, cy = x1 + t * dx, y1 + t * dy
        return haversine_m(lat, lon, cy, cx)

    return min(seg_dist_m(a, b) for a, b in zip(points[:-1], points[1:]))
