# VIDHYUT V6 — Gemini-powered Windows assistant

V6 is a separate development copy based on the uploaded V4 source. V4 files were retained; V6 adds a control-center tab, SQLite knowledge store, persistent audit history, local workflow runner, offline policy, ZIP / duplicate / media helpers, script inspection and emergency-stop state.

## AI backend
- **Gemini API only. No local AI model.**
- No Ollama, llama.cpp, LM Studio, local model downloads or local model inference.
- SQLite, Python standard library and existing V4 dependencies provide local support.
- Gemini features require internet and a valid API key configured in the existing Settings tab.

## Run on Windows 10
1. Install 64-bit Python 3.11 or newer.
2. Extract the V6 ZIP to a normal user-writable folder (not `C:\Windows` or `Program Files`).
3. Run `run_dev.bat`, or manually:
   ```
   python -m venv venv
   venv\Scripts\activate
   python -m pip install --upgrade pip
   pip install -r requirements.txt
   python main.py
   ```
4. Configure the Gemini API key in SETTINGS. Connect Google accounts in ACCOUNTS if Gmail / Calendar are needed.
5. Open **V6 CONTROL** in the top navigation. The SET / CHANGE PIN control uses Windows keyring / DPAPI-backed secret storage; if secure OS storage is unavailable, it refuses to save the PIN.

## New V6 commands
- `V6 system status` — CPU/RAM/disk/process/battery (battery only where available).
- `offline status` — online/offline availability.
- `save this in V6 knowledge under projects: ...`
- `search V6 knowledge for ...`
- `find duplicate files in ...`
- `zip folder ...` / `extract ...` — asks for approval; archive traversal is blocked.
- `convert ...mp4 to ...mp3` — requires FFmpeg already installed; source MP4 is preserved.
- `scan scripts in ...` — heuristic warnings only, not an antivirus verdict.
- `show V6 audit history`
- `emergency stop` — blocks new V6 workflow execution; it does not terminate already-running external processes.

## Existing V4 capabilities reused
Gemini conversation engine, memory/history, Gmail/Outlook OAuth, Good Morning briefing, Playwright browser, PC file manager, volume control, reminders/task plans, voice input/TTS, Dev Agent backups/tests/rollback, approval dialogs, settings, sports and other existing tabs are preserved.

## Feature status — honest limitations
| Capability | V6 status |
|---|---|
| Smart Brain / Hindi-English | Reuses Gemini + V4 context and memory; no local model |
| PC monitoring | Added low-overhead telemetry; V4 app/volume/file controls reused |
| File manager | V4 operations reused; V6 adds safe ZIP, duplicate detection and MP4→MP3 helper |
| Autonomous developer | Existing V4 Dev Agent reused; not rewritten |
| Gmail manager | Existing OAuth, read, draft/send approval and Good Morning briefing reused |
| Task automation | V4 plans/reminders plus V6 allowlisted local workflow runner; not arbitrary unattended desktop workflows |
| Browser agent | Existing Playwright controller reused; form submission remains subject to approval/safety |
| Voice | Existing V4 microphone recognition and TTS reused; online speech recognition requires internet |
| Knowledge base | Added SQLite notes/search; TXT/PDF/DOCX bulk import UI is not implemented |
| Security | Approval gates + audit trail + heuristic script scanner; not antivirus/EDR or continuous integrity monitoring |
| Notifications | Existing V4 UI notices and reminder polling; full notification inbox/filter UI is not implemented |
| Offline mode | Added connectivity policy; Gemini/Gmail/browser are reported unavailable offline |
| Face recognition | **Not implemented.** No biometric images are collected. Use V4 password lock / Windows sign-in; optional V6 PIN is a fallback, not face recognition |
| Desktop screen Q&A | **Added limited support.** A floating Quick Ask button appears while Vidhyut is minimized; pressing Analyze explicitly captures the primary display and sends it to Gemini. No background monitoring, live OCR, or global keyboard/mouse injection |

Face recognition was not added because a safe, reliable biometric enrollment and verification flow could not be validated in this environment. Face matching must not be the sole factor for sensitive actions. The V6 PIN is protected by OS secret storage when available, and sensitive operations still use the existing V4 approval dialog.

## Security notes
- Existing approval dialogs remain authoritative for destructive / external actions.
- V6 ZIP extraction rejects path traversal; copy/move refuses to overwrite.
- V6 MP4 conversion never deletes the original.
- V6 workflow execution uses a small allowlist; arbitrary shell commands are not accepted.
- V6 audit events store tool names and outcomes, not tool arguments or credentials.
- Never paste API keys, OAuth secrets or PINs into chat.
- Emergency stop blocks V6 workflow tasks; it is not a process killer and does not cancel a browser request already in progress.

## Tests
Run from the V6 folder:
```
python -m compileall -q .
python -m unittest discover -v
```
The suite includes original V4 tests plus V6 regression tests. Run acceptance tests on the target Windows 10 PC for PyQt6, microphone, Gmail OAuth, browser profiles, DPAPI/keyring, volume and hardware-specific behaviour. Those cannot be fully verified on a non-Windows build host.

## Release package
`python package_release.py` creates a clean source ZIP beside the project folder and excludes common caches and local secrets.

## Website & Windows app builder (Dev Agent)

The Dev Agent can generate a static HTML/CSS/JS site or a full-stack Flask + SQLite starter. Gemini can then customize frontend pages, backend routes and database logic through the existing approved change transaction. It provides workspace-scoped static scanning and allow-listed test debugging, local Playwright Chromium smoke tests (static HTML entry pages), approved one-file PyInstaller packaging for Python desktop entry points on Windows, local Git status/history/automatic local commits, and approved ZIP export. ZIP export excludes credential files, virtual environments, caches, build output and `.git`. Backend behavior is checked with project tests. Browser tests require `python -m playwright install chromium`. No dependencies are installed automatically; no remote Git push, deployment or publishing is performed.


## Vidhyut self-update (Windows onedir builds)

The Dev Agent now has `dev_self_update_status` and `dev_prepare_self_update`. The source workspace must be the complete Vidhyut source tree (`main.py`, `requirements.txt`, `assets/`) and its static scan plus automated tests must pass. On Windows, after explicit GUI approval, it builds an onedir `VIDHYUT.exe` with PyInstaller and stages the new folder beside the installed app. The app must be installed in a dedicated folder named `Vidhyut`; the app writes an install marker on first launch. The helper waits for the user to close Vidhyut normally, renames the old install to a timestamped backup, installs and starts the new build, and restores the backup if the new process exits within 90 seconds. It never force-kills the process, elevates privileges, bypasses execution policy, downloads updates, or replaces a generic folder. The actual EXE swap must be acceptance-tested on the target Windows PC.

## Floating assistant and self-upgrade

See `docs/FLOATING_ASSISTANT_AND_SELF_UPGRADE.md` for the minimized-screen Quick Ask dock, screenshot privacy behavior, and Windows self-upgrade/rollback workflow.


## Terminal tab
Top bar → **TERMINAL**: CMD-style shell (typed by you only; never exposed to Gemini). See `SELF_REPAIR_GUIDE_AND_FIXES.md` for usage, the self-repair (Dev Agent) guide and the list of fixes.
