import base64
import datetime
import os
import re
import subprocess

from config import CAMERA_STREAM_URL, FFMPEG_BIN, PHOTOS_DIR, RECORDINGS_DIR
from state import active_recordings, latest_recording_url, state_lock

IMAGE_SUBKEYS = (
    "photo",
    "image",
    "pic",
    "img",
    "face",
    "data",
    "base64",
    "b64",
    "image1",
    "faceImage",
    "face_image",
    "picdata",
    "photo_base64",
)


def _parse_hms_on_date(date_str: str, time_str: str | None) -> datetime.datetime | None:
    if not date_str or not time_str or time_str == "-":
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return datetime.datetime.strptime(f"{date_str} {time_str}", fmt)
        except ValueError:
            continue
    return None


def _hms_dashed_to_seconds(hms_dashed: str) -> int | None:
    parts = hms_dashed.split("-")
    if len(parts) != 3:
        return None
    try:
        h, m, s = int(parts[0]), int(parts[1]), int(parts[2])
        return h * 3600 + m * 60 + s
    except ValueError:
        return None


def _hms_colon_to_seconds(hms_colon: str | None) -> int | None:
    if not hms_colon or hms_colon == "-":
        return None
    parts = hms_colon.strip().split(":")
    if len(parts) != 3:
        return None
    try:
        h, m, s = int(parts[0]), int(parts[1]), int(parts[2])
        return h * 3600 + m * 60 + s
    except ValueError:
        return None


def compute_duration_info(
    date_str: str,
    login_time: str | None,
    logout_time: str | None,
    status: str | None = None,
) -> tuple[int | None, str]:
    """Return (duration_seconds, formatted_duration) for a session or user."""
    start_dt = _parse_hms_on_date(date_str, login_time)
    if not start_dt:
        return None, "-"

    end_dt = _parse_hms_on_date(date_str, logout_time)
    if end_dt is None:
        if status == "LOGGED_IN":
            now = datetime.datetime.now()
            end_dt = now if now.strftime("%Y-%m-%d") == date_str and now >= start_dt else start_dt
        else:
            return None, "-"

    secs = max(0, int((end_dt - start_dt).total_seconds()))
    hours, rem = divmod(secs, 3600)
    minutes, seconds = divmod(rem, 60)
    return secs, f"{hours:02d}:{minutes:02d}:{seconds:02d}"


