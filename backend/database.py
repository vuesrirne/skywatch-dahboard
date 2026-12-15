import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from config import DB_PATH

SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS aircraft (
    icao24 TEXT PRIMARY KEY,
    callsign TEXT,
    origin_country TEXT,
    last_contact INTEGER,
    time_position INTEGER,
    longitude REAL,
    latitude REAL,
    baro_altitude_m REAL,
    geo_altitude_m REAL,
    on_ground INTEGER,
    velocity_ms REAL,
    true_track REAL,
    vertical_rate_ms REAL,
    squawk TEXT,
    position_source INTEGER,
    current_state_json TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'opensky'
);
CREATE INDEX IF NOT EXISTS idx_aircraft_last_seen ON aircraft(last_seen_at);
CREATE INDEX IF NOT EXISTS idx_aircraft_position ON aircraft(latitude, longitude);

CREATE TABLE IF NOT EXISTS observations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    icao24 TEXT NOT NULL,
    callsign TEXT,
    observed_at INTEGER NOT NULL,
    received_at TEXT NOT NULL,
    longitude REAL,
    latitude REAL,
    baro_altitude_m REAL,
    geo_altitude_m REAL,
    on_ground INTEGER,
    velocity_ms REAL,
    true_track REAL,
    vertical_rate_ms REAL,
    squawk TEXT,
    origin_country TEXT,
    source TEXT NOT NULL DEFAULT 'opensky',
    UNIQUE(icao24, observed_at, source)
);
CREATE INDEX IF NOT EXISTS idx_observations_aircraft_time
    ON observations(icao24, observed_at DESC);
CREATE INDEX IF NOT EXISTS idx_observations_received
    ON observations(received_at DESC);

