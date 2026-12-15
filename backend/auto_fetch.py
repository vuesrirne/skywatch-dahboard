import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from collector import OpenSkyClient, save_state_vectors, set_collector_status

def run():
    client = OpenSkyClient()
    result = client.fetch_global_states()
    
    states = []
    if isinstance(result, tuple):
        for item in result:
            if isinstance(item, list):
                states = item
                break
    elif isinstance(result, list):
        states = result

    if states:
        save_state_vectors(states)
        set_collector_status(running=True, count=len(states))
        print(f"Auto-fetch complete: {len(states)} aircraft saved.")
    else:
        print("Auto-fetch returned empty or rate-limited.")

if __name__ == "__main__":
    run()
