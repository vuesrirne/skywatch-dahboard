import csv
from pathlib import Path
from database import connect
from config import DATA_DIR

def _float(value):
    try:
        return float(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None

def _int(value):
    try:
        return int(float(value)) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None

def load_reference_data(force=False):
    airports_file = DATA_DIR / "airports.csv"
    runways_file = DATA_DIR / "runways.csv"
    if not airports_file.exists() or not runways_file.exists():
        return {"loaded": False, "reason": "Airport or runway CSV is missing."}

    with connect() as conn:
        existing_airports = conn.execute("SELECT COUNT(*) FROM airports").fetchone()[0]
        existing_runways = conn.execute("SELECT COUNT(*) FROM runways").fetchone()[0]
        if existing_airports and existing_runways and not force:
            return {"loaded": False, "reason": "Reference data already indexed.",
                    "airports": existing_airports, "runways": existing_runways}
        if force:
            conn.execute("DELETE FROM runways")
            conn.execute("DELETE FROM airports")

        airport_rows = []
        with airports_file.open("r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            for r in reader:
                airport_rows.append((
                    _int(r.get("id")), r.get("ident"), r.get("type"), r.get("name"),
                    _float(r.get("latitude_deg")), _float(r.get("longitude_deg")),
                    _float(r.get("elevation_ft")), r.get("iso_country"),
                    r.get("municipality"), r.get("icao_code"), r.get("iata_code"),
                    r.get("scheduled_service")
                ))
                if len(airport_rows) >= 5000:
                    conn.executemany("""INSERT OR REPLACE INTO airports
                        (id,ident,airport_type,name,latitude,longitude,elevation_ft,
                         iso_country,municipality,icao_code,iata_code,scheduled_service)
                        VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""", airport_rows)
                    airport_rows.clear()
        if airport_rows:
            conn.executemany("""INSERT OR REPLACE INTO airports
                (id,ident,airport_type,name,latitude,longitude,elevation_ft,
                 iso_country,municipality,icao_code,iata_code,scheduled_service)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""", airport_rows)

        runway_rows = []
        with runways_file.open("r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            for r in reader:
                runway_rows.append((
                    _int(r.get("id")), _int(r.get("airport_ref")), r.get("airport_ident"),
                    _float(r.get("length_ft")), _float(r.get("width_ft")), r.get("surface"),
                    _int(r.get("lighted")), _int(r.get("closed")), r.get("le_ident"), r.get("he_ident")
                ))
                if len(runway_rows) >= 5000:
                    conn.executemany("""INSERT OR REPLACE INTO runways
                        (id,airport_ref,airport_ident,length_ft,width_ft,surface,lighted,closed,le_ident,he_ident)
                        VALUES (?,?,?,?,?,?,?,?,?,?)""", runway_rows)
                    runway_rows.clear()
        if runway_rows:
            conn.executemany("""INSERT OR REPLACE INTO runways
                (id,airport_ref,airport_ident,length_ft,width_ft,surface,lighted,closed,le_ident,he_ident)
                VALUES (?,?,?,?,?,?,?,?,?,?)""", runway_rows)

        ac = conn.execute("SELECT COUNT(*) FROM airports").fetchone()[0]
        rw = conn.execute("SELECT COUNT(*) FROM runways").fetchone()[0]
    return {"loaded": True, "airports": ac, "runways": rw}
