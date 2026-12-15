import time
import requests

class OpenSkyClient:
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (compatible; SkyWatch-Flight-Intelligence/1.0)",
            "Accept": "application/json",
        })

    @property
    def authenticated(self):
        return True

    def fetch_global_states(self):
        # Multi-sector coverage centered heavily over India and global hubs
        sectors = [
            ("India North (Delhi)", 28.6, 77.2, 250),
            ("India West (Mumbai)", 19.0, 72.8, 250),
            ("India South (Hyderabad/BLR)", 15.3, 78.4, 250),
            ("India East (Kolkata)", 22.5, 88.3, 250),
            ("Middle East", 25.0, 55.0, 250),
            ("Southeast Asia", 1.3, 103.8, 250),
            ("Europe Central", 48.0, 16.0, 250),
            ("North America East", 39.0, -77.0, 250),
            ("East Asia", 35.0, 139.0, 250),
            ("Australia", -33.8, 151.2, 250),
        ]

        all_states_dict = {}
        now_ts = int(time.time())

        for name, lat, lon, dist in sectors:
            try:
                url = f"https://opendata.adsb.fi/api/v3/lat/{lat}/lon/{lon}/dist/{dist}"
                response = self.session.get(url, timeout=10)
                if response.status_code != 200:
                    print(f"[LiveFeed] {name} returned HTTP {response.status_code}")
                    time.sleep(1.0)
                    continue

                payload = response.json()
                aircraft_list = payload.get("ac") or []
                print(f"[LiveFeed] {name}: {len(aircraft_list)} live aircraft")

                for ac in aircraft_list:
                    hex_id = (ac.get("hex") or "").strip().lower()
                    ac_lat = ac.get("lat")
                    ac_lon = ac.get("lon")
                    if not hex_id or ac_lat is None or ac_lon is None:
                        continue

                    callsign = (ac.get("flight") or hex_id.upper()).strip().ljust(8)

                    alt_baro_raw = ac.get("alt_baro")
                    on_ground = (alt_baro_raw == "ground")
                    baro_alt_m = 0.0 if on_ground else (float(alt_baro_raw) * 0.3048 if alt_baro_raw is not None else None)

                    alt_geom_raw = ac.get("alt_geom")
                    geo_alt_m = float(alt_geom_raw) * 0.3048 if alt_geom_raw is not None else baro_alt_m

                    gs_knots = ac.get("gs")
                    velocity_ms = float(gs_knots) * 0.514444 if gs_knots is not None else None

                    track_deg = float(ac["track"]) if ac.get("track") is not None else None

                    baro_rate_fpm = ac.get("baro_rate")
                    v_rate_ms = float(baro_rate_fpm) * 0.00508 if baro_rate_fpm is not None else 0.0

                    squawk = str(ac.get("squawk")) if ac.get("squawk") is not None else None
                    country = ac.get("r") or "India / International"

                    state_vector = [
                        hex_id, callsign, country, now_ts, now_ts,
                        float(ac_lon), float(ac_lat), baro_alt_m, on_ground,
                        velocity_ms, track_deg, v_rate_ms, None, geo_alt_m, squawk, False, 0
                    ]
                    all_states_dict[hex_id] = state_vector

                time.sleep(1.0)

            except Exception as exc:
                print(f"[LiveFeed] Error on {name}: {exc}")
                time.sleep(1.0)
                continue

        print(f"[LiveFeed] Total real aircraft fetched: {len(all_states_dict)}")
        return now_ts, list(all_states_dict.values()), {"X-Rate-Limit-Remaining": "unlimited"}
