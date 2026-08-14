from tracker import db, elevation, metrics


def thresholds_from(settings):
    return {
        metrics.DIFFICULTY_MODERATE: settings.get("difficulty_moderate", 50.0),
        metrics.DIFFICULTY_HEAVY: settings.get("difficulty_heavy", 100.0),
    }


def enrich_points(points, settings):
    if settings.get("elevation_source") == "open-elevation":
        return elevation.enrich_trip_points(points, source="open-elevation")
    return points


def save_imported_gpx(points, name, settings, db_path=None):
    """Persist an imported GPX track as a trip (source='gpx'). Returns trip id."""
    enriched = enrich_points(points, settings)
    latlng = [(p["lat"], p["lon"]) for p in enriched]
    alts = [p["alt"] for p in enriched]
    ts = [p["ts"] for p in enriched]
    meta = metrics.compute_metrics(latlng, elevations=alts, timestamps=ts)
    difficulty, score = metrics.difficulty_label(
        meta["distance_m"],
        meta["elevation_gain_m"],
        thresholds=thresholds_from(settings),
    )
    started_at = ts[0] if ts and ts[0] is not None else None
    ended_at = ts[-1] if ts and ts[-1] is not None else None
    trip = {
        "name": name or "Imported track",
        "source": "gpx",
        "started_at": started_at,
        "ended_at": ended_at,
        "duration_s": meta["duration_s"],
        "moving_time_s": meta["moving_time_s"],
        "distance_m": meta["distance_m"],
        "elevation_gain_m": meta["elevation_gain_m"],
        "elevation_loss_m": meta["elevation_loss_m"],
        "min_elevation_m": meta["min_elevation_m"],
        "max_elevation_m": meta["max_elevation_m"],
        "avg_speed_mps": meta["avg_speed_mps"],
        "max_speed_mps": meta["max_speed_mps"],
        "difficulty": difficulty,
        "difficulty_score": score,
    }
    return db.add_trip(trip, enriched, db_path=db_path)
