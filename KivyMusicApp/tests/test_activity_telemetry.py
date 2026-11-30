"""Unified telemetry: events, traces, redaction, export and HTTP sharing tests."""
import json
import os
import sys
import tempfile
import time
import urllib.request
import zipfile

os.environ["KIVY_HEADLESS"] = "1"
os.environ["KIVY_NO_ARGS"] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from services.activity_telemetry import (
    ActivityTelemetry,
    get_activity_telemetry,
    install_app_action_hook,
)
from services.telemetry_http import TelemetryHTTPServer


def test_events_traces_and_redaction():
    with tempfile.TemporaryDirectory() as tmp:
        t = ActivityTelemetry(base_dir=tmp)
        t.start()
        tid = t.start_trace("unit:action")
        t.record("user_action", "tap", trace_id=tid, attrs={
            "url": "https://rr1.googlevideo.com/videoplayback?sig=TOPSECRET&po_token=SECRET",
            "safe": "hello",
        })
        child = t.start_trace("unit:worker", parent_id=tid)
        t.bind_trace(child)
        t.record("app_action", "worker_done", trace_id=child, parent_id=tid, attrs={"count": 2})
        t.record_metric_snapshot()
        t.record_error(RuntimeError("boom with https://cdn.example/audio?token=LEAK"), trace_id=child)
        time.sleep(0.6)
        snap = t.snapshot(limit=50)
        events = snap["events"]
        assert len(events) >= 3, events
        assert any(e["name"] == "tap" for e in events)
        assert "TOPSECRET" not in json.dumps(events)
        assert "SECRET" not in json.dumps(events)
        assert "LEAK" not in json.dumps(snap["errors"])
        assert any(e["parent_id"] == tid for e in events)
        t.stop()
        events_path = os.path.join(tmp, "events.jsonl")
        assert os.path.exists(events_path) and os.path.getsize(events_path) > 0
        zip_path = t.export_zip()
        assert zip_path and os.path.exists(zip_path)
        with zipfile.ZipFile(zip_path) as zf:
            assert "snapshot.json" in zf.namelist()
        print("[PASS] Events, trace parent links, redaction, JSONL + ZIP export")


def test_http_sharing_endpoints():
    with tempfile.TemporaryDirectory() as tmp:
        t = ActivityTelemetry(base_dir=tmp)
        t.start()
        t.record("user_action", "http_test", attrs={"value": 1})
        server = TelemetryHTTPServer(t, host="127.0.0.1", port=0)
        assert server.start(), "HTTP server failed to start"
        port = server._server.server_address[1]
        base = f"http://127.0.0.1:{port}"
        token = server.token

        def get(path):
            with urllib.request.urlopen(f"{base}{path}&token={token}", timeout=5) as resp:
                return resp.read(), resp.status

        # unauthorized must fail
        try:
            urllib.request.urlopen(f"{base}/health", timeout=5)
            assert False, "expected unauthorized"
        except Exception as exc:
            assert "401" in str(exc) or "Error 401" in str(exc), exc

        body, status = get("/health?")
        assert status == 200 and json.loads(body)["ok"]
        body, _ = get("/snapshot?")
        snap = json.loads(body)
        assert snap["session_id"] == t.snapshot(limit=1)["session_id"]
        assert any(e["name"] == "http_test" for e in snap["events"])
        body, _ = get("/events?since=0&limit=10")
        assert isinstance(json.loads(body), list)
        body, _ = get("/metrics.csv?")
        assert b"ts_utc" in body
        body, _ = get("/download?")
        assert body[:2] == b"PK"
        server.stop()
        t.stop()
        print("[PASS] Token-protected /health, /snapshot, /events, /metrics.csv, /download")


def test_app_kv_action_hook():
    import tempfile

    with tempfile.TemporaryDirectory() as kv_dir:
        with open(os.path.join(kv_dir, "dummy.kv"), "w", encoding="utf-8") as fh:
            fh.write("MDIconButton:\n    on_release: app.do_thing()\n")

        class DummyApp:
            def do_thing(self):
                return "ok"

        app = DummyApp()
        telemetry = get_activity_telemetry()
        telemetry.set_enabled(True)
        count = install_app_action_hook(app, kv_dir=kv_dir)
        assert count == 1, count
        assert app.do_thing() == "ok"
        assert any(e["name"] == "app.do_thing" for e in telemetry.snapshot(limit=100)["events"])
        print("[PASS] KV app.<method>() action hook captures explicit actions")


if __name__ == "__main__":
    test_events_traces_and_redaction()
    test_http_sharing_endpoints()
    test_app_kv_action_hook()
    print("ALL UNIFIED TELEMETRY TESTS PASSED")
