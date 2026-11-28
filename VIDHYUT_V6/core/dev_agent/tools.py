"""Gemini-callable Dev Agent tools (registered in tools/registry.py).  Every function works ONLY inside the
configured coding workspace; all the real logic + safety lives in the pure-Python modules next to this file."""
import json
import re

from core import config
from core.dev_agent import backup, engine, git_integration, languages, runner, safety, scaffold, scanner, tree
from core.tooling import safe, safe_once


def _approver(action, fields, note=""):
    from core.approvals import request_approval
    return request_approval(action, fields, note=note) is not None


def _root():
    return engine.workspace()


def _guard(fn):
    """Turn SafetyError into a plain message for the model."""
    import functools

    @functools.wraps(fn)
    def inner(*a, **k):
        try:
            return fn(*a, **k)
        except safety.SafetyError as exc:
            return f"BLOCKED by safety rules: {exc}"
    return inner


@safe
@_guard
def dev_status() -> str:
    """Dev Agent status: workspace folder, auto-fix / auto-test / git settings, installed compilers."""
    root = _root()
    tc = languages.toolchains()
    return (f"Workspace: {root}\nAuto-fix errors without asking: {engine.flag('dev_auto_fix')}\n"
            f"Auto-run tests after changes: {engine.flag('dev_auto_tests')}\nGit history: {engine.flag('dev_git')} "
            f"(git installed: {tc['git']})\nInstalled toolchains: " + ", ".join(k for k, v in tc.items() if v) +
            f"\nBackups kept: {len(backup.list_backups(root, 100))}\n"
            "Hard rules: only this folder is touched; system files, API keys/passwords and VIDHYUT core files are protected.")


@safe
def dev_supported_languages() -> str:
    """List the programming languages the Dev Agent can write/edit and which syntax checkers are installed."""
    return languages.supported_text() + "\nStarter templates: " + ", ".join(scaffold.languages_available())


@safe
@_guard
def dev_project_tree(subfolder: str = ".", depth: int = 4) -> str:
    """ASCII tree diagram of the coding workspace (or a sub-folder of it)."""
    root = _root()
    return tree.render(root, safety.resolve(root, subfolder), max(1, min(int(depth), 8)))


@safe
@_guard
def dev_read_file(relative_path: str) -> str:
    """Read a source/text file from the coding workspace (max 200 KB). API keys / passwords inside are hidden as
    [REDACTED]; secret files (.env, *.pem, credentials*.json ...) cannot be read. For edits use dev_replace_in_file."""
    root = _root()
    if safety.is_secret_path(relative_path):
        return "BLOCKED: secret/credential files are never read by the Dev Agent."
    p = safety.resolve(root, relative_path)
    if not p.is_file():
        return "File not found."
    if p.stat().st_size > 200_000:
        return "File is larger than 200 KB."
    try:
        return safety.redact(p.read_text(encoding="utf-8"))
    except UnicodeDecodeError:
        return "Not a UTF-8 text file."


@safe
@_guard
def dev_scan_project(subfolder: str = ".") -> str:
    """Scan the coding workspace for syntax errors and common bugs in all supported languages (nothing is executed).
    Errors include a few lines of code context so you can fix them right away."""
    root = _root()
    rep = scanner.scan_project(root, safety.resolve(root, subfolder))
    out = rep.text(50)
    for e in rep.errors[:5]:
        out += f"\n\nCONTEXT {e.file}:{e.line}\n{scanner.context(root, e.file, e.line)}"
    if rep.errors:
        out += "\n\nFIX the errors now with dev_replace_in_file / dev_apply_changes (fix_error=true) - no need to ask the user."
    return out


@safe_once
@_guard
def dev_auto_fix() -> str:
    """Scan the workspace, automatically apply all SAFE code cleanups (backup + tests + rollback included) and list the
    remaining errors that still need a real fix."""
    return engine.auto_fix(_root(), _approver)


@safe_once
@_guard
def dev_apply_changes(files_json: str, reason: str, fix_error: bool = False) -> str:
    """Create or replace project files as ONE safe change set.  files_json is a JSON object {"relative/path.ext":
    "full file content", ...}. Flow: validation -> backup -> write -> syntax check -> automated tests -> git commit;
    any failure is rolled back automatically. Overwriting needs user approval, except when fix_error=true AND the file
    really has a detected error (then it is fixed silently). Brand-new files need no approval. Works for ANY language."""
    try:
        files = json.loads(files_json)
        if not isinstance(files, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in files.items()):
            raise ValueError
    except Exception:
        return 'files_json must be a JSON object like {"src/app.py": "print(1)"} (path -> full content).'
    return str(engine.apply_changes(_root(), files, reason, _approver, fix_error=bool(fix_error)))


@safe_once
@_guard
def dev_replace_in_file(relative_path: str, old_text: str, new_text: str, reason: str, fix_error: bool = False) -> str:
    """Targeted edit: replace old_text (must occur exactly once) with new_text inside one workspace file.
    Same safety flow as dev_apply_changes; keeps API keys / secrets in the file untouched. Use fix_error=true to
    repair a detected error without asking."""
    return str(engine.replace_in_file(_root(), relative_path, old_text, new_text, reason, _approver, fix_error=bool(fix_error)))


@safe_once
@_guard
def dev_create_project(name: str, language: str) -> str:
    """Create a starter project (hello-world + tests where possible) in a new sub-folder of the workspace.
    language: python, javascript, typescript, c, cpp, go, rust, java, html, php, ruby, bash."""
    files, info = scaffold.files_for(language, name)
    if files is None:
        return info
    return str(engine.apply_changes(_root(), files, f"create {language} project {name}", _approver))


