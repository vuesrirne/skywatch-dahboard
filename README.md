# SkyWatch backend

## What this backend does
- Runs a continuous OpenSky state-vector collector in a background thread.
- Stores the latest aircraft states and timestamped observations in SQLite.
- Creates explainable anomaly review events for selected data patterns.
- Supports worldwide and approximate India-airspace views.
- Imports the supplied airport and runway CSV files into SQLite.
- Provides REST endpoints consumed by the SkyWatch frontend.
- Serves the frontend and API together on port 8000.

## Important live-data limitations
OpenSky provides crowdsourced ADS-B/state-vector coverage, not a guaranteed complete list of every aircraft worldwide. Coverage varies by receiver availability, aircraft equipment and location. The REST API has request-credit limits. This project defaults to a 15-minute global collection interval, which is deliberately conservative for anonymous access. A faster interval may be configured only after checking the current account quota and API policy.

The frontend refresh interval is separate from the collector interval. Refreshing the website every 20 seconds reads the latest locally stored snapshot; it does not make a new OpenSky request every 20 seconds.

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

## OpenSky credentials (optional but recommended)
1. Create an API client in your OpenSky account.
2. Copy `backend/.env.example` to `backend/.env`.
3. Put the API client ID and secret in `backend/.env`.
4. Restart SkyWatch.

Never commit or share `.env`. OAuth2 access tokens are refreshed automatically. The API client secret is kept on the backend and is never sent to the browser.

Without credentials, SkyWatch attempts anonymous access subject to the current anonymous limits. If OpenSky rate-limits the collector, the backend records the error and waits before retrying.

## API endpoints
- `GET /api/health`
- `GET /api/config`
- `GET /api/aircraft?scope=world|india&limit=2500`
- `GET /api/anomalies?scope=world|india&status=open|reviewed|resolved|all`
- `PATCH /api/anomalies/<id>` with `{"status":"reviewed"}` or `{"status":"resolved"}`
- `GET /api/analytics/summary?scope=world|india`
- `GET /api/events?limit=20`
- `GET /api/airports/nearest?lat=17.4&lon=78.4&limit=5`
- `GET /api/airports/search?q=Hyderabad`
- `GET /api/airports/<airport_id>/runways`

`POST /api/admin/import-airports` re-imports airport reference data. Do not expose this endpoint publicly without adding authentication.

## Deployment for 24/7 access
Local operation stops if the computer sleeps, shuts down, loses power/internet or the terminal process is closed. For genuine public 24/7 availability:
- Deploy this service to an always-on server/VM/container host.
- Configure persistent disk storage for `data/skywatch.db`.
- Set OpenSky credentials as server environment secrets.
- Configure a process manager/container restart policy and health checks.
- Use HTTPS and add authentication/rate limiting before making admin actions public.
- Ensure the host's outbound network policy permits OpenSky API access. OpenSky notes that some hyperscaler IP ranges may be blocked.

## Database
SQLite is used to keep the project easy to run locally. It persists across restarts. For larger multi-user deployments, migrate the storage layer to PostgreSQL and use a dedicated worker/queue. The frontend and API contracts can remain similar.
