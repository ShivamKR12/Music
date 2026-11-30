"""Unified activity, metric and trace telemetry for KivyMusicApp.

Three complementary layers feed one append-only store:

* **Activity events** - explicit user actions (button/list/chip taps) and
  implicit app actions (lifecycle, navigation, playback, search, workers).
* **Metrics** - periodic snapshots of the existing ``PerformanceTelemetry``.
* **Traces** - correlation ids linking an action to its async completion and
  to any error that originated from it.

All persistence happens on a daemon worker thread; no widget or Kivy property
is touched from that thread (GEMINI.md section 13). Before anything is written
or served, attributes are passed through the project's existing secret
redaction helper so signed URLs, PO tokens, cookies and credentials never
leave the process.
"""

from __future__ import annotations

import contextlib
import json
import os
import sys
import queue
import re
import threading
import time
import traceback
import uuid
from collections import deque
from datetime import datetime, timezone
from typing import Any, Dict, Iterator, Optional

from services.telemetry_service import get_telemetry
from services.youtube_extractor import redact_sensitive_text

_SECRET_KEY_PARTS = (
    "token", "secret", "password", "cookie", "authorization", "signature",
    "po_token", "sig", "api_key", "apikey", "credential",
)
_HIGH_VOLUME_EVENTS = ("on_text", "on_touch_move", "on_scroll_move", "on_progress")


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def _redact(value: Any, depth: int = 0) -> Any:
    """Recursively redact secrets from telemetry attributes."""
    if depth > 6:
        return "<max-depth>"
    if isinstance(value, dict):
        out: Dict[str, Any] = {}
        for key, item in value.items():
            k = str(key)
            if any(part in k.lower() for part in _SECRET_KEY_PARTS):
                out[k] = "<redacted>"
            else:
                out[k] = _redact(item, depth + 1)
        return out
    if isinstance(value, (list, tuple, set)):
        return [_redact(v, depth + 1) for v in list(value)[:50]]
    if isinstance(value, (str, bytes)):
        try:
            return redact_sensitive_text(value)
        except Exception:
            return "<redaction-failed>"
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return str(type(value).__name__)


def _origin(skip: int = 2) -> str:
    """Return the first non-telemetry stack frame as ``file:line:function``."""
    try:
        frames = traceback.extract_stack()
        for frame in reversed(frames[:-skip]):
            path = (frame.filename or "").replace("\\", "/")
            if "/activity_telemetry.py" in path or "/telemetry_http.py" in path:
                continue
            if "/kivy/_event" in path:
                continue
            return f"{os.path.basename(path)}:{frame.lineno}:{frame.name}"
    except Exception:
        pass
    return "unknown:0:unknown"


