# Research & Plan — Library screen interaction sweep (2026-11-30)

## Research
- Library KV (`views/screens/library.kv`) exposes: 6 filter chips (Library, Playlists, Songs, Albums, Artists, Downloaded), 4 collection cards (Favorites, Artists, Most Played, Downloaded), `recently_added_list` and `library_list` EmbeddedRecycleViews, playlists grid, and a folder FAB.
- `CatalogCoordinator.select_library_filter()` switches in-place for Library/Playlists/Songs and calls `open_album()` / `open_artist()` / `show_downloaded()` for the others. `show_favorites()` / `show_downloaded()` / `open_album()` / `open_artist()` call `switch_screen(...)`.
- `NavigationCoordinator.switch_screen()` pushes history and `go_back()` pops it; bottom-nav bar is only active on home/search/library.
- Recycled rows use `TrackListItem.on_release` -> `app.play_selected_track`. A screen-level fallback exists in `views/screens.py` for LibraryScreen rows but not yet for generic sub-screens.

## Plan (device, v0.1.11 installed)
1. Relaunch app, open Library tab.
2. Tap each collection card: Favorites, Artists, Most Played, Downloaded → screenshot after each; check screen name and back path.
3. Tap each filter chip: Library, Playlists, Songs, Albums, Artists, Downloaded → screenshot; check view changes and back path.
4. On Songs view, tap several song rows → check playback and screen.
5. Try hardware Back and on-screen chevrons from each sub-screen → check return to Library.
6. Record every failed/repeated issue with screenshot id; update Known_Issues and Review_Handoff.
7. Fix only deterministic blockers; batch into one source change; no APK rebuild unless approved.

## Success criteria
Every card/chip/row is marked Verified-working or Verified-broken with screenshot evidence; no issue is assumed from source alone.