def sanitize_filename(part: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", (part or "").strip()).strip("_")
    return cleaned or "user"


def _to_recording_url(filepath: str | None) -> str | None:
    if not filepath:
        return None
    base_abs = os.path.abspath(RECORDINGS_DIR)
    file_abs = os.path.abspath(filepath)
    if not file_abs.startswith(base_abs + os.sep):
        return None
    rel = os.path.relpath(file_abs, base_abs).replace("\\", "/")
    return f"/recordings/{rel}"


def scan_recordings_index() -> dict:
    exact_best: dict[tuple[str, str, str], tuple[float, str]] = {}
    by_user_date: dict[tuple[str, str], list[dict]] = {}

    if not os.path.isdir(RECORDINGS_DIR):
        return {"by_exact": {}, "by_user_date": {}}

    pattern = re.compile(
        r"^(\d{4}-\d{2}-\d{2})_IN-(\d{2}-\d{2}-\d{2})_OUT-(\d{2}-\d{2}-\d{2})_([^_]+)_(.+)\.mp4$",
        re.IGNORECASE,
    )
    for root, _, files in os.walk(RECORDINGS_DIR):
        for fname in files:
            if fname.startswith("temp_login_") or fname.endswith((".part.mp4", "_raw.ts")):
                continue
            m = pattern.match(fname)
            if not m:
                continue
            date_str, in_dashed, out_dashed, sn_part, eid_and_name = m.groups()
            eid_part = eid_and_name.split("_", 1)[0]
            full_path = os.path.join(root, fname)
            try:
                mtime = os.path.getmtime(full_path)
            except OSError:
                mtime = 0.0
            url = _to_recording_url(full_path)
            if not url:
                continue

            sn_clean = sanitize_filename(sn_part)
            eid_clean = sanitize_filename(eid_part)
            exact_key = (sn_clean, eid_clean, date_str)
            prev = exact_best.get(exact_key)
            if prev is None or mtime >= prev[0]:
                exact_best[exact_key] = (mtime, url)

            ud_key = (eid_clean, date_str)
            by_user_date.setdefault(ud_key, []).append({
                "in_sec": _hms_dashed_to_seconds(in_dashed),
                "out_sec": _hms_dashed_to_seconds(out_dashed),
                "mtime": mtime,
                "url": url,
            })

    return {
        "by_exact": {k: v[1] for k, v in exact_best.items()},
        "by_user_date": by_user_date,
    }


def resolve_recording_url(
    sn: object,
    enrollid: object,
    date_str: str,
    disk_index: dict | None = None,
    login_time: str | None = None,
) -> str | None:
    key = (sn, enrollid, date_str)
    if key in active_recordings:
        url = active_recordings[key].get("url")
        if url:
            return url
    if key in latest_recording_url:
        return latest_recording_url[key]

    idx = disk_index if disk_index is not None else scan_recordings_index()
    sn_clean = sanitize_filename(str(sn))
    eid_clean = sanitize_filename(str(enrollid))
    d_clean = str(date_str)

    candidates = idx.get("by_user_date", {}).get((eid_clean, d_clean), [])
    login_sec = _hms_colon_to_seconds(login_time)
    if candidates and login_sec is not None:
        best = min(
            candidates,
            key=lambda c: (
                abs(c["in_sec"] - login_sec) if c["in_sec"] is not None else 10**9,
                -c["mtime"],
            ),
        )
        if best["in_sec"] is None or abs(best["in_sec"] - login_sec) <= 120:
            return best["url"]

    exact = idx.get("by_exact", {}).get((sn_clean, eid_clean, d_clean))
    if exact:
        return exact

    if candidates:
        candidates_sorted = sorted(candidates, key=lambda c: c["mtime"], reverse=True)
        return candidates_sorted[0]["url"]

    return None


def _build_temp_recording_path(sn: str, enrollid: object, dt: datetime.datetime) -> str:
    os.makedirs(RECORDINGS_DIR, exist_ok=True)
    date_folder = dt.strftime("%Y-%m-%d")
    day_dir = os.path.join(RECORDINGS_DIR, date_folder)
    os.makedirs(day_dir, exist_ok=True)

    sn_clean = sanitize_filename(str(sn))
    eid_clean = sanitize_filename(str(enrollid))
    stamp = dt.strftime("%Y%m%d_%H%M%S")
    return os.path.join(day_dir, f"temp_login_{sn_clean}_{eid_clean}_{stamp}.ts")


def _build_final_location_path(rec: dict, logout_dt: datetime.datetime) -> str:
    login_dt: datetime.datetime = rec["login_dt"]
    date_folder = login_dt.strftime("%Y-%m-%d")
    target_dir = os.path.join(RECORDINGS_DIR, date_folder)
    os.makedirs(target_dir, exist_ok=True)

    sn_clean = sanitize_filename(str(rec.get("sn", "")))
    eid_clean = sanitize_filename(str(rec.get("enrollid", "")))
    name_clean = sanitize_filename(str(rec.get("name", "")))
    in_stamp = login_dt.strftime("%H-%M-%S")
    out_stamp = logout_dt.strftime("%H-%M-%S")
    label = f"{eid_clean}_{name_clean}" if name_clean and name_clean != "user" else eid_clean
    final_filename = f"{date_folder}_IN-{in_stamp}_OUT-{out_stamp}_{sn_clean}_{label}.mp4"
    return os.path.join(target_dir, final_filename)


def start_session_recording(
    day_key: tuple[object, object, str],
    sn: str,
    enrollid: object,
    name: str,
    dt: datetime.datetime,
    is_login: bool = True,
) -> str | None:
    """Start recording CAMERA_STREAM_URL into a temporary file ONLY on a valid LOGIN."""
    eid_str = str(enrollid).strip() if enrollid is not None else ""
    if not is_login or eid_str in ("", "0", "-1", "None", "null"):
        return None

    if day_key in active_recordings:
        existing = active_recordings[day_key]
        if existing["proc"].poll() is None:
            return existing.get("url")
        active_recordings.pop(day_key, None)

    temp_filepath = _build_temp_recording_path(sn, enrollid, dt)
    cmd = [
        FFMPEG_BIN,
        "-y",
        "-loglevel",
        "error",
        "-rtsp_transport",
        "tcp",
        "-i",
        CAMERA_STREAM_URL or "",
        "-c",
        "copy",
        "-f",
        "mpegts",
        temp_filepath,
    ]
    try:
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
    except OSError as exc:
        print(f"[CAM:ERROR] Failed to start ffmpeg for UserID={enrollid}: {exc}")
        return None

    active_recordings[day_key] = {
        "proc": proc,
        "temp_filepath": temp_filepath,
        "filepath": None,
        "url": None,
        "sn": sn,
        "enrollid": enrollid,
        "name": name,
        "login_dt": dt,
        "started_at": dt.strftime("%H:%M:%S"),
    }
    print(f"[CAM:REC_START] UserID={enrollid} | Temp={temp_filepath}")
    return None


def _stop_ffmpeg_process(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
        return
    try:
        if proc.stdin:
            proc.stdin.write(b"q\n")
            proc.stdin.flush()
            proc.stdin.close()
    except OSError:
        pass

    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


def stop_session_recording(
    day_key: tuple[object, object, str],
    logout_dt: datetime.datetime | None = None,
) -> str | None:
    """Stop active recording on LOGOUT, trim [login_dt, logout_dt], and move to final path."""
    rec = active_recordings.pop(day_key, None)
    if not rec:
        return None

    _stop_ffmpeg_process(rec["proc"])
    final_dt = logout_dt or datetime.datetime.now()
    login_dt: datetime.datetime = rec["login_dt"]
    temp_path: str = rec["temp_filepath"]
    final_path = _build_final_location_path(rec, final_dt)
    staged_path = f"{final_path}.part.mp4"
    elapsed = max(1.0, (final_dt - login_dt).total_seconds())

    saved_path = None
    if os.path.isfile(temp_path) and os.path.getsize(temp_path) > 0:
        trim_cmd = [
            FFMPEG_BIN,
            "-y",
            "-loglevel",
            "error",
            "-i",
            temp_path,
            "-t",
            f"{elapsed:.3f}",
            "-c",
            "copy",
            "-movflags",
            "+faststart",
            staged_path,
        ]
        try:
            subprocess.run(trim_cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
            if os.path.isfile(staged_path) and os.path.getsize(staged_path) > 0:
                os.replace(staged_path, final_path)
                saved_path = final_path
        except subprocess.CalledProcessError as exc:
            err_msg = (exc.stderr or b"").decode("utf-8", errors="replace").strip()
            print(f"[CAM:TRIM_ERROR] UserID={rec['enrollid']} trim failed: {err_msg}")
            fallback_cmd = [
                FFMPEG_BIN,
                "-y",
                "-loglevel",
                "error",
                "-i",
                temp_path,
                "-c",
                "copy",
                "-movflags",
                "+faststart",
                staged_path,
            ]
            try:
                subprocess.run(fallback_cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
                if os.path.isfile(staged_path) and os.path.getsize(staged_path) > 0:
                    os.replace(staged_path, final_path)
                    saved_path = final_path
            except Exception as fb_exc:
                print(f"[CAM:FALLBACK_ERROR] UserID={rec['enrollid']}: {fb_exc}")
        finally:
            for cleanup_file in (staged_path, temp_path):
                if cleanup_file != saved_path and os.path.isfile(cleanup_file):
                    try:
                        os.remove(cleanup_file)
                    except OSError:
                        pass
    else:
        if os.path.isfile(temp_path):
            try:
                os.remove(temp_path)
            except OSError:
                pass
        print(f"[CAM:EMPTY_TEMP] UserID={rec['enrollid']} | No stream packets captured in {temp_path}")

    if saved_path:
        final_url = _to_recording_url(saved_path)
        rec["filepath"] = saved_path
        rec["url"] = final_url
        if final_url:
            latest_recording_url[day_key] = final_url

    print(
        f"[CAM:REC_STOP] UserID={rec['enrollid']} | "
        f"In={login_dt.strftime('%H:%M:%S')} -> Out={final_dt.strftime('%H:%M:%S')} | "
        f"Final={saved_path or 'FAILED'}"
    )
    return saved_path


def stop_all_recordings() -> None:
    with state_lock:
        keys = list(active_recordings.keys())
    now_dt = datetime.datetime.now()
    for key in keys:
        stop_session_recording(key, now_dt)


def find_user_photo_url(enrollid: str, name: str = "") -> str | None:
    if not os.path.isdir(PHOTOS_DIR):
        return None
    eid_clean = sanitize_filename(str(enrollid or ""))
    name_clean = sanitize_filename(str(name or ""))
    try:
        files = sorted(os.listdir(PHOTOS_DIR), reverse=True)
    except OSError:
        return None

    candidates = []
    if name_clean and name_clean != "user":
        candidates.append(f"{eid_clean}_{name_clean}.jpg")
    candidates.append(f"{eid_clean}.jpg")

    for cand in candidates:
        full = os.path.join(PHOTOS_DIR, cand)
        if os.path.isfile(full):
            return f"/photos/{cand}"

    for fname in files:
        if fname.lower().endswith((".jpg", ".jpeg", ".png", ".webp")) and fname.startswith(f"{eid_clean}_"):
            return f"/photos/{fname}"

    return None


def _detect_image_ext(img_bytes: bytes) -> str | None:
    if img_bytes.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if img_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if len(img_bytes) >= 12 and img_bytes.startswith(b"RIFF") and img_bytes[8:12] == b"WEBP":
        return ".webp"
    return None


def _extract_base64_candidate(val: object) -> str | None:
    if isinstance(val, str):
        s = val.strip()
        return s if len(s) >= 32 else None
    if isinstance(val, dict):
        for k in IMAGE_SUBKEYS:
            found = _extract_base64_candidate(val.get(k))
            if found:
                return found
    elif isinstance(val, list):
        for item in val:
            found = _extract_base64_candidate(item)
            if found:
                return found
    return None


def _first_record_dict(msg: dict) -> dict:
    for key in ("record", "records"):
        val = msg.get(key)
        if isinstance(val, list):
            for item in val:
                if isinstance(item, dict):
                    return item
        elif isinstance(val, dict):
            return val
    return {}


def extract_image_bytes(msg: dict) -> bytes | None:
    if not isinstance(msg, dict):
        return None

    candidate_keys = ("record", "records", "photo", "image", "pic", "img", "face", "data")
    raw_val = None

    for k in candidate_keys:
        if k in msg:
            raw_val = _extract_base64_candidate(msg.get(k))
            if raw_val:
                break

    if not raw_val:
        return None

    if "," in raw_val and raw_val.lstrip().startswith("data:image"):
        raw_val = raw_val.split(",", 1)[1].strip()

    cleaned = re.sub(r"\s+", "", raw_val)
    if len(cleaned) < 32:
        return None

    cleaned = cleaned.replace("-", "+").replace("_", "/")
    pad_len = (-len(cleaned)) % 4
    if pad_len:
        cleaned += "=" * pad_len

    try:
        img_bytes = base64.b64decode(cleaned, validate=False)

        print(f"[PHOTO:DEBUG] decoded_len={len(img_bytes)} first16={img_bytes[:16]!r} keys={list(msg.keys())}")
    except Exception as exc:
        print(f"[{datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Photo decode error: {exc}")
        return None

    if not img_bytes or _detect_image_ext(img_bytes) is None:
        return None

    return img_bytes


def save_user_photo(msg: dict) -> str | None:
    img_bytes = extract_image_bytes(msg)
    if not img_bytes:
        return None

    ext = _detect_image_ext(img_bytes) or ".jpg"
    os.makedirs(PHOTOS_DIR, exist_ok=True)
    rec_meta = _first_record_dict(msg)
    enrollid = sanitize_filename(str(
        msg.get("enrollid") or msg.get("user_id") or msg.get("id")
        or rec_meta.get("enrollid") or rec_meta.get("user_id") or rec_meta.get("id")
        or "unknown"
    ))
    name = sanitize_filename(str(
        msg.get("name") or msg.get("username")
        or rec_meta.get("name") or rec_meta.get("username")
        or ""
    ))
    backupnum = sanitize_filename(str(
        msg.get("backupnum") if msg.get("backupnum") is not None else (rec_meta.get("backupnum") or "")
    ))

    parts = [enrollid]
    if name and name != "user":
        parts.append(name)
    if backupnum and backupnum != "user":
        parts.append(backupnum)

    filename = f"{'_'.join(parts)}{ext}"
    out_path = os.path.join(PHOTOS_DIR, filename)

    with open(out_path, "wb") as f:
        f.write(img_bytes)

    return out_path


def list_all_recordings() -> list[dict]:
    items = []
    if not os.path.isdir(RECORDINGS_DIR):
        return items
    for root, _, files in os.walk(RECORDINGS_DIR):
        for fname in sorted(files):
            if fname.endswith("_raw.ts"):
                continue
            if not fname.lower().endswith((".mp4", ".mkv", ".ts", ".webm")):
                continue
            full_path = os.path.join(root, fname)
            url = _to_recording_url(full_path)
            if not url:
                continue
            try:
                st = os.stat(full_path)
                size_bytes = st.st_size
                mtime = st.st_mtime
            except OSError:
                size_bytes = 0
                mtime = 0.0
            items.append({
                "filename": fname,
                "url": url,
                "size_bytes": size_bytes,
                "modified_at": datetime.datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M:%S") if mtime else "",
                "_mtime": mtime,
            })
    items.sort(key=lambda x: x["_mtime"], reverse=True)
    for it in items:
        it.pop("_mtime", None)
    return items