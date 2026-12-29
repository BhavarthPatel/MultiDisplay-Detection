"""
Local HTTP + SSE Server for the Advanced Physical Display Detection POC.
Serves the static frontend and exposes local native Windows detection endpoints.
"""

from __future__ import annotations

from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import queue
import threading
import time
from urllib.parse import urlparse

from native_detector import analyze_native_displays
from native_monitor import Win32DisplayMonitor

HOST = "127.0.0.1"
PORT = 8080
ROOT_DIR = Path(__file__).resolve().parent

# Subscriber queues for SSE live events
_subscribers_lock = threading.Lock()
_subscribers: list[queue.Queue[dict]] = []
_last_event_time = 0.0


def _broadcast_event(payload: dict) -> None:
    global _last_event_time
    now = time.monotonic()
    # Coalesce rapid bursts within 250ms while preserving distinct event types
    if payload.get("event") == "WM_DEVICECHANGE" and (now - _last_event_time) < 0.25:
        return
    _last_event_time = now

    with _subscribers_lock:
        for q in list(_subscribers):
            try:
                q.put_nowait(payload)
            except queue.Full:
                pass


monitor = Win32DisplayMonitor(_broadcast_event)


class PocRequestHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT_DIR), **kwargs)

    def log_message(self, format: str, *args) -> None:
        # Keep console output clean
        pass

    def _send_json(self, status: int, data: dict) -> None:
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)

        if parsed.path == "/api/health":
            self._send_json(
                HTTPStatus.OK,
                {
                    "nativeAvailable": True,
                    "platform": "Windows",
                    "win32LiveMonitorActive": monitor.active,
                    "win32LiveMonitorError": monitor.error,
                },
            )
            return

        if parsed.path == "/api/native-displays":
            consent = self.headers.get("X-User-Consent", "").lower()
            if consent != "granted":
                self._send_json(
                    HTTPStatus.FORBIDDEN,
                    {
                        "error": "Explicit user consent is required before accessing native display information.",
                        "consentRequired": True,
                    },
                )
                return

            try:
                data = analyze_native_displays()
                data["win32LiveMonitorActive"] = monitor.active
                self._send_json(HTTPStatus.OK, data)
            except Exception as exc:
                self._send_json(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    {"available": False, "error": str(exc)},
                )
            return

        if parsed.path == "/api/events":
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.end_headers()

            q: queue.Queue[dict] = queue.Queue(maxsize=32)
            with _subscribers_lock:
                _subscribers.append(q)

            try:
                # Initial handshake event
                init_msg = json.dumps(
                    {
                        "source": "server",
                        "event": "CONNECTED",
                        "win32LiveMonitorActive": monitor.active,
                        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
                    }
                )
                self.wfile.write(f"data: {init_msg}\n\n".encode("utf-8"))
                self.wfile.flush()

                while True:
                    try:
                        evt = q.get(timeout=15.0)
                        payload = json.dumps(evt)
                        self.wfile.write(f"data: {payload}\n\n".encode("utf-8"))
                        self.wfile.flush()
                    except queue.Empty:
                        # SSE keepalive comment
                        self.wfile.write(b": keepalive\n\n")
                        self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass
            finally:
                with _subscribers_lock:
                    if q in _subscribers:
                        _subscribers.remove(q)
            return

        super().do_GET()


def main() -> None:
    os.chdir(ROOT_DIR)
    monitor.start()
    server = ThreadingHTTPServer((HOST, PORT), PocRequestHandler)
    print(f"POC Server running at http://localhost:{PORT} (Win32 live monitor active: {monitor.active})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
