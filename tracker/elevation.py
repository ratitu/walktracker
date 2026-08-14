import requests

OPEN_ELEVATION_URL = "https://api.open-elevation.com/api/v1/lookup"
MAX_BATCH = 50
TIMEOUT_S = 30


def _gps_alts(points):
    alts = [p.get("alt") for p in points]
    return [a if a is not None else 0.0 for a in alts]


def _open_elevation_batch(latlng):
    payload = {
        "locations": [{"latitude": lat, "longitude": lon} for lat, lon in latlng]
    }
    resp = requests.post(OPEN_ELEVATION_URL, json=payload, timeout=TIMEOUT_S)
    resp.raise_for_status()
    results = resp.json()["results"]
    return [r.get("elevation") for r in results]


def enrich_elevation(points, source="gps", max_batches=None):
    """Return a list of elevation values (meters) aligned with points.

    source == 'gps': use altitude reported by the GPS receiver.
    source == 'open-elevation': enrich via the free Open-Elevation API,
    batching up to MAX_BATCH points per request.
    """
    fallback = _gps_alts(points)
    if source == "gps":
        return fallback

    alts = [None] * len(points)
    if source == "open-elevation":
        latlng = [(p["lat"], p["lon"]) for p in points]
        try:
            for i in range(0, len(latlng), MAX_BATCH):
                chunk = latlng[i : i + MAX_BATCH]
                chunk_alts = _open_elevation_batch(chunk)
                alts[i : i + MAX_BATCH] = chunk_alts
                if max_batches is not None and (i // MAX_BATCH + 1) >= max_batches:
                    break
        except (requests.RequestException, KeyError, ValueError):
            alts = [None] * len(points)

    return [alt if alt is not None else fb for alt, fb in zip(alts, fallback)]


def enrich_trip_points(points, source="gps", max_batches=None):
    """Return a new list of point dicts with 'alt' filled in."""
    alts = enrich_elevation(points, source=source, max_batches=max_batches)
    out = [dict(p) for p in points]
    for p, alt in zip(out, alts):
        p["alt"] = alt
    return out


def enrich_grid(lats, lons, max_batches=None):
    """Fetch elevation (meters) for a grid of (lat, lon) nodes.

    Returns a numpy array matching the input shape, or None on failure.
    Missing nodes are left as NaN (callers should fill them).
    """
    import numpy as np

    arr_lats = np.asarray(lats, dtype=float)
    arr_lons = np.asarray(lons, dtype=float)
    flat_lats = arr_lats.ravel()
    flat_lons = arr_lons.ravel()
    alts = [None] * len(flat_lats)
    try:
        for i in range(0, len(flat_lats), MAX_BATCH):
            chunk = [(lat, lon) for lat, lon in zip(flat_lats[i:].tolist(), flat_lons[i:].tolist())]
            chunk = chunk[:MAX_BATCH]
            chunk_alts = _open_elevation_batch(chunk)
            alts[i : i + len(chunk_alts)] = chunk_alts
            if max_batches is not None and (i // MAX_BATCH + 1) >= max_batches:
                break
    except (requests.RequestException, KeyError, ValueError, TypeError):
        return None
    return np.array(alts, dtype=float).reshape(arr_lats.shape)
