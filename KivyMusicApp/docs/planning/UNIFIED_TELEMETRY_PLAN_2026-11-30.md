# Research & Plan — Unified Activity / Metrics / Trace Telemetry (2026-11-30)

## Research (current source)

- `services/telemetry_service.py` already provides bounded Tier-4 **metrics**: startup stages, TTFA, buffer stalls/safety, frame pacing, RSS, DSP CPU, network counters, provider outcomes. `get_telemetry()` is a process singleton; `snapshot()` returns all counters. It has **no event log, no traces, no export/sharing**.
- `services/logger.py` writes five-level logs to a platform-specific file but is not structured/queryable and has no trace IDs.
- `models/db_worker.py` demonstrates the required pattern for background IO: daemon worker + queue, no UI-thread blocking.
- `services/youtube_extractor.py::redact_sensitive_text()` already redacts signed URLs, `po_token`, cookies and auth headers — telemetry must reuse it before persisting or serving any attribute.
- Kivy/KivyMD widgets dispatch `on_press` / `on_release` / `on_active` through `EventDispatcher.dispatch`; wrapping that method centrally captures **all explicit user taps** without editing 200+ KV bindings. High-frequency `on_text` must be excluded to avoid overhead.
- Implicit actions originate in coordinators/services (screen switches, playback, DB writes, fetches, worker completions). These can be recorded by calling the new event API from the existing lightweight hooks (`AppBootstrap`, `NavigationCoordinator`, `PlaybackUICoordinator`, `AudioEngine`, `SearchCoordinator`) using explicit `trace_id` propagation into worker closures.
- Android build has `INTERNET` permission; a `ThreadingHTTPServer` bound to `0.0.0.0` in a daemon thread is sufficient for same-WiFi sharing from the phone to the Windows host. A random access token written to a file prevents accidental exposure.

## Design: three complementary layers, one store

1. **Activity events** — every explicit user action (button/chip/list taps via a guarded `EventDispatcher.dispatch` wrapper) and implicit app action (lifecycle, navigation, playback state changes, DB writes, provider calls, lyrics/artwork fetches, worker completions). Each event: UTC time, monotonic offset, session/event id, category, name, origin `file:line:function`, thread, duration, attributes, trace/parent ids.
2. **Metrics** — reuse `PerformanceTelemetry.snapshot()`; sample on a slow Clock interval into periodic metric snapshots so the export contains a time series, not just final values.
3. **Traces** — `start_trace(name)` creates a correlation id stored in thread-local context; worker closures receive the id explicitly and record child events with `parent_id`. Errors capture a bounded stack trace and link to the originating trace. `sys.excepthook` and `threading.excepthook` record fatal/background exceptions.
4. **Store** — append-only JSONL (`events.jsonl`, rotated at 5 MB × 3) + `metrics.jsonl` + `errors.jsonl`, written by a daemon queue worker. In-memory ring buffer serves live queries. `export_zip()` produces a single shareable archive.
5. **Sharing** — localhost/LAN HTTP server (`0.0.0.0:8765`, token-protected) with `/health`, `/snapshot`, `/events?since=`, `/metrics.csv`, `/download`. From Windows: `http://<device-ip>:8765/snapshot?token=...`; from Android: `adb forward tcp:8765 tcp:8765` then `http://127.0.0.1:8765/...`.

## Safety / constraints

- No widget or property mutation from telemetry worker threads; all captures happen on the calling thread, only persistence is background.
- Cap event rate (dedupe high-frequency events; ring buffer max 5,000; drop oldest) and skip payloads containing secrets via existing redaction helper.
- Default ON for local event capture; HTTP server ON by default but token-protected. Settings rows to disable either.
- Never log credentials, cookies, signed stream URLs, PO tokens, or raw file paths containing personal data beyond app dirs.
- Preserve existing `PerformanceTelemetry` API and tests; new module is additive.

## Implementation order

1. `services/activity_telemetry.py` (events, traces, writer, redaction, export).
2. `services/telemetry_http.py` (LAN/ADB-forwarded HTTP endpoints).
3. Hook central dispatch + lifecycle/navigation/playback/search/worker origins.
4. Settings toggles + bootstrap start.
5. Tests (unit + headless HTTP), full battery, benchmark overhead check.
6. One APK build only if device verification of the sharing endpoint is required (this is a big change, so justified).
7. Save results into the review package and refresh the ZIP.

## Acceptance

- Starting an action and its async completion share a `trace_id`; an error links to its origin event.
- Events, metrics and errors appear in the JSONL store and in `/snapshot`.
- `/download` yields a ZIP readable on the Windows host.
- No measurable frame-pacing regression in the headless benchmark.
- 25+ suite battery passes.
