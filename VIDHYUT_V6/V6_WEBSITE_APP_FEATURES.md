# Vidhyut V6 — Website & App Builder additions

Added to the existing V4-derived Dev Agent in this V6 working copy:

1. **Complete project generation:** static HTML/CSS/JavaScript website and full-stack Flask + SQLite starter.
2. **Frontend/backend:** responsive starter frontend, Flask JSON API, server routes and SQLite persistence.
3. **Database integration:** SQLite database and parameterized inserts for the starter notes API.
4. **Debugging:** static scan, safe deterministic auto-fixes, test execution and rollback-aware edits. Logic bugs are reported for Gemini to propose a patch; edits still pass the existing approval/backup/syntax/test safeguards.
5. **Browser testing:** Playwright Chromium local-preview smoke test, restricted to the local project server. It tests static HTML pages; it does not currently launch arbitrary backend server code.
6. **Windows EXE:** PyInstaller one-file packaging for Python entry points, with explicit approval. Not a generic HTML-to-EXE converter.
7. **Git:** uses existing local-only Git integration; status is available per project. No remote push/publish is performed.
8. **ZIP export:** explicit approval; excludes credential files, virtual environments, caches, node_modules, Git metadata and build folders.

## Verification

- `compileall` passed for changed Python modules.
- Full unittest suite: **39 passed**.
- This build environment did not have PyQt6, Flask or PyInstaller installed. Therefore GUI launch, a live Flask server, and Windows EXE generation were not executed here. Install project requirements on the target Windows PC before using those features.
- Playwright Python package was present in this build environment; Chromium browser installation was not confirmed.

## Added/updated files

- `core/dev_agent/app_builder.py`
- `core/dev_agent/tools.py`
- `tools/registry.py`
- `ui/dev_tab.py`
- `requirements.txt` (Flask dependency)
- `tests/test_app_builder.py`
- `README.md`
