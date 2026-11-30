# Verification Results — 2026-11-30 Content, Touch & Typography Pass

Status uses `GEMINI.md` §20–§25 tiers. Headless passes prove logic/routing only; device proof is called out explicitly.

## Issues → resolution

| Report | Root cause | Fix | Tier |
|---|---|---|---|
| Hour-long compilations in regulars | 71 tracks >60 min in DB, no duration gate | `utils/content_filters.py::is_compilation()` — >15 min or jukebox/full-album markers; applied to all DB track reads + search results by `models/database.py` wrapper and `SearchCoordinator` | Implemented + headless verified (DB 500 → 331 regular tracks, none >15 min) |
| Search bar highlight/size mismatch | KivyMD filled `MDTextField` draws square bottom corners (`radius[0], radius[1], 0, 0`) and a state layer | Full pill radius from live height, transparent state layer/line colours, clear button inside pill | Implemented; **visual device screenshot still needed** |
| Library row clicks do nothing | `EmbeddedRecycleView` manually re-dispatched touches, so `touch.grab_current` was unset and `ButtonBehavior.on_touch_up` never dispatched `on_release` | Restored standard Kivy dispatch (`super().on_touch_*`); `always_release=True` on rows | Implemented + headless regression; **device re-test needed** |
| Library chips don't switch | `DirectionalHorizontalScrollMixin.on_scroll_start()` returned False unconditionally → `ScrollView.on_touch_down` never grabbed/scheduled child tap delivery | Return KivyMD/ScrollView result so taps reach chips; arbitration remains in `on_scroll_move` | Implemented; **device re-test needed** |
| Precise scrolling / overshoot | KivyMD `StretchOverScrollStencil` has friction 0.015 → long fling + stretch | `PreciseScrollEffect` (friction 1.0, velocity always 0, no stretch) swapped into every `MDScrollView` after construction | Implemented + headless test; **device feel check needed** |
| Stuck button highlights | KivyMD `StateLayerBehavior` clears only in `_on_release`, skipped for off-widget/up outside; grabs bypassed it | Global `on_touch_up` / off-widget `on_touch_move` reset of `_state` + state layer for icon buttons, FABs, list items, cards, chips; `always_release=True` | Implemented + headless test; **device re-test needed** |
| Lyrics tofu (Hindi, e.g. Gehraiyaan) | Global font Roboto has no Devanagari; `resolved_unicode_font_name` was set to `"Roboto"` | Bundled OFL `fonts/NotoSansDevanagari.ttf` (verified Latin + Devanagari cmap), registered as `AppUnicodeFont` and used for lyrics/song titles while UI stays Roboto | Implemented + cmap verified; **device visual check needed** |
| Lyrics sync drift | Full-screen tracker ignored `lyrics_timing_offset` while parser applied it | Tracker adds the same offset before `find_active_line_index` | Implemented + headless static regression |
| Spotify filter chip always empty | Spotify provider is metadata/import only; chip routed `search(provider="spotify")` | Removed chip; kept Spotify URL import; honest search copy | Implemented + headless check |
| JioSaavn badge says "320kbps HD" | Hardcoded badge + headphones icon for local matches | Badge now "JioSaavn", HD icon (`high-definition-box`) used consistently | Implemented + headless check |
| Better default artwork | (Your uncommitted 512×512 music-note `album_art.png`) | Left your change intact and included it in the release commit | Implemented (your asset) |

## Test tiers

- **Unit / headless:** `tests/test_ui_interaction_regressions.py` extended with compilation filtering, font, scroll, badge, provider and tracker checks; all pass. `test_simpmusic_ui_ux_parity.py`, `test_lyrics_engine_and_math.py` pass.
- **Integration / headless:** full 25-suite battery **25/25 PASSED** (233.15 s, 200.55 s, 228.03 s and finally **177.11 s** after the screen-level tap fallback), zero crashes or regressions (`tests/run_all_tests.py`, 2026-11-30). DB-backed suites load 331 regular tracks (compilations/AI/tutorials filtered).
- **Device:** SM-A176B was disconnected during this pass. No new APK has been installed/tested yet. Build tag `v0.1.9` is prepared; release APK must be downloaded and probed after the phone reconnects.
- **Performance:** no benchmark change expected from these fixes (font asset adds ~642 KB to APK). Previous startup record `raw_new_20261127_POST_INTERACTION_20261127.json` remains valid.

## Device findings after v0.1.9 install (2026-11-30)

- Install succeeded after full `pm uninstall` (signing key changed between tags); `versionName=0.1.9`, cold `am start -W TotalTime: 447 ms`.
- **Search pill defect confirmed:** the pink fill has square bottom corners while the grey pill is rounded. KivyMD's filled `MDTextField` ignores custom fill colours while `theme_bg_color == "Primary"` and always draws `radius[0], radius[1], 0, 0`. Fixed in source by `theme_bg_color: "Custom"`.
- **Library row taps still did nothing** while chips worked. Root cause: `EmbeddedRecycleView.on_touch_down` re-checked ancestor `ScrollView.collide_point()` against an already-transformed touch, rejecting every row. Guard removed; standard Kivy dispatch retained.
- Screenshots saved in `06_Runtime_Evidence/Screenshots/v019_*.png` in the review package.

These two fixes are queued for v0.1.10; re-test on device is required.

## Remaining proof required on device
Re-test search pill shape, row taps, absence of stuck highlights, precise scroll feel, Hindi lyrics glyphs and sync on "Gehraiyaan", and the library crash repro after v0.1.10 install.
