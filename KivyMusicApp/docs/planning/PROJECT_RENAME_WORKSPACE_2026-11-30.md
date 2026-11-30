# Research & Plan — dedicated workspace, repo and unified naming (2026-11-30)

## Research
- Current repo root: `C:\Users\Shivam\Desktop\Music`, GitHub `ShivamKR12/Music`. The app lives in `KivyMusicApp/` with root-level `GEMINI.md`, `AGENTS.md`, `buildozer.spec`, `requirements.txt`, `.github/workflows/build.yml`, `.opencode/`, `docs/api/`.
- User-visible names disagree: splash says **Melodify**, build title says **Kivy Music**, package id `org.shivam.music.kivymusicapp`, folder/repo `KivyMusicApp`/`Music`, artifact `kivymusicapp-*.apk`.
- `git subtree split --prefix=KivyMusicApp` can preserve all commits that touched the app in a new root-level history. `gh` is authenticated as `ShivamKR12` with `repo`/`workflow` scopes, so a new repo can be created and pushed.
- Debug-stage app: backward compatibility with `org.shivam.music.kivymusicapp` installs is explicitly not required; users can uninstall/reinstall.
- Python 3.13.3 on Windows vs Python 3.11 on CI: p4a/Buildozer build-host constraint means the CI interpreter cannot blindly match the dev host. Pin all shared runtime libraries exactly and document the one deliberate build-host difference.

## Decisions
1. Canonical product name: **Melodify**. Workspace: `C:\Users\Shivam\Desktop\Melodify`. GitHub repo: `ShivamKR12/Melodify`. Package id: `org.shivam.music.melodify`. APK: `melodify-<version>-arm64-v8a-debug.apk`. Splash stays "Melodify".
2. Internal Python class `MusicApp` remains an implementation identifier (not user-facing); renaming it would add churn without user-visible benefit. Document this as a deliberate trade-off.
3. History: `git subtree split --prefix=KivyMusicApp` → clone into new workspace → add root-level docs/spec/workflow/.opencode → push to new GitHub repo. Old `Music` repo left untouched as historical archive.
4. Version: semantic `MAJOR.MINOR.PATCH`, current `0.1.15`. Tag `vX.Y.Z` only. Patch = fix, minor = feature, major = breaking/renamed API. No automatic build on ordinary commits; batch related commits then tag. `workflow_dispatch` for ad-hoc debug builds.
5. Rules: write `RULES.md` covering commits (Conventional Commits), when to push, when to tag/build, worktrees (`/worktree-swarm`), telemetry evidence, verification tiers, and no-backward-compat policy for this debug app.
6. Dependencies: `requirements.lock.txt` with exact Windows-verified versions; buildozer.spec pins kivy/kivymd/materialyoucolor/yt-dlp/pillow/requests/urllib3/asynckivy; CI pins buildozer/cython and uses stable cache keys.

## Steps
1. Commit any pending source changes in current repo; ensure clean tree.
2. `git subtree split --prefix=KivyMusicApp -b melodify-split`.
3. `git clone -b melodify-split <current repo> C:\Users\Shivam\Desktop\Melodify`.
4. Copy root support files into new repo (GEMINI.md, AGENTS.md, buildozer.spec, requirements.txt, .github, .opencode, docs/api, review package as `Review_Package/`).
5. Rename user-facing strings, package id, spec title/name/artifact naming; update docs.
6. Write `RULES.md` and `requirements.lock.txt`; add naming verification test.
7. Run test battery from new workspace.
8. Create GitHub repo `ShivamKR12/Melodify` and push; set origin.
9. Optionally move the active OpenCode session working directory to the new workspace.

## Acceptance
- New workspace contains app at root, not nested in `KivyMusicApp/`.
- New repo has meaningful history (subtree commits preserved).
- `grep` finds no stale user-facing `KivyMusicApp`/`Kivy Music` names except historical docs and internal identifiers.
- `RULES.md`, pinned deps, and unified naming verified by tests.
