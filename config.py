import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env")

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "data"
DB_PATH = Path(os.getenv("SKYWATCH_DB_PATH", PROJECT_ROOT / "data" / "skywatch.db"))

OPENSKY_BASE_URL = "https://opensky-network.org/api"
OPENSKY_TOKEN_URL = "https://auth.opensky-network.org/auth/realms/opensky-network/protocol/openid-connect/token"
OPENSKY_CLIENT_ID = os.getenv("OPENSKY_CLIENT_ID", "").strip()
OPENSKY_CLIENT_SECRET = os.getenv("OPENSKY_CLIENT_SECRET", "").strip()

# Anonymous global /states/all requests have a limited daily credit allowance.
# 900 seconds (15 minutes) is a conservative default for the documented
# anonymous allowance when a global request costs four credits.
POLL_INTERVAL_SECONDS = max(60, int(os.getenv("POLL_INTERVAL_SECONDS", "900")))
API_DISPLAY_REFRESH_SECONDS = max(10, int(os.getenv("API_DISPLAY_REFRESH_SECONDS", "20")))
STALE_AFTER_SECONDS = max(120, int(os.getenv("STALE_AFTER_SECONDS", "600")))
REQUEST_TIMEOUT_SECONDS = max(5, int(os.getenv("REQUEST_TIMEOUT_SECONDS", "30")))

# Approximate geographic bounds for an India map view, not official FIR boundaries.
INDIA_BOUNDS = {
    "lamin": 6.0,
    "lamax": 37.5,
    "lomin": 68.0,
    "lomax": 98.0,
}
