# SkyWatch backend

## What this backend does
- Fetches live aircraft positions from the adsb.fi open data API (ten regional areas), in a background thread when run locally and on demand on the hosted site.
- Stores the latest aircraft states and timestamped observations in SQLite.
- Creates explainable anomaly review events for selected data patterns.
- Supports worldwide and approximate India-airspace views.
- Imports the supplied airport and runway CSV files into SQLite.
- Provides REST endpoints consumed by the SkyWatch frontend.
- Serves the frontend and API together on port 8000.

## Important live-data limitations
adsb.fi provides crowdsourced ADS-B coverage, not a guaranteed complete list of every aircraft. Coverage varies by receiver availability, aircraft equipment and location, and this project queries ten regional areas rather than the whole globe. The local collector defaults to a 15-minute interval; on the hosted site, data older than 10 minutes is refreshed when API requests arrive, and `/cron-refresh` forces a refresh.

The frontend refresh interval is separate from the collector interval. Refreshing the website every 20 seconds reads the latest locally stored snapshot; it does not make a new provider request every 20 seconds.

The India scope is a geographic bounding box approximation, not an official FIR or national boundary polygon. Aircraft positions in nearby border areas may be included.

Automated anomaly results are candidate data-quality/behaviour signals for educational review. They are not certified aviation safety alerts, and the system must not be used for operational flight decisions. A reported squawk code is a transponder observation, not independent confirmation of an emergency.

## Windows setup
1. Extract the complete `SkyWatch_Project` folder.
2. Open the folder in VS Code.
3. Double-click `backend/start_windows.bat`, or run it from a terminal.
4. Open http://127.0.0.1:8000
5. The first start imports airport/runway CSVs. This can take a little time.
6. Keep the terminal and computer running for local continuous collection.

The batch file creates a virtual environment and installs dependencies. If Python's launcher `py` is unavailable, create the venv manually with `python -m venv .venv`.

## Data source
The live feed (adsb.fi) needs no API key. If the provider rate-limits the collector, the backend records the error and retries later. The OpenSky credential settings in `.env.example` belong to the original `config.py` and are not used by the current `opensky_client.py`.

Local operation stops if the computer sleeps, shuts down, loses power/internet or the terminal process is closed. For genuine public 24/7 availability:
- Deploy this service to an always-on server/VM/container host.
- Configure persistent disk storage for `data/skywatch.db`.
- Configure a process manager/container restart policy and health checks.
- Use HTTPS and add authentication/rate limiting before making admin actions public.
- Ensure the host's outbound network policy permits access to the adsb.fi API.

## Database
SQLite is used to keep the project easy to run locally. It persists across restarts. For larger multi-user deployments, migrate the storage layer to PostgreSQL and use a dedicated worker/queue. The frontend and API contracts can remain similar.
