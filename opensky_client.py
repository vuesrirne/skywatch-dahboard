import time
import requests
from config import (
    OPENSKY_BASE_URL, OPENSKY_TOKEN_URL, OPENSKY_CLIENT_ID,
    OPENSKY_CLIENT_SECRET, REQUEST_TIMEOUT_SECONDS
)

class OpenSkyClient:
    def __init__(self):
        self.session = requests.Session()
        self.token = None
        self.token_expires_at = 0

    @property
    def authenticated(self):
        return bool(OPENSKY_CLIENT_ID and OPENSKY_CLIENT_SECRET)

    def _get_token(self, force=False):
        if not self.authenticated:
            return None
        if not force and self.token and time.time() < self.token_expires_at - 45:
            return self.token
        response = self.session.post(
            OPENSKY_TOKEN_URL,
            data={
                "grant_type": "client_credentials",
                "client_id": OPENSKY_CLIENT_ID,
                "client_secret": OPENSKY_CLIENT_SECRET,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        payload = response.json()
        self.token = payload["access_token"]
        self.token_expires_at = time.time() + int(payload.get("expires_in", 1800))
        return self.token

    def fetch_global_states(self):
        headers = {}
        if self.authenticated:
            headers["Authorization"] = f"Bearer {self._get_token()}"
        response = self.session.get(
            f"{OPENSKY_BASE_URL}/states/all",
            headers=headers,
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        if response.status_code == 401 and self.authenticated:
            headers["Authorization"] = f"Bearer {self._get_token(force=True)}"
            response = self.session.get(
                f"{OPENSKY_BASE_URL}/states/all",
                headers=headers,
                timeout=REQUEST_TIMEOUT_SECONDS,
            )
        if response.status_code == 429:
            retry = response.headers.get("X-Rate-Limit-Retry-After-Seconds") or response.headers.get("Retry-After")
            error = RuntimeError(f"OpenSky rate limit reached. Retry-after: {retry or 'not supplied'} seconds.")
            error.retry_after = int(retry) if retry and str(retry).isdigit() else None
            raise error
        response.raise_for_status()
        payload = response.json()
        return payload.get("time"), payload.get("states") or [], response.headers