@safe
@_guard
def dev_run_tests(kind: str = "auto") -> str:
    """Run the project's automated tests (python unittest/pytest, node --test, go test, cargo test). kind: auto or the
    runner name. Allow-listed commands only, no shell, API keys hidden from the test process."""
    root = _root()
    if not engine.flag("dev_auto_tests") and not _approver("Dev Agent: run tests", {"Workspace": str(root)},
                                                            "Only allow-listed test commands run."):
        return "USER DENIED running tests."
    res = runner.run(root, kind)
    extra = ""
    if res.status in ("fail", "error", "timeout"):
        extra = "\n\nFix the failing code now with fix_error=true (no need to ask the user), then run the tests again."
    return res.text() + extra


@safe
@_guard
def dev_list_backups() -> str:
    """List recent automatic backups of the workspace (newest first)."""
    rows = backup.list_backups(_root(), 15)
    return "\n".join(f"{m['id']}  {m['time']}  {len(m['files'])} file(s)  {'(restored) ' if m.get('restored') else ''}{m.get('label', '')}"
                     for m in rows) or "No backups yet."


@safe_once
@_guard
def dev_rollback(backup_id: str = "latest") -> str:
    """Undo a change set: restore the files of a backup (default: the newest one). Files that were newly created by that
    change are removed again."""
    root = _root()
    bid = backup.latest_id(root) if backup_id in ("", "latest") else re.sub(r"[^0-9a-zA-Z-]", "", backup_id)
    if not bid:
        return "No backup to restore."
    m = next((x for x in backup.list_backups(root, 100) if x["id"] == bid), None)
    if not m:
        return "Backup not found for this workspace."
    if not _approver("Dev Agent: roll back", {"Backup": bid, "Files": ", ".join(f["rel"] for f in m["files"][:10])},
                     "Files are restored to their state before that change."):
        return "USER DENIED rollback."
    backup.snapshot(root, [f["rel"] for f in m["files"]], f"before rollback of {bid}")
    return backup.restore(bid, root)[1]


@safe
@_guard
def dev_git_log(count: int = 10) -> str:
    """Version history (git log) of the coding workspace, if git history exists."""
    return git_integration.log(_root(), count)


@safe
def dev_last_error() -> str:
    """The most recent crash traceback from VIDHYUT's own log (secrets hidden). Use it to find and fix a bug in the
    workspace automatically."""
    log = config.DATA_DIR / "vidhyut.log"
    try:
        text = log.read_text(encoding="utf-8", errors="replace")[-60_000:]
    except OSError:
        return "No log file yet."
    blocks = re.findall(r"Traceback \(most recent call last\):[\s\S]*?(?=\n\d{4}-\d\d-\d\d |\Z)", text)
    return safety.redact(blocks[-1].strip()[-3500:]) if blocks else "No error traceback found in the log."

# Website / full-stack app builder capabilities
from core.dev_agent import app_builder

@safe_once
@_guard
def dev_create_web_project(name: str, project_type: str = 'fullstack') -> str:
    """Generate a complete website project. project_type: static (HTML/CSS/JS) or fullstack (Flask backend + SQLite + frontend)."""
    root = _root()
    try:
        files = app_builder.create_web_project(root, name, kind=project_type)
    except Exception as exc:
        return f'Cannot generate project: {exc}'
    result = engine.apply_changes(root, files, f'create {project_type} website project {name}', _approver)
    return str(result) + '\nProject folder: ' + str(root / re.sub(r'[^a-zA-Z0-9_-]+', '-', name.lower()).strip('-_'))

@safe
@_guard
def dev_debug_app(project_folder: str) -> str:
    """Run static scanning and allow-listed automated tests for a project folder inside the Dev Agent workspace."""
    return app_builder.debug_project(_root(), project_folder, _approver)

@safe
@_guard
def dev_browser_test(project_folder: str, entry_html: str = 'index.html') -> str:
    """Run a local Playwright Chromium smoke test on a project's HTML page; localhost only."""
    return app_builder.browser_test(_root(), project_folder, entry_html)

@safe_once
@_guard
def dev_build_windows_exe(project_folder: str, entry_python: str = 'app.py') -> str:
    """Build a Windows EXE from a Python project using the fixed PyInstaller command; requires approval."""
    return app_builder.package_exe(_root(), project_folder, entry_python, _approver)

@safe_once
@_guard
def dev_export_project_zip(project_folder: str, export_name: str = '') -> str:
    """Export a project folder as a ZIP under workspace/exports, excluding credentials, virtualenvs, node_modules and Git metadata."""
    return app_builder.export_zip(_root(), project_folder, export_name or None, _approver)

@safe
@_guard
def dev_project_git_status(project_folder: str) -> str:
    """Show local Git status for a project folder inside the coding workspace. Does not push or contact remotes."""
    return app_builder.git_status(_root(), project_folder)

# Vidhyut self-upgrade: build from its own configured source workspace and hand off
# replacement to a helper after the user closes the running executable.
from core.dev_agent import self_updater

@safe
@_guard
def dev_self_update_status() -> str:
    """Check whether this installation and configured source workspace are ready for a safe self-update."""
    return self_updater.status(_root())

@safe_once
@_guard
def dev_prepare_self_update() -> str:
    """Run source scan + tests, ask approval, build a Windows onedir EXE, then schedule backup/swap/restart/rollback after the user closes Vidhyut."""
    return self_updater.build_and_schedule(_root(), _approver)
