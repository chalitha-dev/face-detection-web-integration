import os

from attendance_engine import hydrate_state_from_logs
from config import (
    HOST,
    JSONL_FILE,
    LOGS_DIR,
    PHOTOS_DIR,
    PUNCHES_CSV,
    RECORDINGS_DIR,
    USER_TIME_CSV,
    WEB_PORT,
    WS_PORT,
)
from media_storage import stop_all_recordings
from web_server import start_web_server
from ws_server import serve_ws_forever


def main() -> None:
    os.makedirs(LOGS_DIR, exist_ok=True)
    os.makedirs(PHOTOS_DIR, exist_ok=True)
    os.makedirs(RECORDINGS_DIR, exist_ok=True)
    hydrate_state_from_logs()
    web_srv = start_web_server()
    print(f"Real-time scan listener running on {HOST}:{WS_PORT}...")
    print(f"Web Log Dashboard running on http://0.0.0.0:{WEB_PORT} (and http://localhost:{WEB_PORT})")
    print(
        f"Latest per user -> {USER_TIME_CSV} | All punches -> {PUNCHES_CSV} | "
        f"Photos -> {PHOTOS_DIR}/ | Recordings -> {RECORDINGS_DIR}/ | Raw JSON -> {JSONL_FILE}"
    )
    try:
        serve_ws_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        stop_all_recordings()
        web_srv.shutdown()


if __name__ == "__main__":
    main()