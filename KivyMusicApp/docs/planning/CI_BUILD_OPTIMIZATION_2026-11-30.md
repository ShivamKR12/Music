# Research & Plan — GitHub Actions Buildozer CI speed-up (2026-11-30)

## Research
- `.github/workflows/build.yml` currently caches `~/.buildozer` with key `${{ runner.os }}-buildozer-v2-${{ hashFiles('buildozer.spec', 'recipes/**') }}`.
- Every release bumps `version` in `buildozer.spec`, which changes the hash and **invalidates the SDK/NDK cache on every tag** — the main cause of repeated ~15-minute builds.
- Both `buildozer.spec` files already pin requirements and `android.archs = arm64-v8a`; changing either would force a full recompile, so they stay untouched except `version`.
- `ccache` is installed by apt but not configured via `CCACHE_DIR`, and its directory is not cached. Compiled C/C++ objects are discarded between runs.
- No `[build-flags]` section exists; default make parallelism is low.
- `android.skip_update` is not set, so Buildozer may check/download SDK updates each run.

## Plan
1. **Revised with new evidence:** cache both directories. Global `~/.buildozer` (SDK/NDK) uses a daily date-busted key + `hashFiles('buildozer.spec')` with prefix restore-keys; local `.buildozer` (dist/compiled recipes) uses a per-run key containing `github.run_id` + spec hash, with prefix restore-keys so each run saves a fresh entry and never relies on a static stale one. This combination is reported to turn 10–15 min cold builds into ~2 min warm builds. Cache limits: 10 GB/repo, 7-day retention; global SDK/NDK is ~4–6 GB.
2. Do **not** use a static key for local `.buildozer`; use `run_id` + `restore-keys` as above.
3. Configure `CCACHE_DIR=~/.cache/ccache`, cache it with a stable key, and enable ccache via `USE_CCACHE=1` / `CCACHE_MAXSIZE=2G`.
4. Add `[build-flags]` with `makeflags = -j4` and `ninjaflags = -j4` to both spec files (GitHub runners have 4+ cores/16 GB RAM).
5. Add `android.skip_update = True` to both spec files.
6. Keep requirements and `android.archs` unchanged; keep JDK 17 / Python 3.11 setup.
7. Add a CI timing step (`time buildozer ...`) so each run records build duration in logs.
8. Apply further GHA levers: `concurrency` with `cancel-in-progress: true` (only latest push matters), `checkout` with `fetch-depth: 1`, pin `buildozer==1.5.0` and Python 3.11, pre-install `ninja-build` alongside existing deps so Buildozer does not apt-install on its own.
9. Spec-level: pin `kivymd==2.0.0`, `materialyoucolor==3.0.4`, `yt_dlp==2026.11.23` in `requirements`; pin `p4a.branch = master`. `android.archs = arm64-v8a` and `android.ndk_api = 21` are already minimal; keep `debug` builds for CI. Never run `buildozer clean` in CI.
10. Validate YAML with a local parser; commit/push; trigger one tag build and compare duration to previous runs (expected ≤2 min warm vs ~15 min cold).

## Acceptance
- Cache hit on consecutive tags despite version bumps.
- Build log shows `time` output and no full NDK/SDK download after first run.
- APK still produced and released; device install unchanged.
