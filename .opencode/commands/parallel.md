---
description: Break $ARGUMENTS into parallel research, implementation, test and CI audit tracks
subagent: false
---

Task: $ARGUMENTS

Run this as a coordinated, multi-track workflow. Do not serialize the independent tracks.

1. **Research track** — launch `@researcher` with the precise slice of `$ARGUMENTS` that needs codebase mapping (UI/audio/yt-dlp hooks). Ask for file:line findings only, no edits.
2. **Implementation track** — in the current session, implement the Python/KV changes cleanly using the researcher's map. Keep changes scoped to the request; do not "fix" unrelated architecture.
3. **Test track** — launch `@tester` to add or update headless tests for the changed behaviour and run them. Require exact pass/fail output and a list of what was mocked.
4. **Parallel audit track** — launch `@reviewer` and `@android-build` together:
   - `@reviewer`: check the new code for UI-thread blocking, audio lifecycle leaks and Android-only crashes.
   - `@android-build`: check `buildozer.spec` and `.github/workflows/*.yml` for missing requirements, permission changes, version/cache mistakes.
5. Collect all four reports. For every finding, apply the fix only if it is confirmed by evidence; record deliberate non-fixes as trade-offs.
6. Finish with a status table: Designed / Implemented / Verified (Unit, Integration/Headless, Device, Performance), plus the exact commands used to verify.

Do not wait for a full CI APK build unless $ARGUMENTS explicitly requires a device/build verification.
