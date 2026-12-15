from opensky_client import OpenSkyClient
from database import save_state_vectors, set_collector_status, utc_now

try:
    client = OpenSkyClient()
    raw = client.fetch_global_states()
    states = []
    if isinstance(raw, (list, tuple)):
        for r in raw:
            if isinstance(r, (list, tuple)):
                states.extend(r)
    
    valid = [s for s in states if isinstance(s, (list, tuple)) and len(s) >= 8 and isinstance(s[0], str)]
    print(f"Saving {len(valid)} aircraft records...")
    if valid:
        save_state_vectors(valid)
        set_collector_status(running=1, last_success_at=utc_now(), last_fetch_count=len(valid), last_error=None)
        print("Database populated successfully!")
    else:
        print("No valid states found to save.")
except Exception as e:
    print(f"Error: {e}")
