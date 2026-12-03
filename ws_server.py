import base64
import datetime
import hashlib
import json
import socket
import struct
import threading

from attendance_engine import append_jsonl, build_snapshot_payload, process_log_records
from config import HOST, RAW_DUMP_FILE, WS_GUID, WS_PORT
from media_storage import save_user_photo
from state import state_lock
from web_server import broadcast_sse


def compute_accept_key(sec_websocket_key: str) -> str:
    digest = hashlib.sha1((sec_websocket_key.strip() + WS_GUID).encode("ascii")).digest()
    return base64.b64encode(digest).decode("ascii")


def recv_exact(conn: socket.socket, n: int) -> bytes | None:
    buf = bytearray()
    while len(buf) < n:
        chunk = conn.recv(n - len(buf))
        if not chunk:
            return None
        buf.extend(chunk)
    return bytes(buf)


def read_ws_frame(conn: socket.socket) -> tuple[int, bytes] | None:
    header = recv_exact(conn, 2)
    if not header:
        return None

    b1, b2 = header[0], header[1]
    opcode = b1 & 0x0F
    masked = (b2 & 0x80) != 0
    length = b2 & 0x7F

    if length == 126:
        ext = recv_exact(conn, 2)
        if not ext:
            return None
        length = struct.unpack("!H", ext)[0]
    elif length == 127:
        ext = recv_exact(conn, 8)
        if not ext:
            return None
        length = struct.unpack("!Q", ext)[0]

    mask_key = recv_exact(conn, 4) if masked else b""
    if masked and not mask_key:
        return None

    payload = recv_exact(conn, length) if length > 0 else b""
    if length > 0 and payload is None:
        return None

    if masked and payload:
        payload = bytes(payload[i] ^ mask_key[i % 4] for i in range(length))

    return opcode, payload


def send_ws_text(conn: socket.socket, obj: dict, send_lock: threading.Lock) -> None:
    data = json.dumps(obj, separators=(",", ":")).encode("utf-8")
    length = len(data)
    header = bytearray([0x81])
    if length < 126:
        header.append(length)
    elif length < 65536:
        header.append(126)
        header.extend(struct.pack("!H", length))
    else:
        header.append(127)
        header.extend(struct.pack("!Q", length))
    with send_lock:
        conn.sendall(bytes(header) + data)


def handle_ws_message(
    conn: socket.socket,
    addr: tuple[str, int],
    raw_text: str,
    send_lock: threading.Lock,
) -> None:
    now_iso = datetime.datetime.now().isoformat()
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    try:
        msg = json.loads(raw_text)
    except json.JSONDecodeError:
        with state_lock:
            append_jsonl({"ts": now_iso, "ip": addr[0], "raw": raw_text})
        return

    with state_lock:
        append_jsonl({"ts": now_iso, "ip": addr[0], "msg": msg})

    cmd = msg.get("cmd")
    ret = msg.get("ret")

    if cmd == "reg":
        send_ws_text(conn, {"ret": "reg", "result": True, "cloudtime": now_str}, send_lock)
        print(f"[{now_str}] Registered device {msg.get('sn')} ({addr[0]})")
        send_ws_text(conn, {"cmd": "getnewlog", "stn": True}, send_lock)

    elif cmd == "sendlog":
        send_ws_text(conn, {"ret": "sendlog", "result": True, "cloudtime": now_str}, send_lock)
        process_log_records(msg, source="sendlog", received_at=now_iso, broadcast_fn=broadcast_sse)

    elif cmd == "senduser":
        with state_lock:
            saved_path = save_user_photo(msg)
        send_ws_text(conn, {"ret": "senduser", "result": True, "cloudtime": now_str}, send_lock)
        if saved_path:
            print(
                f"[{now_str}] Saved user photo -> {saved_path} "
                f"(UserID={msg.get('enrollid')}, Name={msg.get('name') or '-'})"
            )
            with state_lock:
                snap = build_snapshot_payload()
            broadcast_sse(snap)
        else:
            keys_preview = list(msg.keys()) if isinstance(msg, dict) else []
            print(
                f"[{now_str}] [PHOTO:SKIPPED] No image bytes in senduser "
                f"(UserID={msg.get('enrollid') if isinstance(msg, dict) else '-'}, keys={keys_preview})"
            )

    elif ret == "getnewlog":
        process_log_records(msg, source="getnewlog", received_at=now_iso, broadcast_fn=broadcast_sse)
        if msg.get("result") and msg.get("count", 0) > 0:
            send_ws_text(conn, {"cmd": "getnewlog", "stn": False}, send_lock)


def handle_client(conn: socket.socket, addr: tuple[str, int]) -> None:
    conn.settimeout(30.0)
    send_lock = threading.Lock()
    try:
        try:
            first = conn.recv(4096, socket.MSG_PEEK)
            with open(RAW_DUMP_FILE, "a", encoding="latin1") as f:
                f.write(f"{datetime.datetime.now()} {addr}\n{first!r}\n---\n")
        except Exception as exc:
            print(f"[{datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Peek failed for {addr}: {exc}")

        raw = b""
        while b"\r\n\r\n" not in raw:
            chunk = conn.recv(4096)
            if not chunk:
                return
            raw += chunk
            if len(raw) > 65536:
                return

        header_text, _ = raw.split(b"\r\n\r\n", 1)
        lines = header_text.decode("utf-8", errors="replace").split("\r\n")
        headers = {}
        for line in lines[1:]:
            if ":" in line:
                k, v = line.split(":", 1)
                headers[k.strip().lower()] = v.strip()

        if headers.get("upgrade", "").lower() == "websocket" and "sec-websocket-key" in headers:
            accept_key = compute_accept_key(headers["sec-websocket-key"])
            handshake_resp = (
                "HTTP/1.1 101 Switching Protocols\r\n"
                "Upgrade: websocket\r\n"
                "Connection: Upgrade\r\n"
                f"Sec-WebSocket-Accept: {accept_key}\r\n\r\n"
            ).encode("ascii")
            with send_lock:
                conn.sendall(handshake_resp)

            while True:
                try:
                    frame = read_ws_frame(conn)
                except socket.timeout:
                    continue

                if frame is None:
                    print(f"[{datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Device {addr[0]} disconnected.")
                    break

                opcode, payload = frame
                if opcode == 0x8:
                    with send_lock:
                        close_payload = payload[:2] if len(payload) >= 2 else b""
                        conn.sendall(bytes([0x88, len(close_payload)]) + close_payload)
                    break
                elif opcode == 0x9:
                    with send_lock:
                        conn.sendall(bytes([0x8A, len(payload)]) + payload)
                elif opcode == 0xA:
                    pass
                else:
                    text = payload.decode("utf-8", errors="replace")
                    handle_ws_message(conn, addr, text, send_lock)
        else:
            body = b"OK"
            resp = (
                b"HTTP/1.1 200 OK\r\n"
                b"Content-Type: text/plain\r\n"
                + f"Content-Length: {len(body)}\r\n".encode("ascii")
                + b"Connection: close\r\n\r\n"
                + body
            )
            conn.sendall(resp)
    except Exception as exc:
        print(f"[{datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Error with {addr[0]}:{addr[1]}: {exc}")
    finally:
        conn.close()


def serve_ws_forever() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as srv:
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind((HOST, WS_PORT))
        srv.listen(32)
        while True:
            conn, addr = srv.accept()
            threading.Thread(target=handle_client, args=(conn, addr), daemon=True).start()