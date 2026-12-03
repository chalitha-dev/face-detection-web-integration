import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote

from attendance_engine import build_snapshot_payload
from config import HOST, PHOTOS_DIR, RECORDINGS_DIR, WEB_PORT
from dashboard_ui import HTML_PAGE
from media_storage import list_all_recordings
from state import sse_clients, sse_lock, state_lock


def broadcast_sse(payload: dict) -> None:
    message = f"data: {json.dumps(payload, ensure_ascii=False)}\n\n".encode("utf-8")
    dead = []
    with sse_lock:
        for client_id, lock, wfile in sse_clients:
            try:
                with lock:
                    wfile.write(message)
                    wfile.flush()
            except Exception:
                dead.append(client_id)
        if dead:
            sse_clients[:] = [c for c in sse_clients if c[0] not in dead]


class QuietThreadingHTTPServer(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        _, exc, _ = sys.exc_info()
        if isinstance(exc, (ConnectionAbortedError, ConnectionResetError, BrokenPipeError, OSError)):
            return
        super().handle_error(request, client_address)


class WebDashboardHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format, *args):
        return

    def handle(self):
        try:
            super().handle()
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError, OSError):
            return

    def _serve_file_with_range(self, full_path: str, content_type: str) -> None:
        try:
            file_size = os.path.getsize(full_path)
        except OSError:
            body = b"Not Found"
            self.send_response(404)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)
            return

        range_header = self.headers.get("Range")
        start = 0
        end = file_size - 1
        status_code = 200

        if range_header and range_header.startswith("bytes="):
            range_spec = range_header[6:].split(",", 1)[0].strip()
            if "-" in range_spec:
                s_part, e_part = range_spec.split("-", 1)
                try:
                    if s_part:
                        start = max(0, int(s_part))
                        end = min(file_size - 1, int(e_part)) if e_part else file_size - 1
                    elif e_part:
                        suffix_len = max(0, int(e_part))
                        start = max(0, file_size - suffix_len)
                        end = file_size - 1
                    if start <= end and start < file_size:
                        status_code = 206
                    else:
                        start, end = 0, file_size - 1
                except ValueError:
                    start, end = 0, file_size - 1

        length = max(0, end - start + 1)
        self.send_response(status_code)
        self.send_header("Content-Type", content_type)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "no-cache")
        if status_code == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{file_size}")
        self.send_header("Content-Length", str(length))
        self.send_header("Connection", "close")
        self.end_headers()

        with open(full_path, "rb") as f:
            f.seek(start)
            remaining = length
            while remaining > 0:
                chunk = f.read(min(65536, remaining))
                if not chunk:
                    break
                self.wfile.write(chunk)
                remaining -= len(chunk)

    def do_GET(self):
        path = unquote(self.path.split("?", 1)[0])

        try:
            if path == "/" or path == "/index.html":
                body = HTML_PAGE.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(body)
                return

            if path == "/api/recordings":
                with state_lock:
                    recs = list_all_recordings()
                body = json.dumps({"recordings": recs}, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(body)
                return

            if path == "/events":
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "keep-alive")
                self.end_headers()

                client_id = id(self)
                client_lock = threading.Lock()
                with sse_lock:
                    sse_clients.append((client_id, client_lock, self.wfile))

                try:
                    with state_lock:
                        snap = build_snapshot_payload()
                    init_msg = f"data: {json.dumps(snap, ensure_ascii=False)}\n\n".encode("utf-8")
                    with client_lock:
                        self.wfile.write(init_msg)
                        self.wfile.flush()

                    while True:
                        time.sleep(15)
                        with client_lock:
                            self.wfile.write(b": keepalive\n\n")
                            self.wfile.flush()
                except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError, OSError, Exception):
                    pass
                finally:
                    with sse_lock:
                        sse_clients[:] = [c for c in sse_clients if c[0] != client_id]
                return

            if path.startswith("/photos/"):
                rel_name = os.path.basename(path[len("/photos/"):])
                full_path = os.path.abspath(os.path.join(PHOTOS_DIR, rel_name))
                base_dir = os.path.abspath(PHOTOS_DIR)
                if full_path.startswith(base_dir + os.sep) and os.path.isfile(full_path):
                    ext = os.path.splitext(full_path)[1].lower()
                    ctype = {
                        ".jpg": "image/jpeg",
                        ".jpeg": "image/jpeg",
                        ".png": "image/png",
                        ".webp": "image/webp",
                    }.get(ext, "application/octet-stream")
                    with open(full_path, "rb") as f:
                        data = f.read()
                    self.send_response(200)
                    self.send_header("Content-Type", ctype)
                    self.send_header("Cache-Control", "no-cache")
                    self.send_header("Content-Length", str(len(data)))
                    self.send_header("Connection", "close")
                    self.end_headers()
                    self.wfile.write(data)
                    return

            if path.startswith("/recordings/"):
                rel_path = path[len("/recordings/"):].lstrip("/")
                base_dir = os.path.abspath(RECORDINGS_DIR)
                full_path = os.path.abspath(os.path.join(base_dir, rel_path))
                if full_path.startswith(base_dir + os.sep) and os.path.isfile(full_path):
                    ext = os.path.splitext(full_path)[1].lower()
                    ctype = {
                        ".mp4": "video/mp4",
                        ".webm": "video/webm",
                        ".mkv": "video/x-matroska",
                        ".ts": "video/mp2t",
                    }.get(ext, "application/octet-stream")
                    self._serve_file_with_range(full_path, ctype)
                    return

            body = b"Not Found"
            self.send_response(404)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError, OSError):
            return


def start_web_server() -> QuietThreadingHTTPServer:
    server = QuietThreadingHTTPServer((HOST, WEB_PORT), WebDashboardHandler)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    return server