
import time
import threading

def maybe_auto_refresh(force=False):
    try:
        from opensky_client import OpenSkyClient
        from database import get_collector_status, save_state_vectors, set_collector_status, utc_now
        from datetime import datetime, timezone

        status = get_collector_status() or {}
        last = status.get("last_success_at")
        needs_fetch = True
        if not force and last:
            try:
                dt = datetime.fromisoformat(str(last).replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                if (datetime.now(timezone.utc) - dt).total_seconds() < 600:
                    needs_fetch = False
            except Exception:
                pass

        if needs_fetch:
            client = OpenSkyClient()
            result = client.fetch_global_states()
            states = []
            source_time = None
            if isinstance(result, tuple):
                for item in result:
                    if isinstance(item, list):
                        states = item
                    elif isinstance(item, (int, float)):
                        source_time = item
            elif isinstance(result, list):
                states = result

            if states:
                saved = save_state_vectors(states, source_time=source_time)
                set_collector_status(
                    running=1,
                    last_success_at=utc_now(),
                    last_fetch_count=len(states),
                    last_error=None,
                )
                return f"Fetched and saved {saved} aircraft"
            return "No states returned from adsb.fi"
        return "Skipped (data is < 10 mins old)"
    except Exception as e:
        logging.exception("Auto-refresh error")
        return f"Error: {e}"

import logging
import csv
import io
import threading
import time
from pathlib import Path
from flask import Flask, jsonify, request, send_from_directory, Response
from config import PROJECT_ROOT, API_DISPLAY_REFRESH_SECONDS, POLL_INTERVAL_SECONDS
from database import (
    init_db, get_collector_status, latest_aircraft, list_anomalies,
    summary, recent_observations, nearest_airports, search_airports,
    airport_runways, update_anomaly_status, flight_history, country_counts, report_rows
)
from airport_loader import load_reference_data

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
app = Flask(__name__, static_folder=None)
FRONTEND_DIR = PROJECT_ROOT / "frontend"

@app.after_request
def add_headers(response):
    response.headers["Cache-Control"] = "no-store"
    return response

@app.get("/")
def index():
    return send_from_directory(FRONTEND_DIR, "index.html")

@app.get("/<path:filename>")
def frontend_files(filename):
    candidate = FRONTEND_DIR / filename
    if candidate.is_file():
        return send_from_directory(FRONTEND_DIR, filename)
    return jsonify({"error": "Not found"}), 404

@app.get("/api/health")
def health():
    status = get_collector_status()
    last_success = status.get("last_success_at")
    is_recent = True
    if last_success:
        try:
            from datetime import datetime, timezone
            if isinstance(last_success, (int, float)):
                dt = datetime.fromtimestamp(last_success, timezone.utc)
            else:
                dt = datetime.fromisoformat(str(last_success))
            is_recent = (datetime.now(timezone.utc) - dt).total_seconds() < max(POLL_INTERVAL_SECONDS * 10, 86400)
        except Exception:
            is_recent = True
    return jsonify({
        "service": "SkyWatch Flight Intelligence",
        "api_status": "online",
        "collector_running": bool(status.get("running")),
        "feed_fresh": is_recent,
        "source": "adsb.fi Open Data",
        "last_attempt_at": status.get("last_attempt_at"),
        "last_success_at": last_success,
        "last_source_time": status.get("last_source_time"),
        "last_fetch_count": status.get("last_fetch_count", 0),
        "last_error": status.get("last_error"),
        "next_attempt_at": status.get("next_attempt_at"),
        "poll_interval_seconds": status.get("poll_interval_seconds", POLL_INTERVAL_SECONDS),
        "display_refresh_seconds": API_DISPLAY_REFRESH_SECONDS,
    })

def ensure_fresh_data():
    maybe_auto_refresh(force=False)

@app.get("/api/aircraft")
def aircraft():
    # Automatically check and fetch fresh data inline if stale
    ensure_fresh_data()
    
    scope = request.args.get("scope", "world").lower()
    if scope not in ("world", "india"):
        return jsonify({"error": "scope must be world or india"}), 400
    limit = request.args.get("limit", 2500, type=int)
    airborne_only = request.args.get("airborne_only", "true").lower() != "false"
    rows = latest_aircraft(scope=scope, limit=limit, airborne_only=airborne_only)
    result = []
    for a in rows:
        def m_to_ft(v):
            return round(float(v) * 3.280839895) if v is not None else None
        def ms_to_kt(v):
            return round(float(v) * 1.943844492, 1) if v is not None else None
        result.append({
            "icao24": a["icao24"], "callsign": a["callsign"],
            "origin_country": a["origin_country"], "latitude": a["latitude"],
            "longitude": a["longitude"], "altitude_ft": m_to_ft(a["baro_altitude_m"]),
            "geo_altitude_ft": m_to_ft(a["geo_altitude_m"]),
            "on_ground": bool(a["on_ground"]) if a["on_ground"] is not None else None,
            "ground_speed_kt": ms_to_kt(a["velocity_ms"]),
            "heading": a["true_track"], "vertical_rate_ms": a["vertical_rate_ms"],
            "squawk": a["squawk"], "last_contact": a["last_contact"],
            "last_seen_at": a["last_seen_at"], "source": a["source"]
        })
    return jsonify({"scope": scope, "count": len(result), "aircraft": result})

@app.get("/api/anomalies")
def anomalies():
    status = request.args.get("status", "open").lower()
    scope = request.args.get("scope", "world").lower()
    if scope not in ("world", "india"):
        return jsonify({"error": "scope must be world or india"}), 400
    return jsonify({"scope": scope, "events": list_anomalies(status, scope, request.args.get("limit", 100, type=int))})

@app.patch("/api/anomalies/<int:anomaly_id>")
def anomaly_update(anomaly_id):
    payload = request.get_json(silent=True) or {}
    status = payload.get("status")
    if not update_anomaly_status(anomaly_id, status):
        return jsonify({"error": "Invalid status or anomaly not found"}), 400
    return jsonify({"updated": True, "id": anomaly_id, "status": status})

@app.get("/api/analytics/summary")
def analytics_summary():
    scope = request.args.get("scope", "world").lower()
    if scope not in ("world", "india"):
        return jsonify({"error": "scope must be world or india"}), 400
    return jsonify({"scope": scope, **summary(scope)})

@app.get("/api/events")
def events():
    return jsonify({"events": recent_observations(request.args.get("limit", 20, type=int))})

@app.get("/api/airports/nearest")
def airports_nearest():
    try:
        lat = float(request.args["lat"])
        lon = float(request.args["lon"])
    except (KeyError, TypeError, ValueError):
        return jsonify({"error": "lat and lon query parameters are required"}), 400
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return jsonify({"error": "coordinates out of range"}), 400
    return jsonify({"airports": nearest_airports(lat, lon, request.args.get("limit", 5, type=int))})

@app.get("/api/airports/search")
def airports_search():
    q = request.args.get("q", "").strip()
    if len(q) < 2:
        return jsonify({"airports": []})
    return jsonify({"airports": search_airports(q, request.args.get("limit", 30, type=int))})

@app.get("/api/airports/<int:airport_id>")
def airport_detail(airport_id):
    from database import connect
    with connect() as conn:
        row = conn.execute("SELECT * FROM airports WHERE id=?", (airport_id,)).fetchone()
    return (jsonify({"airport": dict(row)}), 200) if row else (jsonify({"error": "Airport not found"}), 404)

@app.get("/api/airports/<int:airport_id>/runways")
def airport_runway_list(airport_id):
    return jsonify({"runways": airport_runways(airport_id)})

@app.post("/api/admin/import-airports")
def import_airports():
    # Local academic project endpoint. Do not expose publicly without authentication.
    result = load_reference_data(force=request.args.get("force") == "true")
    return jsonify(result)

@app.get("/api/flights/search")
def flights_search():
    q = request.args.get("q", "").strip().lower()
    scope = request.args.get("scope", "world").lower()
    if scope not in ("world", "india"):
        return jsonify({"error": "scope must be world or india"}), 400
    rows = latest_aircraft(scope=scope, limit=10000, airborne_only=False)
    if q:
        rows = [r for r in rows if q in (r.get("icao24") or "").lower() or q in (r.get("callsign") or "").lower() or q in (r.get("origin_country") or "").lower()]
    return jsonify({"count": len(rows), "aircraft": rows[:500]})

@app.get("/api/flights/<icao24>/history")
def flight_history_api(icao24):
    return jsonify({"icao24": icao24.lower(), "observations": flight_history(icao24, request.args.get("limit", 100, type=int))})

@app.get("/api/airports/countries")
def airport_countries():
    from database import connect
    with connect() as conn:
        rows = conn.execute("SELECT iso_country AS country, COUNT(*) AS airports FROM airports WHERE iso_country IS NOT NULL GROUP BY iso_country ORDER BY airports DESC").fetchall()
    return jsonify({"countries": [dict(r) for r in rows]})

@app.get("/api/analytics/countries")
def analytics_countries():
    scope = request.args.get("scope", "world").lower()
    return jsonify({"countries": country_counts(scope)})

@app.get("/api/reports/export")
def export_report():
    scope = request.args.get("scope", "world").lower()
    kind = request.args.get("kind", "activity").lower()
    if scope not in ("world", "india") or kind not in ("activity", "anomalies"):
        return jsonify({"error": "Invalid report scope or type"}), 400
    rows = report_rows(scope, kind)
    output = io.StringIO()
    fields = list(rows[0].keys()) if rows else (["message"])
    writer = csv.DictWriter(output, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    if rows:
        writer.writerows(rows)
    else:
        writer.writerow({"message": "No records are stored for this selection yet"})
    filename = f"skywatch_{scope}_{kind}.csv"
    return Response(output.getvalue(), mimetype="text/csv", headers={"Content-Disposition": f"attachment; filename={filename}"})

@app.get("/api/config")
def public_config():
    return jsonify({
        "poll_interval_seconds": POLL_INTERVAL_SECONDS,
        "display_refresh_seconds": API_DISPLAY_REFRESH_SECONDS,
        "india_bounds": {"south": 6.0, "north": 37.5, "west": 68.0, "east": 98.0},
        "notes": [
            "India view uses an approximate geographic bounding box, not official FIR boundaries.",
            "Coverage is limited to ten regional areas and is not complete worldwide.",
            "Anomaly events are automated review candidates, not official safety determinations."
        ]
    })

def initialize_services():
    init_db()
    try:
        result = load_reference_data()
        logging.getLogger("skywatch").info("Airport reference import: %s", result)
    except Exception:
        logging.getLogger("skywatch").exception("Airport reference import failed")

initialize_services()
_refresh_lock = threading.Lock()

def _bg_refresh(force=False):
    if not _refresh_lock.acquire(blocking=False):
        return
    try:
        maybe_auto_refresh(force=force)
    finally:
        _refresh_lock.release()

def trigger_async_refresh(force=False):
    if _refresh_lock.locked():
        return "Refresh already in progress"
    threading.Thread(target=_bg_refresh, args=(force,), daemon=True).start()
    return "Refresh started in background"

@app.before_request
def auto_refresh_middleware():
    if request.path.startswith("/api/"):
        trigger_async_refresh(force=False)

@app.route("/cron-refresh")
def cron_refresh():
    msg = trigger_async_refresh(force=True)
    return f"SUCCESS: {msg}", 200
