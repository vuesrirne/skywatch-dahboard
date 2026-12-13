import logging
import threading
from waitress import serve
from app import app
from collector import collector_loop

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    stop_event = threading.Event()
    collector_thread = threading.Thread(
        target=collector_loop, args=(stop_event,), name="skywatch-collector", daemon=True
    )
    collector_thread.start()
    print("\nSKYWATCH FLIGHT INTELLIGENCE")
    print("Website: http://127.0.0.1:8000")
    print("Health:  http://127.0.0.1:8000/api/health")
    print("Collector runs in the background while this service is running.")
    print("Press CTRL+C to stop the service.\n")
    try:
        serve(app, host="0.0.0.0", port=8000, threads=8)
    except KeyboardInterrupt:
        pass
    finally:
        stop_event.set()
