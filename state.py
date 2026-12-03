import threading

state_lock = threading.Lock()
seen_keys: set = set()
latest_user_records: dict = {}   # (sn, enrollid, date_str) -> latest punch info
user_session_state: dict = {}    # (sn, enrollid, date_str) -> current session state
stream_sessions: list = []       # newest first; logout updates active login session
active_recordings: dict = {}     # (sn, enrollid, date_str) -> recording state dict
latest_recording_url: dict = {}  # (sn, enrollid, date_str) -> "/recordings/YYYY-MM-DD/file.mp4"

sse_clients: list = []
sse_lock = threading.Lock()