class ActivityTelemetry:
    """Process-wide structured telemetry collector and exporter."""

    def __init__(self, base_dir: Optional[str] = None, max_events: int = 5000):
        self._lock = threading.RLock()
        self._enabled = True
        self._http_enabled = True
        self._max_events = max(100, int(max_events))
        self._events: deque[Dict[str, Any]] = deque(maxlen=self._max_events)
        self._errors: deque[Dict[str, Any]] = deque(maxlen=500)
        self._metric_snapshots: deque[Dict[str, Any]] = deque(maxlen=500)
        self._seq = 0
        self._session_id = uuid.uuid4().hex[:12]
        self._local = threading.local()
        self._queue: "queue.Queue[Optional[Dict[str, Any]]]" = queue.Queue(maxsize=20000)
        self._writer_thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._base_dir = base_dir or self._default_dir()
        self._started = False
        self._dispatch_hook_installed = False

    @staticmethod
    def _default_dir() -> str:
        try:
            from kivy.utils import platform

            if platform == "android":
                from kivy.app import App

                app = App.get_running_app()
                if app is not None:
                    return os.path.join(app.user_data_dir, "telemetry")
            from kivy.app import App

            app = App.get_running_app()
            if app is not None:
                return os.path.join(app.user_data_dir, "telemetry")
        except Exception:
            pass
        return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "telemetry")

    # ---------------------------------------------------------------- lifecycle
    def start(self) -> str:
        """Start background persistence and central action capture (idempotent)."""
        with self._lock:
            if self._started:
                return self._session_id
            self._started = True
            self._stop.clear()
        try:
            os.makedirs(self._base_dir, exist_ok=True)
        except Exception:
            pass
        self._writer_thread = threading.Thread(
            target=self._writer_loop, name="telemetry-writer", daemon=True
        )
        self._writer_thread.start()
        self._install_dispatch_hook()
        self._install_excepthooks()
        self.record("lifecycle", "telemetry_started", origin=_origin(), attrs={
            "session_id": self._session_id, "base_dir": self._base_dir
        })
        return self._session_id

    def stop(self) -> None:
        self.record("lifecycle", "telemetry_stopped", origin=_origin())
        self._stop.set()
        self._queue.put(None)
        if self._writer_thread is not None:
            self._writer_thread.join(timeout=2.0)
        with self._lock:
            self._started = False

    def set_enabled(self, enabled: bool) -> None:
        with self._lock:
            self._enabled = bool(enabled)
        if enabled and not self._started:
            self.start()

    def set_http_enabled(self, enabled: bool) -> None:
        with self._lock:
            self._http_enabled = bool(enabled)

    @property
    def enabled(self) -> bool:
        return self._enabled

    @property
    def http_enabled(self) -> bool:
        return self._http_enabled

    @property
    def base_dir(self) -> str:
        return self._base_dir

    # ---------------------------------------------------------------- tracing
    def trace_id(self) -> Optional[str]:
        return getattr(self._local, "trace_id", None)

    def start_trace(self, name: str, parent_id: Optional[str] = None) -> str:
        tid = uuid.uuid4().hex[:12]
        self._local.trace_id = tid
        self.record("trace", "trace_started", origin=_origin(), trace_id=tid,
                    parent_id=parent_id, attrs={"name": str(name)})
        return tid

    def end_trace(self, trace_id: Optional[str] = None, name: str = "") -> None:
        tid = trace_id or self.trace_id()
        self.record("trace", "trace_finished", origin=_origin(), trace_id=tid,
                    attrs={"name": str(name)})
        self._local.trace_id = None

    @contextlib.contextmanager
    def traced(self, name: str, parent_id: Optional[str] = None) -> Iterator[str]:
        tid = self.start_trace(name, parent_id=parent_id)
        try:
            yield tid
        except Exception as exc:
            self.record_error(exc, trace_id=tid, attrs={"trace_name": name})
            raise
        finally:
            self.end_trace(tid, name)

    def bind_trace(self, trace_id: Optional[str]) -> None:
        """Bind a captured trace id inside a worker thread (explicit propagation)."""
        self._local.trace_id = trace_id

    def child_event(self, category: str, name: str, parent_id: Optional[str], **kwargs):
        return self.record(category, name, parent_id=parent_id, **kwargs)

    # ---------------------------------------------------------------- recording
    def record(
        self,
        category: str,
        name: str,
        *,
        origin: Optional[str] = None,
        trace_id: Optional[str] = None,
        parent_id: Optional[str] = None,
        duration_ms: Optional[float] = None,
        attrs: Optional[Dict[str, Any]] = None,
        level: str = "info",
    ) -> Optional[Dict[str, Any]]:
        if not self._enabled or name in _HIGH_VOLUME_EVENTS:
            return None
        with self._lock:
            self._seq += 1
            event = {
                "seq": self._seq,
                "id": uuid.uuid4().hex[:12],
                "session_id": self._session_id,
                "ts_utc": _utc_now(),
                "t_monotonic_ms": round(time.perf_counter() * 1000.0, 3),
                "category": str(category),
                "name": str(name),
                "level": str(level),
                "origin": origin or _origin(),
                "thread": threading.current_thread().name,
                "trace_id": trace_id or self.trace_id(),
                "parent_id": parent_id,
                "duration_ms": round(float(duration_ms), 3) if duration_ms is not None else None,
                "attrs": _redact(attrs or {}),
            }
            self._events.append(event)
        try:
            self._queue.put_nowait({"kind": "event", "payload": event})
        except queue.Full:
            pass
        return event

    def record_error(
        self,
        exc: BaseException,
        *,
        trace_id: Optional[str] = None,
        attrs: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        entry = {
            "ts_utc": _utc_now(),
            "exception": type(exc).__name__,
            "message": _redact(str(exc)),
            "traceback": _redact(traceback.format_exc(limit=12)),
            "trace_id": trace_id or self.trace_id(),
            "origin": _origin(),
            "attrs": _redact(attrs or {}),
        }
        with self._lock:
            self._errors.append(entry)
        self.record("error", type(exc).__name__, level="error", trace_id=entry["trace_id"],
                    attrs={"message": entry["message"], "origin": entry["origin"]})
        try:
            self._queue.put_nowait({"kind": "error", "payload": entry})
        except queue.Full:
            pass
        return entry

    def record_metric_snapshot(self) -> Dict[str, Any]:
        """Capture the current PerformanceTelemetry snapshot into the time series."""
        snap: Dict[str, Any] = {}
        try:
            snap = get_telemetry().snapshot(sample_rss_now=False)
        except Exception as exc:
            snap = {"error": type(exc).__name__}
        entry = {"ts_utc": _utc_now(), "session_id": self._session_id, "metrics": _redact(snap)}
        with self._lock:
            self._metric_snapshots.append(entry)
        try:
            self._queue.put_nowait({"kind": "metric", "payload": entry})
        except queue.Full:
            pass
        return entry

    # ---------------------------------------------------------------- hook setup
    def _install_dispatch_hook(self) -> None:
        if self._dispatch_hook_installed:
            return
        try:
            from kivy.event import EventDispatcher

            original = EventDispatcher.dispatch

            def traced_dispatch(self, event, *args, **kwargs):
                if event in ("on_press", "on_release", "on_active"):
                    try:
                        label = getattr(self, "id", "") or getattr(self, "text", "") or ""
                        tid = self.start_trace(f"ui:{event}:{type(self).__name__}")
                        self.record("user_action", f"{type(self).__name__}.{event}",
                                    origin=_origin(), trace_id=tid,
                                    attrs={"widget_id": label, "class": type(self).__name__})
                    except Exception:
                        pass
                    result = original(self, event, *args, **kwargs)
                    try:
                        self.end_trace(tid, f"ui:{event}")
                    except Exception:
                        pass
                    return result
                return original(self, event, *args, **kwargs)

            EventDispatcher.dispatch = traced_dispatch
            self._dispatch_hook_installed = True
        except Exception:
            pass

    def _install_excepthooks(self) -> None:
        original = getattr(sys, "excepthook", None)

        def hook(exc_type, exc, tb):
            try:
                self.record_error(exc, attrs={"exc_type": str(exc_type)})
            except Exception:
                pass
            if original is not None:
                original(exc_type, exc, tb)

        try:
            sys.excepthook = hook
        except Exception:
            pass
        try:
            original_thread_hook = threading.excepthook
        except Exception:
            original_thread_hook = None

        def thread_hook(args):
            try:
                self.record_error(args.exc_value, attrs={
                    "thread": getattr(args.thread, "name", ""),
                    "exc_type": str(args.exc_type),
                })
            except Exception:
                pass
            if original_thread_hook is not None:
                original_thread_hook(args)

        threading.excepthook = thread_hook

    # ---------------------------------------------------------------- persistence
    def _paths(self) -> Dict[str, str]:
        return {
            "events": os.path.join(self._base_dir, "events.jsonl"),
            "metrics": os.path.join(self._base_dir, "metrics.jsonl"),
            "errors": os.path.join(self._base_dir, "errors.jsonl"),
        }

    def _rotate_if_needed(self, path: str) -> None:
        try:
            if os.path.exists(path) and os.path.getsize(path) > 5 * 1024 * 1024:
                for idx in (2, 1):
                    src = f"{path}.{idx}"
                    dst = f"{path}.{idx + 1}"
                    if os.path.exists(src):
                        if os.path.exists(dst):
                            os.remove(dst)
                        os.rename(src, dst)
                os.rename(path, f"{path}.1")
        except Exception:
            pass

    def _writer_loop(self) -> None:
        paths = self._paths()
        batch: list[Dict[str, Any]] = []
        last_flush = time.monotonic()
        while not self._stop.is_set() or not self._queue.empty():
            try:
                item = self._queue.get(timeout=0.25)
            except queue.Empty:
                item = None
            if item is None:
                if self._stop.is_set():
                    break
                continue
            batch.append(item)
            if len(batch) >= 100 or (time.monotonic() - last_flush) >= 0.5:
                self._flush_batch(paths, batch)
                batch = []
                last_flush = time.monotonic()
        if batch:
            self._flush_batch(paths, batch)

    def _flush_batch(self, paths: Dict[str, str], batch: list[Dict[str, Any]]) -> None:
        grouped: Dict[str, list[str]] = {"event": [], "metric": [], "error": []}
        for item in batch:
            kind = item.get("kind")
            if kind in grouped:
                grouped[kind].append(json.dumps(item.get("payload", {}), ensure_ascii=False, default=str))
        for kind, name_key in (("event", "events"), ("metric", "metrics"), ("error", "errors")):
            lines = grouped[kind]
            if not lines:
                continue
            path = paths[name_key]
            try:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                self._rotate_if_needed(path)
                with open(path, "a", encoding="utf-8") as fh:
                    fh.write("\n".join(lines) + "\n")
            except Exception:
                pass

    # ---------------------------------------------------------------- export/query
    def snapshot(self, limit: int = 200) -> Dict[str, Any]:
        with self._lock:
            return {
                "session_id": self._session_id,
                "enabled": self._enabled,
                "http_enabled": self._http_enabled,
                "base_dir": self._base_dir,
                "events": list(self._events)[-max(1, int(limit)):],
                "errors": list(self._errors)[-100:],
                "metrics": get_telemetry().snapshot(sample_rss_now=False),
                "metric_history": list(self._metric_snapshots)[-100:],
                "counts": {
                    "events": len(self._events),
                    "errors": len(self._errors),
                    "metric_snapshots": len(self._metric_snapshots),
                },
            }

    def events_since(self, seq: int = 0, limit: int = 1000) -> list[Dict[str, Any]]:
        with self._lock:
            return [e for e in self._events if e["seq"] > seq][-max(1, int(limit)):]

    def export_zip(self) -> Optional[str]:
        """Create a shareable ZIP of events, metrics, errors and environment."""
        import zipfile

        os.makedirs(self._base_dir, exist_ok=True)
        out = os.path.join(self._base_dir, f"telemetry_export_{self._session_id}.zip")
        try:
            with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
                zf.writestr("snapshot.json", json.dumps(self.snapshot(limit=5000), ensure_ascii=False, indent=2, default=str))
                for name in ("events.jsonl", "metrics.jsonl", "errors.jsonl"):
                    path = os.path.join(self._base_dir, name)
                    if os.path.exists(path):
                        zf.write(path, name)
            return out
        except Exception:
            return None


_GLOBAL: Optional[ActivityTelemetry] = None
_GLOBAL_LOCK = threading.Lock()


def install_app_action_hook(app: Any, kv_dir: Optional[str] = None) -> int:
    """Wrap every ``app.<method>()`` KV binding to capture explicit actions.

    Parsing the .kv files avoids wrapping hundreds of unrelated internal
    methods. High-frequency text/scroll callbacks are skipped deliberately.
    """
    import functools

    if kv_dir is None:
        kv_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "views")
    names: set[str] = set()
    try:
        for root, _dirs, files in os.walk(kv_dir):
            for filename in files:
                if not filename.endswith(".kv"):
                    continue
                text = open(os.path.join(root, filename), "r", encoding="utf-8", errors="replace").read()
                names.update(re.findall(r"\bapp\.([A-Za-z_]\w*)\s*\(", text))
    except Exception:
        return 0

    wrapped = 0
    telemetry = get_activity_telemetry()
    skip_fragments = ("on_text", "on_scroll", "on_touch", "_sample", "_update")
    for name in sorted(names):
        if any(frag in name for frag in skip_fragments):
            continue
        original = getattr(app, name, None)
        if not callable(original) or getattr(original, "_telemetry_wrapped", False):
            continue

        @functools.wraps(original)
        def wrapper(*args, _name=name, _original=original, **kwargs):
            telemetry.record(
                "app_action", f"app.{_name}", origin=f"kv:{_name}",
                attrs={"method": _name, "args": [str(a)[:80] for a in args[:3]]},
            )
            return _original(*args, **kwargs)

        wrapper._telemetry_wrapped = True
        try:
            setattr(app, name, wrapper)
            wrapped += 1
        except Exception:
            pass
    return wrapped


_GLOBAL: Optional[ActivityTelemetry] = None
_GLOBAL_LOCK = threading.Lock()


def get_activity_telemetry() -> ActivityTelemetry:
    global _GLOBAL
    with _GLOBAL_LOCK:
        if _GLOBAL is None:
            _GLOBAL = ActivityTelemetry()
        return _GLOBAL
