# SkyWatch — Live Flight Tracking & Aviation Explorer

SkyWatch is a local Flask application that collects aircraft state vectors from the OpenSky Network, stores observations in SQLite, and serves a browser dashboard.

## Start on Windows

1. Extract the ZIP.
2. Open `SkyWatch_Project/backend`.
3. Double-click `start_windows.bat`.
4. On first launch, the script creates `.venv`, installs dependencies and creates `.env` from `.env.example`.
5. Open **http://127.0.0.1:8000** in Chrome. Keep the terminal open while collecting data.

## OpenSky credentials (recommended)

Create OpenSky API credentials in your OpenSky account, then edit `backend/.env`:

```
OPENSKY_CLIENT_ID=your_client_id
OPENSKY_CLIENT_SECRET=your_client_secret
POLL_INTERVAL_SECONDS=900
```

Restart SkyWatch after changing `.env`. Credentials stay on the backend and are never sent to the browser. Anonymous access may work within OpenSky's current limits, but authenticated access is recommended. Do not paste credentials into frontend JavaScript or share your `.env` file.

## What works

- Overview and live map, with Worldwide and approximate India geographic-bounds filters.
- Background OpenSky collector and SQLite snapshot/history storage.
- Flight Explorer search by callsign, ICAO24 or country, plus aircraft detail and locally stored history.
- Infrastructure Explorer airport search by airport name, municipality, ident, ICAO or IATA code; runway details are available where the reference CSV has them.
- Airport and runway reference data import from `data/airports.csv` and `data/runways.csv`.
- Airport Intelligence and nearest-airport APIs.
- Anomaly register with open/reviewed/resolved status. Anomaly candidates are automated review signals, not official safety determinations.
- Analytics summary, country counts, and CSV exports of stored flight observations or anomaly records.

## Important live-data limits

- SkyWatch displays aircraft that OpenSky actually reports. Receiver coverage is not complete, and no application can promise every aircraft in every country.
- The browser refreshes the local snapshot every 20 seconds. The collector polls OpenSky on its own schedule (15 minutes by default), so browser refresh does not force a new provider request.
- OpenSky rate limits and API access rules can change. Keep the polling interval conservative; do not set it to a few seconds for global requests.
- The India filter is an approximate geographic bounding box, not an official airspace/FIR boundary.
- Flight history begins accumulating only after SkyWatch starts collecting. It cannot recreate past tracks that were never stored.
- A local collector runs only while this computer and the backend process are running. For 24/7 service, host the backend on an always-on server.
- Map tiles need internet access. The included CARTO/Leaflet map does not require a Google Maps API key.

## Useful endpoints

- `/api/health`
- `/api/aircraft?scope=world` or `?scope=india`
- `/api/flights/search?q=...`
- `/api/flights/<icao24>/history`
- `/api/airports/search?q=...`
- `/api/airports/<id>/runways`
- `/api/analytics/summary?scope=world`
- `/api/analytics/countries?scope=world`
- `/api/reports/export?scope=world&kind=activity`

## Troubleshooting

- **API key required:** OpenSky credentials belong in `backend/.env`; the map uses CARTO tiles and does not need a separate map key.
- **Backend unavailable:** run `backend/start_windows.bat` and leave its terminal open.
- **Feed delayed:** check `/api/health` for `last_error`, then check internet connectivity, OpenSky access and rate limits.
- **No aircraft:** wait for the first successful collector cycle; confirm `last_fetch_count` and `last_success_at` at `/api/health`. Some aircraft may have no position and therefore cannot appear on the map.
- **Airport search empty:** verify that `data/airports.csv` and `data/runways.csv` are present. Startup imports them into the local SQLite database.
