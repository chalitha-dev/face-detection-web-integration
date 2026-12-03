import csv
import datetime
import json
import os

from config import DEBOUNCE_SECONDS, JSONL_FILE, MAX_STREAM_SESSIONS, PUNCHES_CSV, USER_TIME_CSV
from media_storage import (
    compute_duration_info,
    extract_image_bytes,
    find_user_photo_url,
    resolve_recording_url,
    save_user_photo,
    scan_recordings_index,
    start_session_recording,
    stop_session_recording,
)
from state import (
    active_recordings,
    latest_user_records,
    seen_keys,
    state_lock,
    stream_sessions,
    user_session_state,
)


def append_jsonl(entry: dict) -> None:
    with open(JSONL_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def append_punch_csv(row: dict) -> None:
    file_exists = os.path.exists(PUNCHES_CSV) and os.path.getsize(PUNCHES_CSV) > 0
    fieldnames = [
        "received_at", "sn", "source", "enrollid", "name",
        "date", "time", "timestamp", "action", "mode", "inout",
        "event", "temp_raw", "temp_c",
    ]
    with open(PUNCHES_CSV, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        if not file_exists:
            writer.writeheader()
        writer.writerow({k: row.get(k, "") for k in fieldnames})


def rewrite_latest_user_csv() -> None:
    fieldnames = [
        "sn", "enrollid", "name", "date", "login_time", "logout_time",
        "duration_str", "duration_sec",
        "status", "last_action", "time", "timestamp", "mode", "inout", "event", "temp_c",
    ]
    rows = []
    for key, rec in sorted(latest_user_records.items(), key=lambda x: (x[0][2], str(x[0][1]))):
        sess = user_session_state.get(key, {})
        login_t = sess.get("login_time", "")
        logout_t = sess.get("logout_time", "")
        status = sess.get("status", "")
        dur_sec, dur_str = compute_duration_info(rec["date"], login_t, logout_t, status)
        rows.append({
            "sn": rec["sn"],
            "enrollid": rec["enrollid"],
            "name": rec["name"],
            "date": rec["date"],
            "login_time": login_t,
            "logout_time": logout_t,
            "duration_str": dur_str if dur_str != "-" else "",
            "duration_sec": dur_sec if dur_sec is not None else "",
            "status": status,
            "last_action": sess.get("last_action", ""),
            "time": rec["time"],
            "timestamp": rec["timestamp"],
            "mode": rec["mode"],
            "inout": rec["inout"],
            "event": rec["event"],
            "temp_c": rec["temp_c"] if rec["temp_c"] is not None else "",
        })

    with open(USER_TIME_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def build_snapshot_payload() -> dict:
    disk_index = scan_recordings_index()
    users_list = []
    for key, rec in latest_user_records.items():
        sess = user_session_state.get(key, {})
        resolved_name = rec["name"] or sess.get("name") or ""
        photo_url = find_user_photo_url(str(rec["enrollid"]), resolved_name)
        login_t = sess.get("login_time") or "-"
        logout_t = sess.get("logout_time") or "-"
        rec_url = sess.get("recording_url") or resolve_recording_url(
            rec["sn"], rec["enrollid"], rec["date"], disk_index, login_t
        )
        is_recording = key in active_recordings and active_recordings[key]["proc"].poll() is None
        status = sess.get("status", "LOGGED_IN")
        dur_sec, dur_str = compute_duration_info(rec["date"], login_t, logout_t, status)
        users_list.append({
            "sn": rec["sn"],
            "enrollid": str(rec["enrollid"]),
            "name": resolved_name or f"User {rec['enrollid']}",
            "date": rec["date"],
            "login_time": login_t,
            "logout_time": logout_t,
            "duration_sec": dur_sec,
            "duration_str": dur_str,
            "status": status,
            "last_action": sess.get("last_action", "LOGIN"),
            "last_time": rec["time"],
            "timestamp": rec["timestamp"],
            "temp_c": rec["temp_c"],
            "photo_url": photo_url,
            "recording_url": rec_url,
            "is_recording": is_recording,
        })

    users_list.sort(key=lambda u: u["timestamp"], reverse=True)
    logged_in_count = sum(1 for u in users_list if u["status"] == "LOGGED_IN")
    logged_out_count = sum(1 for u in users_list if u["status"] == "LOGGED_OUT")

    feed_out = []
    for item in stream_sessions[:250]:
        photo_url = find_user_photo_url(item["enrollid"], item["name"])
        rec_url = item.get("recording_url") or resolve_recording_url(
            item["sn"], item["enrollid"], item["date"], disk_index, item.get("login_time")
        )
        dur_sec, dur_str = compute_duration_info(
            item.get("date", ""),
            item.get("login_time"),
            item.get("logout_time"),
            item.get("status"),
        )
        feed_out.append({
            **item,
            "duration_sec": dur_sec,
            "duration_str": dur_str,
            "photo_url": photo_url,
            "recording_url": rec_url,
        })

    return {
        "type": "snapshot",
        "stats": {
            "total_users": len(users_list),
            "logged_in": logged_in_count,
            "logged_out": logged_out_count,
            "total_events": len(stream_sessions),
        },
        "users": users_list,
        "feed": feed_out,
    }


def _find_open_session_index(sn: str, enrollid_str: str, date_str: str) -> int | None:
    for idx, item in enumerate(stream_sessions):
        if (
            item["sn"] == sn
            and item["enrollid"] == enrollid_str
            and item["date"] == date_str
            and item["status"] == "LOGGED_IN"
        ):
            return idx
    return None


def _is_anonymous_logout_scan(enrollid: object, name: str, temp_raw: object) -> bool:
    eid_str = str(enrollid).strip() if enrollid is not None else ""
    name_clean = (name or "").strip()
    is_anon_id = eid_str in ("", "0", "-1", "None", "null")
    is_anon_name = name_clean in ("", "-", "None", "null")
    temp_is_none = temp_raw is None or str(temp_raw).strip().lower() in ("none", "null", "")
    return is_anon_id and is_anon_name and temp_is_none


def _find_currently_logged_in_keys(
    sn: str,
    date_str: str,
    logout_dt: datetime.datetime,
) -> list[tuple[object, object, str]]:
    active_keys = []
    for key, sess in user_session_state.items():
        k_sn, _, k_date = key
        if k_sn == sn and k_date == date_str and sess.get("status") == "LOGGED_IN":
            last_dt = sess.get("last_dt")
            if last_dt is None or last_dt <= logout_dt:
                active_keys.append(key)
    active_keys.sort(key=lambda k: user_session_state[k].get("last_dt") or datetime.datetime.min)
    return active_keys


def process_log_records(
    msg: dict,
    source: str,
    received_at: str,
    *,
    allow_recording: bool = True,
    emit_stdout: bool = True,
    broadcast: bool = True,
    broadcast_fn=None,
) -> None:
    sn = msg.get("sn", "")
    records = msg.get("record", [])
    if not isinstance(records, list):
        return

    latest_dirty = False
    changed = False
    disk_index = scan_recordings_index()

    with state_lock:
        for rec in records:
            if isinstance(rec, dict):
                rec_with_sn = {**rec, "sn": rec.get("sn") or sn}
                if extract_image_bytes(rec_with_sn):
                    save_user_photo(rec_with_sn)

            enrollid = rec.get("enrollid")
            t_str = rec.get("time", "")
            try:
                dt = datetime.datetime.strptime(t_str, "%Y-%m-%d %H:%M:%S")
            except (ValueError, TypeError):
                continue

            mode = rec.get("mode")
            inout = rec.get("inout")
            event = rec.get("event")
            key = (sn, enrollid, t_str, mode, inout, event)
            if key in seen_keys:
                continue
            seen_keys.add(key)

            date_str = dt.strftime("%Y-%m-%d")
            time_str = dt.strftime("%H:%M:%S")
            name = (rec.get("name") or "").strip()
            temp_raw = rec.get("temp")
            temp_c = round(temp_raw / 10, 1) if isinstance(temp_raw, (int, float)) else None

            if _is_anonymous_logout_scan(enrollid, name, temp_raw):
                active_keys = _find_currently_logged_in_keys(sn, date_str, dt)
                if not active_keys:
                    if emit_stdout and source == "sendlog":
                        print(f"[SCAN:LOGOUT_IGNORED] No logged-in user at Time={time_str} ({date_str})")
                    continue

                for target_key in active_keys:
                    _, target_eid, _ = target_key
                    target_sess = user_session_state[target_key]
                    existing_rec = latest_user_records.get(target_key)
                    resolved_name = (
                        (existing_rec["name"] if existing_rec and existing_rec["name"] else "")
                        or (target_sess.get("name") or "")
                    )
                    target_eid_str = str(target_eid)
                    display_name = resolved_name or f"User {target_eid}"
                    photo_url = find_user_photo_url(target_eid_str, resolved_name)
                    login_time = target_sess["login_time"]
                    logout_time = time_str
                    dur_sec, dur_str = compute_duration_info(date_str, login_time, logout_time, "LOGGED_OUT")

                    if allow_recording:
                        stop_session_recording(target_key, dt)
                        disk_index = scan_recordings_index()
                    rec_url = resolve_recording_url(sn, target_eid, date_str, disk_index, login_time) or target_sess.get("recording_url")

                    open_idx = _find_open_session_index(sn, target_eid_str, date_str)
                    if open_idx is not None:
                        sess_item = stream_sessions[open_idx]
                        sess_item["name"] = display_name
                        sess_item["logout_time"] = logout_time
                        sess_item["duration_sec"] = dur_sec
                        sess_item["duration_str"] = dur_str
                        sess_item["timestamp"] = t_str
                        sess_item["last_time"] = time_str
                        sess_item["action"] = "LOGOUT"
                        sess_item["status"] = "LOGGED_OUT"
                        sess_item["photo_url"] = photo_url or sess_item.get("photo_url")
                        sess_item["recording_url"] = rec_url or sess_item.get("recording_url")
                        updated_item = stream_sessions.pop(open_idx)
                        stream_sessions.insert(0, updated_item)
                    else:
                        stream_sessions.insert(0, {
                            "id": f"{sn}-{target_eid}-{t_str}-LOGOUT",
                            "sn": sn,
                            "enrollid": target_eid_str,
                            "name": display_name,
                            "date": date_str,
                            "login_time": login_time or "-",
                            "logout_time": logout_time,
                            "duration_sec": dur_sec,
                            "duration_str": dur_str,
                            "timestamp": t_str,
                            "last_time": time_str,
                            "action": "LOGOUT",
                            "status": "LOGGED_OUT",
                            "temp_c": existing_rec["temp_c"] if existing_rec else None,
                            "photo_url": photo_url,
                            "recording_url": rec_url,
                        })

                    user_session_state[target_key] = {
                        "name": resolved_name,
                        "status": "LOGGED_OUT",
                        "last_action": "LOGOUT",
                        "login_time": login_time,
                        "logout_time": logout_time,
                        "duration_sec": dur_sec,
                        "duration_str": dur_str,
                        "last_dt": dt,
                        "recording_url": rec_url,
                    }

                    if allow_recording:
                        append_punch_csv({
                            "received_at": received_at,
                            "sn": sn,
                            "source": source,
                            "enrollid": target_eid,
                            "name": resolved_name,
                            "date": date_str,
                            "time": time_str,
                            "timestamp": t_str,
                            "action": "LOGOUT",
                            "mode": mode,
                            "inout": inout,
                            "event": event,
                            "temp_raw": temp_raw,
                            "temp_c": existing_rec["temp_c"] if existing_rec and existing_rec["temp_c"] is not None else "",
                        })

                    if existing_rec is not None:
                        latest_user_records[target_key] = {
                            **existing_rec,
                            "dt": dt if dt >= existing_rec["dt"] else existing_rec["dt"],
                            "time": time_str if dt >= existing_rec["dt"] else existing_rec["time"],
                            "timestamp": t_str if dt >= existing_rec["dt"] else existing_rec["timestamp"],
                            "mode": mode,
                            "inout": inout,
                            "event": event,
                        }
                        latest_dirty = True

                    changed = True

                    if emit_stdout and source == "sendlog":
                        print(
                            f"[SCAN:LOGOUT] UserID={target_eid} | Name={resolved_name or '-'} | "
                            f"Time={time_str} ({date_str}) | Login={login_time or '-'} | Logout={logout_time or '-'} | "
                            f"Spent={dur_str} | Temp={existing_rec['temp_c'] if existing_rec else None}°C"
                        )
                continue

            day_key = (sn, enrollid, date_str)
            prev_sess = user_session_state.get(day_key)
            existing_rec = latest_user_records.get(day_key)
            resolved_name = (
                name
                or (existing_rec["name"] if existing_rec and existing_rec["name"] else "")
                or (prev_sess["name"] if prev_sess and prev_sess.get("name") else "")
            )

            if prev_sess and prev_sess.get("last_dt"):
                delta = abs((dt - prev_sess["last_dt"]).total_seconds())
                if delta < DEBOUNCE_SECONDS:
                    continue

            enrollid_str = str(enrollid)
            display_name = resolved_name or f"User {enrollid}"
            photo_url = find_user_photo_url(enrollid_str, resolved_name)

            if prev_sess is None or prev_sess.get("status") == "LOGGED_OUT":
                action = "LOGIN"
                status = "LOGGED_IN"
                login_time = time_str
                logout_time = None
                dur_sec, dur_str = compute_duration_info(date_str, login_time, "-", status)

                if allow_recording:
                    start_session_recording(day_key, sn, enrollid, display_name, dt)
                rec_url = resolve_recording_url(sn, enrollid, date_str, disk_index, login_time)

                stream_sessions.insert(0, {
                    "id": f"{sn}-{enrollid}-{t_str}-LOGIN",
                    "sn": sn,
                    "enrollid": enrollid_str,
                    "name": display_name,
                    "date": date_str,
                    "login_time": login_time,
                    "logout_time": "-",
                    "duration_sec": dur_sec,
                    "duration_str": dur_str,
                    "timestamp": t_str,
                    "last_time": time_str,
                    "action": "LOGIN",
                    "status": "LOGGED_IN",
                    "temp_c": temp_c,
                    "photo_url": photo_url,
                    "recording_url": rec_url,
                })
                if len(stream_sessions) > MAX_STREAM_SESSIONS:
                    del stream_sessions[MAX_STREAM_SESSIONS:]

                user_session_state[day_key] = {
                    "name": resolved_name,
                    "status": status,
                    "last_action": action,
                    "login_time": login_time,
                    "logout_time": logout_time,
                    "duration_sec": dur_sec,
                    "duration_str": dur_str,
                    "last_dt": dt,
                    "recording_url": rec_url,
                }
            else:
                action = "LOGIN"
                status = "LOGGED_IN"
                login_time = prev_sess["login_time"]
                logout_time = None
                dur_sec, dur_str = compute_duration_info(date_str, login_time, "-", status)
                rec_url = resolve_recording_url(sn, enrollid, date_str, disk_index, login_time) or prev_sess.get("recording_url")

                open_idx = _find_open_session_index(sn, enrollid_str, date_str)
                if open_idx is not None:
                    sess_item = stream_sessions[open_idx]
                    sess_item["name"] = display_name
                    sess_item["timestamp"] = t_str
                    sess_item["last_time"] = time_str
                    sess_item["duration_sec"] = dur_sec
                    sess_item["duration_str"] = dur_str
                    if temp_c is not None:
                        sess_item["temp_c"] = temp_c
                    if photo_url:
                        sess_item["photo_url"] = photo_url
                    if rec_url:
                        sess_item["recording_url"] = rec_url

                user_session_state[day_key] = {
                    "name": resolved_name,
                    "status": "LOGGED_IN",
                    "last_action": prev_sess.get("last_action", "LOGIN"),
                    "login_time": login_time,
                    "logout_time": None,
                    "duration_sec": dur_sec,
                    "duration_str": dur_str,
                    "last_dt": dt,
                    "recording_url": rec_url,
                }

            if allow_recording:
                append_punch_csv({
                    "received_at": received_at,
                    "sn": sn,
                    "source": source,
                    "enrollid": enrollid,
                    "name": resolved_name,
                    "date": date_str,
                    "time": time_str,
                    "timestamp": t_str,
                    "action": action,
                    "mode": mode,
                    "inout": inout,
                    "event": event,
                    "temp_raw": temp_raw,
                    "temp_c": temp_c if temp_c is not None else "",
                })

            if existing_rec is None or dt >= existing_rec["dt"]:
                latest_user_records[day_key] = {
                    "dt": dt,
                    "sn": sn,
                    "enrollid": enrollid,
                    "name": resolved_name,
                    "date": date_str,
                    "time": time_str,
                    "timestamp": t_str,
                    "mode": mode,
                    "inout": inout,
                    "event": event,
                    "temp_c": temp_c,
                }
                latest_dirty = True

            changed = True

            if emit_stdout and source == "sendlog":
                print(
                    f"[SCAN:{action}] UserID={enrollid} | Name={resolved_name or '-'} | "
                    f"Time={time_str} ({date_str}) | Login={login_time or '-'} | Logout={logout_time or '-'} | "
                    f"Spent={dur_str} | Temp={temp_c}°C"
                )

        if latest_dirty:
            rewrite_latest_user_csv()

        if changed and broadcast:
            snap = build_snapshot_payload()

    if changed and broadcast and broadcast_fn is not None:
        broadcast_fn(snap)


def hydrate_state_from_logs() -> None:
    """Restore sessions, user status, photos, and video links from ws_logs.jsonl after a restart."""
    if not os.path.isfile(JSONL_FILE):
        return

    entries: list[dict] = []
    try:
        with open(JSONL_FILE, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    entries.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    except OSError:
        return

    if not entries:
        return

    entries.sort(key=lambda e: str(e.get("ts") or ""))

    for entry in entries:
        msg = entry.get("msg")
        if not isinstance(msg, dict):
            continue
        cmd = msg.get("cmd")
        ret = msg.get("ret")
        ts_val = str(entry.get("ts") or "")

        if cmd == "senduser":
            save_user_photo(msg)
        elif cmd == "sendlog":
            process_log_records(
                msg,
                source="sendlog",
                received_at=ts_val,
                allow_recording=False,
                emit_stdout=False,
                broadcast=False,
            )
        elif ret == "getnewlog":
            process_log_records(
                msg,
                source="getnewlog",
                received_at=ts_val,
                allow_recording=False,
                emit_stdout=False,
                broadcast=False,
            )

    disk_index = scan_recordings_index()
    linked_count = 0
    with state_lock:
        for item in stream_sessions:
            url = resolve_recording_url(
                item["sn"], item["enrollid"], item["date"], disk_index, item.get("login_time")
            )
            if url:
                item["recording_url"] = url
                linked_count += 1
        for key, sess in user_session_state.items():
            sn, eid, d_str = key
            url = resolve_recording_url(sn, eid, d_str, disk_index, sess.get("login_time"))
            if url:
                sess["recording_url"] = url

    print(
        f"[STATE:RESTORED] Sessions={len(stream_sessions)} | Users={len(latest_user_records)} | "
        f"LinkedVideos={linked_count}"
    )