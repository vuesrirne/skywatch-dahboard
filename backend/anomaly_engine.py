from datetime import datetime, timezone
from database import previous_observation, insert_anomaly
from config import STALE_AFTER_SECONDS

METERS_TO_FEET = 3.280839895
MS_TO_KNOTS = 1.943844492

def _event(state, category, severity, title, explanation, observed=None, reference=None):
    observed_at = state.get("last_contact") or state.get("time_position")
    return {
        "icao24": state["icao24"],
        "callsign": state.get("callsign"),
        "category": category,
        "severity": severity,
        "title": title,
        "explanation": explanation,
        "observed_value": str(observed) if observed is not None else None,
        "reference_value": str(reference) if reference is not None else None,
        "observed_at": observed_at,
        "dedupe_key": f'{state["icao24"]}:{category}',
    }

def evaluate_state(state):
    """Generate explainable candidate events; these are not official safety determinations."""
    created = []
    squawk = str(state.get("squawk") or "").strip()
    if squawk == "7700":
        e = _event(
            state, "special_squawk", "high", "Special squawk code reported",
            "The latest state vector reports squawk 7700. This is a transponder code observation, not independent confirmation of an emergency. Verify through authoritative aviation channels.",
            observed=squawk
        )
        if insert_anomaly(e): created.append(e)

    lat, lon = state.get("latitude"), state.get("longitude")
    if lat is not None and lon is not None and not (-90 <= float(lat) <= 90 and -180 <= float(lon) <= 180):
        e = _event(state, "position_quality", "medium", "Position outside valid coordinate range",
                   "The received latitude/longitude is outside valid geographic bounds.", observed=f"{lat},{lon}")
        if insert_anomaly(e): created.append(e)

    previous = previous_observation(state["icao24"])
    if previous:
        current_time = state.get("last_contact") or state.get("time_position")
        previous_time = previous.get("observed_at")
        try:
            gap = int(current_time) - int(previous_time)
        except (TypeError, ValueError):
            gap = None

        # Compare only reasonably close observations to avoid interpreting long gaps as sudden manoeuvres.
        if gap is not None and 20 <= gap <= 600:
            old_alt = previous.get("baro_altitude_m")
            new_alt = state.get("baro_altitude_m")
            if old_alt is not None and new_alt is not None:
                delta_ft = abs(float(new_alt) - float(old_alt)) * METERS_TO_FEET
                if delta_ft >= 3000:
                    e = _event(
                        state, "altitude_variation", "medium", "Large altitude variation",
                        "Altitude changed substantially between two nearby observations. This is a review candidate; normal climb or descent may explain it.",
                        observed=f"{delta_ft:.0f} ft change", reference="3000 ft review threshold"
                    )
                    if insert_anomaly(e): created.append(e)

            old_speed = previous.get("velocity_ms")
            new_speed = state.get("velocity_ms")
            if old_speed is not None and new_speed is not None:
                delta_knots = abs(float(new_speed) - float(old_speed)) * MS_TO_KNOTS
                if delta_knots >= 120:
                    e = _event(
                        state, "speed_variation", "medium", "Large speed variation",
                        "Ground-speed value changed substantially between nearby observations. Check data quality, aircraft phase and context before interpreting.",
                        observed=f"{delta_knots:.0f} kt change", reference="120 kt review threshold"
                    )
                    if insert_anomaly(e): created.append(e)

            old_heading = previous.get("true_track")
            new_heading = state.get("true_track")
            if old_heading is not None and new_heading is not None:
                diff = abs(float(new_heading) - float(old_heading)) % 360
                diff = min(diff, 360-diff)
                if diff >= 120:
                    e = _event(
                        state, "heading_variation", "informational", "Large heading change",
                        "Track angle changed substantially between nearby observations. Turns and route changes can be normal; this is a contextual review signal.",
                        observed=f"{diff:.0f}° change", reference="120° review threshold"
                    )
                    if insert_anomaly(e): created.append(e)

    # Staleness is only assessed for a state still present in the latest source snapshot.
    last_contact = state.get("last_contact")
    if last_contact:
        import time
        age = int(time.time()) - int(last_contact)
        if age > STALE_AFTER_SECONDS:
            e = _event(
                state, "stale_observation", "informational", "Aircraft observation is stale",
                f"The aircraft remains in the latest response but its reported last-contact time is {age} seconds old. This does not prove signal loss.",
                observed=f"{age} seconds old", reference=f"{STALE_AFTER_SECONDS} seconds"
            )
            if insert_anomaly(e): created.append(e)
    return created
