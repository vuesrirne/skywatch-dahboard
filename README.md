# SkyWatch — Live Flight Tracking & Aviation Explorer

SkyWatch is a local Flask application that collects live aircraft positions from the adsb.fi open data API, stores observations in SQLite, and serves a browser dashboard.

## Start on Windows

1. Extract the ZIP.
2. Open `SkyWatch_Project/backend`.
3. Double-click `start_windows.bat`.
4. On first launch, the script creates `.venv`, installs dependencies and creates `.env` from `.env.example`.
5. Open **http://127.0.0.1:8000** in Chrome. Keep the terminal open while collecting data.

## Data source

Live aircraft data comes from the adsb.fi open data API (https://opendata.adsb.fi) and needs no API key. Reference airport and runway data comes from the CSV files in `data/`.

## What works

- Overview and live map, with Worldwide and approximate India geographic-bounds filters.
- Background adsb.fi collector (ten regional areas) and SQLite snapshot/history storage.
- Flight Explorer search by callsign, ICAO24 or country, plus aircraft detail and locally stored history.
- Infrastructure Explorer airport search by airport name, municipality, ident, ICAO or IATA code; runway details are available where the reference CSV has them.
- Airport and runway reference data import from `data/airports.csv` and `data/runways.csv`.
- Airport Intelligence and nearest-airport APIs.
- Anomaly register with open/reviewed/resolved status. Anomaly candidates are automated review signals, not official safety determinations.
- Analytics summary, country counts, and CSV exports of stored flight observations or anomaly records.

## Important live-data limits

- SkyWatch displays aircraft that adsb.fi reports for its ten regional areas (India, Middle East, Southeast Asia, Europe, North America East, East Asia and Australia). Receiver coverage is not complete, and no application can promise every aircraft in every country.
- The browser refreshes the local snapshot every 20 seconds. Data refreshes in the background when API requests find stored data older than 10 minutes, and the `/cron-refresh` route forces a refresh.
- adsb.fi rate limits and API terms can change. Keep the refresh interval conservative.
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

- **API key:** no key is needed for adsb.fi, and the map uses CARTO tiles, so no separate map key is needed either.
- **Backend unavailable:** run `backend/start_windows.bat` and leave its terminal open.
- **Feed delayed:** check `/api/health` for `last_error`, then check internet connectivity, adsb.fi access and rate limits.
- **No aircraft:** wait for the first successful collector cycle; confirm `last_fetch_count` and `last_success_at` at `/api/health`. Some aircraft may have no position and therefore cannot appear on the map.
- **Airport search empty:** verify that `data/airports.csv` and `data/runways.csv` are present. Startup imports them into the local SQLite database.
