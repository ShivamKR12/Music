# Research & Plan — consolidated device verification, 2026-11-30

## Research findings (vendored docs + installed sources)

1. **Nested `RecycleView` taps.** Kivy `ScrollView.on_touch_down()` only calls `simulate_touch_down()` after `scroll_timeout` via `_change_touch_mode()`. A child `RecycleView` must NOT re-dispatch touches manually: that leaves `touch.grab_current` unset, so `ButtonBehavior.on_touch_up()` early-returns and `on_release` never fires (`kivy/uix/behaviors/button.py:161-179`). Screen-level `on_touch_up()` receives window coordinates and is a reliable fallback path (`views/screens.py::dispatch_recycled_row_tap`).
2. **Directional chip scroll.** `ScrollView.on_touch_down()` returns early when `on_scroll_start` returns False, so `DirectionalHorizontalScrollMixin` must return the super result, not False, or chips never receive taps.
3. **Precise scrolling.** KivyMD `MDScrollView` forces `StretchOverScrollStencil` (friction 0.015 → long fling + stretch). `PreciseScrollEffect` sets friction 1.0, zeroes velocity in `update_velocity`, and no-ops `convert_overscroll`.
4. **State-layer highlights.** KivyMD `StateLayerBehavior` clears only in `_on_release`; an off-widget release with `always_release=False` skips it. Fix: `always_release=True` + reset `_state`/`state_layer_color` on touch-up and off-widget move (`utils/interaction_state.py`).
5. **Search pill shape.** KivyMD filled `MDTextField` draws `radius[0], radius[1], 0, 0` and ignores custom fill colours while `theme_bg_color == "Primary"`. Fix: `theme_bg_color: "Custom"` + 28dp radius.
6. **Mixed-script glyphs.** Kivy 2.3 sdl2 text provider has no Pango fallback; `font_name` cannot be a list. Bundled OFL `NotoSansDevanagari.ttf` covers Latin + Devanagari (cmap verified 551 glyphs), registered as `AppUnicodeFont` for lyrics/titles only; UI stays Roboto.
7. **Lyrics sync.** Parser applies `lyrics_timing_offset` to timestamps; the full-screen tracker must add the same offset to the playhead before `find_active_line_index`.

## Plan for this pass (no code changes until evidence collected)

| Step | Action | Evidence saved |
|---|---|---|
| 1 | Install latest available APK (v0.1.11; source `c0a7034` not rebuilt yet) | versionName, install log |
| 2 | Cold launch + `am start -W`, logcat capture, screenshot Home/Search/Library | `Screenshots/v0111_*.png`, logcat |
| 3 | Search pill + clear X + provider chips + debounce typing | screenshot, logcat |
| 4 | Library: chips, FAB sheet, row tap, vertical scroll stop | screenshots, logcat |
| 5 | Settings: highlight reset on touch-up / off-widget; AI toggle | screenshots |
| 6 | Player: headphone dialog, swipe actions, queue sheet single-line + artwork, lyrics Hindi glyphs/sync | screenshots |
| 7 | Performance: cold/warm launch, jank, PSS, DSP/CPU where available | CSV + notes |
| 8 | Decide if a single rebuild is justified (only for a big/deterministic fix) | documented decision |
| 9 | Fold all evidence into review package + ZIP, update AGENTS.md with recurring patterns | package files |

## Success criteria
- Every screenshot is saved with a version tag and description.
- Each reported issue is marked Verified / Partially verified / Not verified with evidence.
- No claim of device verification without an on-device observation.
- No APK rebuild for cosmetic or one-line changes; rebuild only if a confirmed blocking defect needs a deterministic fix.
