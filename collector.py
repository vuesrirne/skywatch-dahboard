import logging
import threading
import time
from datetime import datetime, timezone, timedelta
from config import POLL_INTERVAL_SECONDS
from database import init_db, save_state_vectors, set_collector_status, utc_now
from opensky_client import OpenSkyClient
from anomaly_engine import evaluate_state

log = logging.getLogger("skywatch.collector")

def collector_loop(stop_event=None):
    stop_event = stop_event or threading.Event()
    client = OpenSkyClient()
    init_db()
    set_collector_status(running=1, poll_interval_seconds=POLL_INTERVAL_SECONDS, last_error=None)
    log.info("SkyWatch collector started. Poll interval: %s seconds. Authenticated: %s",
             POLL_INTERVAL_SECONDS, client.authenticated)

    while not stop_event.is_set():
        started = time.time()
        set_collector_status(running=1, last_attempt_at=utc_now(), last_error=None)
        try:
            source_time, states, headers = client.fetch_global_states()
            parsed = save_state_vectors(states, source_time)
            new_events = 0
            for state in parsed:
                try:
                    new_events += len(evaluate_state(state))
                except Exception:
                    log.exception("Anomaly evaluation failed for %s", state.get("icao24"))
            next_at = datetime.now(timezone.utc) + timedelta(seconds=POLL_INTERVAL_SECONDS)
            set_collector_status(
                running=1,
                last_success_at=utc_now(),
                last_source_time=source_time,
                last_fetch_count=len(parsed),
                last_error=None,
                next_attempt_at=next_at.isoformat(timespec="seconds"),
                poll_interval_seconds=POLL_INTERVAL_SECONDS,
            )
            log.info("Fetched %s state vectors; %s new candidate events; credits remaining=%s",
                     len(parsed), new_events, headers.get("X-Rate-Limit-Remaining", "not reported"))
            delay = max(1, POLL_INTERVAL_SECONDS - (time.time() - started))
        except Exception as exc:
            log.exception("Collector cycle failed: %s", exc)
            retry_after = getattr(exc, "retry_after", None)
            delay = max(POLL_INTERVAL_SECONDS, retry_after or 0)
            set_collector_status(
                running=1,
                last_error=str(exc)[:1000],
                next_attempt_at=(datetime.now(timezone.utc) + timedelta(seconds=delay)).isoformat(timespec="seconds"),
                poll_interval_seconds=POLL_INTERVAL_SECONDS,
            )
        stop_event.wait(delay)

    set_collector_status(running=0)
    log.info("SkyWatch collector stopped.")
