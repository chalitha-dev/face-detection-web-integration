import glob
import os
import shutil
from urllib.parse import quote, urlsplit, urlunsplit

from dotenv import load_dotenv
from onvif import ONVIFCamera

load_dotenv()

HOST = "0.0.0.0"
WS_PORT = 7788
WEB_PORT = 8080
WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

LOGS_DIR = os.getenv("LOGS_DIR", "logs").strip() or "logs"

JSONL_FILE = os.path.join(LOGS_DIR, "ws_logs.jsonl")
PUNCHES_CSV = os.path.join(LOGS_DIR, "realtime_punches.csv")
USER_TIME_CSV = os.path.join(LOGS_DIR, "realtime_user_time.csv")
PHOTOS_DIR = "decoded_user_photos"
RECORDINGS_DIR = "recorded_sessions"
RAW_DUMP_FILE = os.path.join(LOGS_DIR, "raw_dump.log")

CAMERA_IP = os.getenv("CAMERA_IP", "")
CAMERA_ONVIF_PORT = int(os.getenv("CAMERA_ONVIF_PORT", "8000"))
CAMERA_USERNAME = os.getenv("CAMERA_USERNAME", "")
CAMERA_PASSWORD = os.getenv("CAMERA_PASSWORD", "")

DEBOUNCE_SECONDS = 3
MAX_STREAM_SESSIONS = 2000


def _find_ffmpeg_bin() -> str:
    default_path = (
        r"C:\Users\chalitha\AppData\Local\Microsoft\WinGet\Packages"
        r"\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe"
        r"\ffmpeg-9.1-full_build\bin\ffmpeg.exe"
    )
    if os.path.isfile(default_path):
        return default_path

    which_path = shutil.which("ffmpeg")
    if which_path:
        return which_path

    winget_matches = glob.glob(
        r"C:\Users\*\AppData\Local\Microsoft\WinGet\Packages\*FFmpeg*\**\bin\ffmpeg.exe",
        recursive=True,
    )
    if winget_matches:
        return winget_matches[0]

    return default_path


FFMPEG_BIN = _find_ffmpeg_bin()


def resolve_onvif_rtsp_url(
    ip: str,
    port: int,
    username: str,
    password: str,
) -> str | None:
    if not ip:
        return None
    try:
        cam = ONVIFCamera(ip, port, username, password)
        media_service = cam.create_media_service()
        profiles = media_service.GetProfiles()
        if not profiles:
            return None

        stream_setup = {
            "Stream": "RTP-Unicast",
            "Transport": {"Protocol": "RTSP"},
        }
        uri_resp = media_service.GetStreamUri(
            {"StreamSetup": stream_setup, "ProfileToken": profiles[0].token}
        )
        raw_uri = getattr(uri_resp, "Uri", None)
        if not raw_uri:
            return None

        parts = urlsplit(raw_uri)
        if "@" not in parts.netloc and username:
            enc_user = quote(username, safe="")
            enc_pass = quote(password, safe="")
            auth_netloc = f"{enc_user}:{enc_pass}@{parts.netloc}"
            return urlunsplit((parts.scheme, auth_netloc, parts.path, parts.query, parts.fragment))
        return raw_uri
    except Exception as exc:
        print(f"[ONVIF:ERROR] Failed to resolve stream URI from {ip}:{port}: {exc}")
        return None


CAMERA_STREAM_URL = resolve_onvif_rtsp_url(
    CAMERA_IP,
    CAMERA_ONVIF_PORT,
    CAMERA_USERNAME,
    CAMERA_PASSWORD,
)