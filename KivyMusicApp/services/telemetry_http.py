"""Token-protected local/LAN HTTP export for the unified telemetry store.

Endpoints (all require ``?token=<token>``):

* ``/health``      - liveness + session id
* ``/snapshot``    - full structured snapshot (events, errors, metrics)
* ``/events``      - incremental events with ``since=<seq>``
* ``/metrics.csv`` - metric time series as CSV
* ``/download``    - ZIP archive of all telemetry files

From the Windows host: ``http://<phone-ip>:8765/snapshot?token=...``.
From USB: ``adb forward tcp:8765 tcp:8765`` then use ``127.0.0.1:8765``.
"""

from __future__ import annotations

import csv
import io
import json
import os
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Optional
from urllib.parse import parse_qs, urlparse

from services.activity_telemetry import ActivityTelemetry


class TelemetryHTTPServer:
    def __init__(self, telemetry: ActivityTelemetry, host: str = "0.0.0.0", port: int = 8765):
        self.telemetry = telemetry
        self.host = host
        self.port = int(port)
        self._server: Optional[ThreadingHTTPServer] = None
        self._thread: Optional[threading.Thread] = None
        self.token = self._load_or_create_token()

    def _token_path(self) -> str:
        return os.path.join(self.telemetry.base_dir, "telemetry_token.txt")

    def _load_or_create_token(self) -> str:
        path = self._token_path()
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            if os.path.exists(path):
                with open(path, "r", encoding="utf-8") as fh:
                    token = fh.read().strip()
                if token:
                    return token
            token = secrets.token_urlsafe(18)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(token + "\n")
            try:
                os.chmod(path, 0o600)
            except Exception:
                pass
            return token
        except Exception:
            return ""

    def start(self) -> bool:
        if self._server is not None:
            return True
        outer = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, fmt, *args):  # silence default stderr logging
                return

            def _authorized(self) -> bool:
                query = parse_qs(urlparse(self.path).query)
                supplied = (query.get("token") or [""])[0]
                return bool(outer.token) and supplied == outer.token

            def _send(self, status: int, body: bytes, content_type: str = "application/json"):
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                try:
                    self.wfile.write(body)
                except Exception:
                    pass

            def _json(self, obj, status: int = 200):
                self._send(status, json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8"))

            def do_GET(self):
                parsed = urlparse(self.path)
                if not self._authorized():
                    self._json({"error": "unauthorized"}, 401)
                    return
                query = parse_qs(parsed.query)
                path = parsed.path.rstrip("/") or "/health"
                try:
                    if path == "/health":
                        self._json({
                            "ok": True,
                            "session_id": outer.telemetry.snapshot(limit=1)["session_id"],
                            "endpoints": ["/snapshot", "/events", "/metrics.csv", "/download"],
                        })
                    elif path == "/snapshot":
                        limit = int((query.get("limit") or ["200"])[0])
                        self._json(outer.telemetry.snapshot(limit=limit))
                    elif path == "/events":
                        since = int((query.get("since") or ["0"])[0])
                        limit = int((query.get("limit") or ["1000"])[0])
                        self._json(outer.telemetry.events_since(since, limit))
                    elif path == "/metrics.csv":
                        rows = outer.telemetry.snapshot(limit=1)["metric_history"]
                        buf = io.StringIO()
                        writer = csv.writer(buf)
                        writer.writerow(["ts_utc", "cold_startup_ms", "ttfa_ms", "frame_p50_ms",
                                         "frame_p95_ms", "missed_16ms_pct", "rss_current_mb",
                                         "dsp_cpu_pct", "stall_count", "provider_failures"])
                        data = buf.getvalue().encode("utf-8")
                        for row in rows:
                            m = row.get("metrics") or {}
                            writer.writerow([
                                row.get("ts_utc", ""),
                                (m.get("cold_startup") or {}).get("cold_startup_ms", ""),
                                (m.get("time_to_first_audio") or {}).get("avg_ms", ""),
                                (m.get("frame_pacing") or {}).get("p50_ms", ""),
                                (m.get("frame_pacing") or {}).get("p95_ms", ""),
                                (m.get("frame_pacing") or {}).get("missed_16ms_pct", ""),
                                (m.get("memory_rss_mb") or {}).get("current_mb", ""),
                                (m.get("dsp_cpu") or {}).get("realtime_cpu_load_pct", ""),
                                (m.get("buffering") or {}).get("stall_count", ""),
                                sum(p.get("failure", 0) for p in (m.get("providers") or {}).values()),
                            ])
                            data = buf.getvalue().encode("utf-8")
                        self._send(200, data, "text/csv; charset=utf-8")
                    elif path == "/download":
                        zip_path = outer.telemetry.export_zip()
                        if not zip_path or not os.path.exists(zip_path):
                            self._json({"error": "export failed"}, 500)
                            return
                        with open(zip_path, "rb") as fh:
                            data = fh.read()
                        self._send(200, data, "application/zip")
                    else:
                        self._json({"error": "not found"}, 404)
                except Exception as exc:
                    self._json({"error": type(exc).__name__, "message": str(exc)}, 500)

        try:
            self._server = ThreadingHTTPServer((self.host, self.port), Handler)
            self._server.daemon_threads = True
        except Exception:
            self._server = None
            return False
        self._thread = threading.Thread(
            target=self._server.serve_forever, name="telemetry-http", daemon=True
        )
        self._thread.start()
        return True

    def stop(self) -> None:
        if self._server is not None:
            try:
                self._server.shutdown()
            except Exception:
                pass
            try:
                self._server.server_close()
            except Exception:
                pass
            self._server = None
        self._thread = None

    def info(self) -> dict:
        return {"host": self.host, "port": self.port, "token_file": self._token_path(),
                "running": self._server is not None}
