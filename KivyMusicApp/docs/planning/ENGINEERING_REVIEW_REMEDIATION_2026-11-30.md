# Research & Plan — engineering review remediation (2026-11-30)

## Research method
The senior-engineer review inspected v0.1.9. Current source is newer (v0.1.15 + telemetry). Before changing anything, verify each finding against current source with `grep`/reads:

| # | Review finding | Current status to verify | Files |
|---|---|---|---|
| R1 | `resolve_and_play_track()` holds `self.lock` while `cleanup_player()` joins render thread | grep `with self.lock`, `join(timeout` | `services/audio_engine.py` |
| R2 | Stale remote callbacks can start wrong track; no generation checks | grep `cancel_event`, `play_request_id`, `Clock.schedule_once` | `services/audio_engine.py` |
| R3 | Android waits for full download before playback | inspect Android branch / `BufferManager.on_ready_to_play` | `services/audio_engine.py`, `buffer_manager.py` |
| R4 | Startup DB reads on UI thread | inspect bootstrap warmup + `populate_home_screen_data` | `app_core/bootstrap.py`, `catalog_coordinator.py` |
| R5 | ASCII-only normalization in cross-provider matching / dedupe | grep `[^a-zA-Z0-9]` | `music_provider_router.py`, `recommendation_scoring.py` |
| R6 | `"nocheckcertificate": True` in yt-dlp options | grep setting | `services/youtube_extractor.py` |
| R7 | Duplicate desktop stream (FFmpeg + BufferManager) | inspect desktop play path | `services/audio_engine.py`, `buffer_manager.py` |
| R8 | Frame telemetry measures Clock dt, not presented frames | confirmed from source; needs Perfetto/FrameTimeline plan | `services/telemetry_service.py` |
| R9 | Buffer stall counter never fed from decoder starvation | grep `decoder_stalled` call sites | `buffer_manager.py`, `audio_engine.py` |
| R10 | Foreground-service state optimistic | grep `foreground_service_running` | `services/android_media_lifecycle.py` |
| R11 | `android.api = 33` vs Play 36 requirement | check spec + p4a support | `buildozer.spec` |
| R12 | Global Kivy `Animation` monkeypatch with swallowed exceptions | inspect `main.py` | `main.py` |
| R13 | Dependency reproducibility | current specs now pin runtime + Buildozer 1.5.0; Python dev 3.13 vs CI 3.11 remains | `requirements*.txt`, workflow |

## Plan
1. Verify findings against current source; mark each **Confirmed**, **Already fixed**, or **Documented trade-off**.
2. Phase 1 (correctness) first: audio teardown lock, playback generations, Unicode normalization, TLS verification.
3. Phase 2 (responsiveness): async startup reads, duplicate stream, stall instrumentation, Perfetto plan, Animation patch isolation.
4. Phase 3 (platform): service ACK, target API decision, platform feature matrix doc.
5. Add regression tests for each code fix; run 26-suite battery.
6. Rebuild ONE APK only after a batch of fixes (no per-change CI churn).
7. Save evidence into review package and refresh ZIP.

## Constraints
- No new features until playback pipeline reliability is demonstrably improved.
- No claim of device verification without an actual device run.
- Keep telemetry active during fixes to capture before/after evidence.