CREATE TABLE IF NOT EXISTS anomalies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    icao24 TEXT NOT NULL,
    callsign TEXT,
    category TEXT NOT NULL,
    severity TEXT NOT NULL,
    title TEXT NOT NULL,
    explanation TEXT NOT NULL,
    observed_value TEXT,
    reference_value TEXT,
    observed_at INTEGER,
    created_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',
    source TEXT NOT NULL DEFAULT 'opensky',
    dedupe_key TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_anomalies_status_time
    ON anomalies(status, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_anomalies_aircraft
    ON anomalies(icao24, created_at DESC);

CREATE TABLE IF NOT EXISTS airports (
    id INTEGER PRIMARY KEY,
    ident TEXT,
    airport_type TEXT,
    name TEXT,
    latitude REAL,
    longitude REAL,
    elevation_ft REAL,
    iso_country TEXT,
    municipality TEXT,
    icao_code TEXT,
    iata_code TEXT,
    scheduled_service TEXT
);
CREATE INDEX IF NOT EXISTS idx_airports_ident ON airports(ident);
CREATE INDEX IF NOT EXISTS idx_airports_codes ON airports(icao_code, iata_code);
CREATE INDEX IF NOT EXISTS idx_airports_coords ON airports(latitude, longitude);

CREATE TABLE IF NOT EXISTS runways (
    id INTEGER PRIMARY KEY,
    airport_ref INTEGER,
    airport_ident TEXT,
    length_ft REAL,
    width_ft REAL,
    surface TEXT,
    lighted INTEGER,
    closed INTEGER,
    le_ident TEXT,
    he_ident TEXT
);
CREATE INDEX IF NOT EXISTS idx_runways_airport_ref ON runways(airport_ref);
CREATE INDEX IF NOT EXISTS idx_runways_airport_ident ON runways(airport_ident);

CREATE TABLE IF NOT EXISTS collector_status (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    running INTEGER NOT NULL DEFAULT 0,
    last_attempt_at TEXT,
    last_success_at TEXT,
    last_source_time INTEGER,
    last_fetch_count INTEGER NOT NULL DEFAULT 0,
    last_error TEXT,
    next_attempt_at TEXT,
    source_name TEXT NOT NULL DEFAULT 'OpenSky Network',
    poll_interval_seconds INTEGER NOT NULL DEFAULT 900
);
INSERT OR IGNORE INTO collector_status(id, running) VALUES (1, 0);
"""

def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=30000")
    return conn

def init_db():
    with connect() as conn:
        conn.executescript(SCHEMA)

def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def set_collector_status(**values):
    allowed = {
        "running", "last_attempt_at", "last_success_at", "last_source_time",
        "last_fetch_count", "last_error", "next_attempt_at", "poll_interval_seconds"
    }
    fields = [(k, v) for k, v in values.items() if k in allowed]
    if not fields:
        return
    sql = "UPDATE collector_status SET " + ", ".join(f"{k}=?" for k, _ in fields) + " WHERE id=1"
    with connect() as conn:
        conn.execute(sql, [v for _, v in fields])

def get_collector_status():
    with connect() as conn:
        row = conn.execute("SELECT * FROM collector_status WHERE id=1").fetchone()
        count = conn.execute("SELECT COUNT(*) FROM observations").fetchone()[0]
        latest = conn.execute("SELECT MAX(observed_at) FROM observations").fetchone()[0]
    
    status = dict(row) if row else {"running": 0, "last_success_at": None, "last_fetch_count": 0, "last_error": None}
    if count > 0:
        status["running"] = 1
        status["last_fetch_count"] = count
        if latest:
            status["last_success_at"] = latest
    return status

def save_state_vectors(states, source_time=None):
    """Persist latest state plus de-duplicated observations. Returns parsed state dicts."""
    now = utc_now()
    parsed = []
    with connect() as conn:
        for raw in states or []:
            if not raw or len(raw) < 17:
                continue
            icao24 = (raw[0] or "").strip().lower()
            if not icao24:
                continue
            state = {
                "icao24": icao24,
                "callsign": (raw[1] or "").strip() or None,
                "origin_country": raw[2],
                "time_position": raw[3],
                "last_contact": raw[4],
                "longitude": raw[5],
                "latitude": raw[6],
                "baro_altitude_m": raw[7],
                "on_ground": bool(raw[8]) if raw[8] is not None else None,
                "velocity_ms": raw[9],
                "true_track": raw[10],
                "vertical_rate_ms": raw[11],
                "geo_altitude_m": raw[13],
                "squawk": str(raw[14]).strip() if raw[14] is not None else None,
                "position_source": raw[16],
                "source": "opensky",
            }
            state["current_state_json"] = json.dumps(state, separators=(",", ":"))
            state["last_seen_at"] = now
            parsed.append(state)

            conn.execute("""
                INSERT INTO aircraft (
                    icao24,callsign,origin_country,last_contact,time_position,longitude,latitude,
                    baro_altitude_m,geo_altitude_m,on_ground,velocity_ms,true_track,vertical_rate_ms,
                    squawk,position_source,current_state_json,last_seen_at,source
                ) VALUES (
                    :icao24,:callsign,:origin_country,:last_contact,:time_position,:longitude,:latitude,
                    :baro_altitude_m,:geo_altitude_m,:on_ground,:velocity_ms,:true_track,:vertical_rate_ms,
                    :squawk,:position_source,:current_state_json,:last_seen_at,:source
                )
                ON CONFLICT(icao24) DO UPDATE SET
                    callsign=excluded.callsign,
                    origin_country=excluded.origin_country,
                    last_contact=excluded.last_contact,
                    time_position=excluded.time_position,
                    longitude=excluded.longitude,
                    latitude=excluded.latitude,
                    baro_altitude_m=excluded.baro_altitude_m,
                    geo_altitude_m=excluded.geo_altitude_m,
                    on_ground=excluded.on_ground,
                    velocity_ms=excluded.velocity_ms,
                    true_track=excluded.true_track,
                    vertical_rate_ms=excluded.vertical_rate_ms,
                    squawk=excluded.squawk,
                    position_source=excluded.position_source,
                    current_state_json=excluded.current_state_json,
                    last_seen_at=excluded.last_seen_at,
                    source=excluded.source
            """, state)

            observed_at = state["last_contact"] or state["time_position"] or source_time
            if observed_at:
                conn.execute("""
                    INSERT OR IGNORE INTO observations (
                        icao24,callsign,observed_at,received_at,longitude,latitude,
                        baro_altitude_m,geo_altitude_m,on_ground,velocity_ms,true_track,
                        vertical_rate_ms,squawk,origin_country,source
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """, (
                    icao24, state["callsign"], int(observed_at), now,
                    state["longitude"], state["latitude"], state["baro_altitude_m"],
                    state["geo_altitude_m"], int(state["on_ground"]) if state["on_ground"] is not None else None,
                    state["velocity_ms"], state["true_track"], state["vertical_rate_ms"],
                    state["squawk"], state["origin_country"], "opensky"
                ))
    return parsed

def latest_aircraft(scope="world", limit=2500, airborne_only=True):
    sql = "SELECT * FROM aircraft WHERE 1=1"
    params = []
    if airborne_only:
        sql += " AND (on_ground=0 OR on_ground IS NULL)"
    if scope == "india":
        from config import INDIA_BOUNDS
        sql += " AND latitude BETWEEN ? AND ? AND longitude BETWEEN ? AND ?"
        params.extend([INDIA_BOUNDS["lamin"], INDIA_BOUNDS["lamax"],
                       INDIA_BOUNDS["lomin"], INDIA_BOUNDS["lomax"]])
    sql += " ORDER BY COALESCE(last_contact,0) DESC LIMIT ?"
    params.append(max(1, min(int(limit), 10000)))
    with connect() as conn:
        rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

def previous_observation(icao24):
    with connect() as conn:
        row = conn.execute("""
            SELECT * FROM observations WHERE icao24=?
            ORDER BY observed_at DESC, id DESC LIMIT 1
        """, (icao24,)).fetchone()
        return dict(row) if row else None

def insert_anomaly(event):
    with connect() as conn:
        # Avoid repeating the same unresolved category for an aircraft on every poll.
        existing = conn.execute("""
            SELECT id FROM anomalies
            WHERE icao24=? AND category=? AND status='open'
              AND created_at >= datetime('now','-30 minutes')
            LIMIT 1
        """, (event["icao24"], event["category"])).fetchone()
        if existing:
            return False
        conn.execute("""
            INSERT INTO anomalies (
                icao24,callsign,category,severity,title,explanation,observed_value,
                reference_value,observed_at,created_at,status,source,dedupe_key
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (
            event["icao24"], event.get("callsign"), event["category"], event["severity"],
            event["title"], event["explanation"], event.get("observed_value"),
            event.get("reference_value"), event.get("observed_at"), utc_now(),
            "open", "opensky", event["dedupe_key"]
        ))
        return True

def list_anomalies(status="open", scope="world", limit=100):
    sql = """SELECT a.* FROM anomalies a WHERE 1=1"""
    params = []
    if status and status != "all":
        sql += " AND a.status=?"
        params.append(status)
    if scope == "india":
        from config import INDIA_BOUNDS
        sql += """ AND EXISTS (
            SELECT 1 FROM aircraft f WHERE f.icao24=a.icao24
            AND f.latitude BETWEEN ? AND ? AND f.longitude BETWEEN ? AND ?
        )"""
        params.extend([INDIA_BOUNDS["lamin"], INDIA_BOUNDS["lamax"],
                       INDIA_BOUNDS["lomin"], INDIA_BOUNDS["lomax"]])
    sql += " ORDER BY a.created_at DESC LIMIT ?"
    params.append(max(1, min(int(limit), 1000)))
    with connect() as conn:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]

def update_anomaly_status(anomaly_id, status):
    if status not in ("open", "reviewed", "resolved"):
        return False
    with connect() as conn:
        cur = conn.execute("UPDATE anomalies SET status=? WHERE id=?", (status, anomaly_id))
        return cur.rowcount > 0

def summary(scope="world"):
    aircraft = latest_aircraft(scope=scope, limit=10000, airborne_only=False)
    airborne = [a for a in aircraft if a["on_ground"] == 0]
    fresh_cutoff = int(__import__("time").time()) - 600
    fresh = [a for a in aircraft if (a["last_contact"] or 0) >= fresh_cutoff]
    with connect() as conn:
        open_count = conn.execute("SELECT COUNT(*) FROM anomalies WHERE status='open'").fetchone()[0]
        if scope == "india":
            b = __import__("config").INDIA_BOUNDS
            open_count = conn.execute("""
                SELECT COUNT(*) FROM anomalies a JOIN aircraft f ON f.icao24=a.icao24
                WHERE a.status='open' AND f.latitude BETWEEN ? AND ? AND f.longitude BETWEEN ? AND ?
            """, (b["lamin"], b["lamax"], b["lomin"], b["lomax"])).fetchone()[0]
        obs_count = conn.execute("SELECT COUNT(*) FROM observations").fetchone()[0]
        airport_count = conn.execute("SELECT COUNT(*) FROM airports").fetchone()[0]
        runway_count = conn.execute("SELECT COUNT(*) FROM runways").fetchone()[0]
    return {
        "aircraft_in_view": len(aircraft),
        "airborne": len(airborne),
        "active_anomalies": open_count,
        "fresh_aircraft_10m": len(fresh),
        "observations_stored": obs_count,
        "airports_indexed": airport_count,
        "runways_indexed": runway_count,
    }

def recent_observations(limit=20):
    with connect() as conn:
        rows = conn.execute("""
            SELECT icao24,callsign,origin_country,observed_at,latitude,longitude,
                   baro_altitude_m,velocity_ms,true_track,squawk
            FROM observations ORDER BY observed_at DESC LIMIT ?
        """, (max(1, min(int(limit), 200)),)).fetchall()
        return [dict(r) for r in rows]

def nearest_airports(lat, lon, limit=5):
    import math
    limit = max(1, min(int(limit), 20))
    # Pre-filter a broad rectangular window, then calculate exact great-circle distance.
    lat_delta = 8.0
    lon_delta = min(30.0, 8.0 / max(0.15, math.cos(math.radians(float(lat)))))
    with connect() as conn:
        rows = conn.execute("""
            SELECT id,ident,airport_type,name,latitude,longitude,elevation_ft,
                   iso_country,municipality,icao_code,iata_code
            FROM airports
            WHERE latitude BETWEEN ? AND ? AND longitude BETWEEN ? AND ?
        """, (lat-lat_delta, lat+lat_delta, lon-lon_delta, lon+lon_delta)).fetchall()
        if len(rows) < limit:
            rows = conn.execute("""
                SELECT id,ident,airport_type,name,latitude,longitude,elevation_ft,
                       iso_country,municipality,icao_code,iata_code
                FROM airports WHERE latitude IS NOT NULL AND longitude IS NOT NULL
            """).fetchall()
    R = 6371.0
    result = []
    p1 = math.radians(float(lat))
    for row in rows:
        if row["latitude"] is None or row["longitude"] is None:
            continue
        p2 = math.radians(row["latitude"])
        dlat = p2-p1
        dlon = math.radians(row["longitude"]-float(lon))
        a = math.sin(dlat/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(dlon/2)**2
        distance = 2*R*math.atan2(math.sqrt(a), math.sqrt(1-a))
        item = dict(row)
        item["distance_km"] = round(distance, 2)
        result.append(item)
    result.sort(key=lambda x: x["distance_km"])
    return result[:limit]

def search_airports(query, limit=30):
    q = f"%{query.strip()}%"
    with connect() as conn:
        rows = conn.execute("""
            SELECT id,ident,airport_type,name,latitude,longitude,elevation_ft,
                   iso_country,municipality,icao_code,iata_code
            FROM airports
            WHERE name LIKE ? OR municipality LIKE ? OR ident LIKE ? OR icao_code LIKE ? OR iata_code LIKE ?
            ORDER BY CASE WHEN ident=? OR icao_code=? OR iata_code=? THEN 0 ELSE 1 END,
                     name LIMIT ?
        """, (q,q,q,q,q,query.upper(),query.upper(),query.upper(),max(1,min(limit,100)))).fetchall()
        return [dict(r) for r in rows]

def airport_runways(airport_id):
    with connect() as conn:
        rows = conn.execute("""
            SELECT * FROM runways
            WHERE airport_ref=? OR airport_ident=(
                SELECT ident FROM airports WHERE id=?
            )
            ORDER BY length_ft DESC
        """, (airport_id, airport_id)).fetchall()
        return [dict(r) for r in rows]

def flight_history(icao24, limit=100):
    with connect() as conn:
        rows = conn.execute("""SELECT * FROM observations WHERE icao24=? ORDER BY observed_at DESC LIMIT ?""",
                             (icao24.lower(), max(1, min(int(limit), 1000)))).fetchall()
        return [dict(r) for r in rows]

def country_counts(scope='world'):
    sql = "SELECT origin_country AS country, COUNT(*) AS aircraft FROM aircraft WHERE origin_country IS NOT NULL"
    params=[]
    if scope == 'india':
        from config import INDIA_BOUNDS
        sql += " AND latitude BETWEEN ? AND ? AND longitude BETWEEN ? AND ?"
        params=[INDIA_BOUNDS['lamin'], INDIA_BOUNDS['lamax'], INDIA_BOUNDS['lomin'], INDIA_BOUNDS['lomax']]
    sql += " GROUP BY origin_country ORDER BY aircraft DESC LIMIT 30"
    with connect() as conn:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]

def report_rows(scope='world', kind='activity', limit=10000):
    if kind == 'anomalies':
        return list_anomalies('all', scope, min(limit,10000))
    sql = "SELECT icao24,callsign,origin_country,observed_at,latitude,longitude,baro_altitude_m,velocity_ms,true_track,squawk FROM observations"
    params=[]
    if scope == 'india':
        from config import INDIA_BOUNDS
        sql += " WHERE latitude BETWEEN ? AND ? AND longitude BETWEEN ? AND ?"
        params=[INDIA_BOUNDS['lamin'],INDIA_BOUNDS['lamax'],INDIA_BOUNDS['lomin'],INDIA_BOUNDS['lomax']]
    sql += " ORDER BY observed_at DESC LIMIT ?"
    params.append(max(1,min(int(limit),50000)))
    with connect() as conn:
        return [dict(r) for r in conn.execute(sql,params).fetchall()]
