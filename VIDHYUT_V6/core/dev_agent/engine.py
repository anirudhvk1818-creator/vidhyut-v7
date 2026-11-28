"""The change transaction:  validate -> approval -> backup -> write -> syntax check -> tests -> git  (or ROLLBACK).

`approver(action, fields, note) -> bool` is injected by the caller (the GUI approval dialog in the app,
a stub in unit tests), so this module has no Qt dependency.
"""
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from core import config
from core.dev_agent import backup, git_integration, runner, safety, scanner, state


@dataclass
class Result:
    ok: bool
    message: str
    backup_id: str = ""
    rolled_back: bool = False
    files: list = field(default_factory=list)

    def __str__(self):
        return self.message


# ------------------------------------------------------------------ workspace
DEFAULT_WORKSPACE = Path.home() / "Documents" / "VIDHYUT_WORKSPACE"


def workspace() -> Path:
    raw = config.get("coding_workspace") or str(DEFAULT_WORKSPACE)
    root = Path(raw).expanduser().resolve()
    problem = safety.workspace_problem(root)
    if problem:
        raise safety.SafetyError(problem)
    root.mkdir(parents=True, exist_ok=True)
    return root


def flag(name: str, default=True) -> bool:
    v = config.get(name)
    return default if v is None else bool(v)


# ------------------------------------------------------------------ helpers
def _file_has_error(root: Path, rel: str) -> bool:
    """Server-side proof that a file is really broken (so 'fix_error' cannot be used as a bypass)."""
    p = safety.resolve(root, rel)
    if p.is_file() and any(i.severity == "error" for i in scanner.check_file(root, p)):
        return True
    return rel in state.last_failure["files"]


def _atomic_write(path: Path, content: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".vidhyut.tmp")
    tmp.write_text(content, encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def apply_changes(root: Path, changes: dict, reason: str, approver, *, fix_error: bool = False, trusted: bool = False,
                  run_tests: bool = None, use_git: bool = None) -> Result:
    run_tests = flag("dev_auto_tests") if run_tests is None else run_tests
    use_git = flag("dev_git") if use_git is None else use_git
    if not changes:
        return Result(False, "Nothing to change.")
    if len(changes) > safety.MAX_FILES_PER_CHANGE:
        return Result(False, f"Too many files in one change (max {safety.MAX_FILES_PER_CHANGE}).")

    # 1. validate every file BEFORE anything happens
    rels, needs, new_files = [], [], 0
    for rel, content in changes.items():
        rel = str(rel).replace("\\", "/").lstrip("/")
        try:
            blocked, must_ask = safety.classify(root, rel, content)
        except safety.SafetyError as exc:
            return Result(False, f"BLOCKED {rel}: {exc}")
        if blocked:
            return Result(False, f"BLOCKED {rel}: {blocked}")
        needs += [f"{rel}: {n}" for n in must_ask]
        if not safety.resolve(root, rel).exists():
            new_files += 1
        rels.append(rel)
    changes = {str(k).replace("\\", "/").lstrip("/"): v for k, v in changes.items()}

    # 2. approval policy:  mandatory (core / risky scripts)  >  auto (error fix, brand-new files)  >  ask
    auto_ok = False
    if not needs:
        if new_files == len(rels):
            auto_ok = True                                      # only new files: nothing can be overwritten
        elif trusted and flag("dev_auto_fix"):
            auto_ok = True                                      # internal deterministic cleanups found by our scanner
        elif fix_error and flag("dev_auto_fix") and all(_file_has_error(root, r) for r in rels if safety.resolve(root, r).exists()):
            auto_ok = True                                      # verified error -> fix without asking
    if not auto_ok:
        fields = {"Reason": reason[:200] or "-", "Files": "\n".join(f"{'NEW ' if not safety.resolve(root, r).exists() else 'EDIT'} {r}" for r in rels),
                  "Backup": "automatic - can be rolled back"}
        note = "; ".join(needs) if needs else "A backup is taken first; tests run afterwards and the change is rolled back if they fail."
        if not approver("Dev Agent: modify project", fields, note):
            return Result(False, "USER DENIED this change. Do not retry unless the user asks again.")

    # 3. baseline tests (so we only roll back things WE broke)
    baseline = runner.run(root) if run_tests else None
    if baseline is not None and baseline.status == "pass":
        state.clear_failure()

    # 4. backup, write
    bid = backup.snapshot(root, rels, reason)
    try:
        for rel in rels:
            _atomic_write(safety.resolve(root, rel), changes[rel])
    except Exception as exc:                                    # noqa
        ok, msg = backup.restore(bid, root)
        return Result(False, f"Write failed ({exc}). Rolled back: {msg}", bid, True)

    # 5. syntax check of everything touched
    errors = []
    for rel in rels:
        errors += [i for i in scanner.check_file(root, safety.resolve(root, rel), changes[rel]) if i.severity == "error"]
    if errors:
        ok, msg = backup.restore(bid, root)
        ctx = "\n".join(f"{i}\n{scanner.context(root, i.file, i.line)}" for i in errors[:3])
        return Result(False, f"SYNTAX ERROR after change -> ROLLED BACK ({msg}). Fix the code and try again:\n{ctx}", bid, True)

    # 6. automated tests
    test_txt = ""
    if run_tests:
        after = runner.run(root)
        test_txt = "\n" + after.text()
        broke = baseline is not None and baseline.status == "pass" and after.status in ("fail", "timeout", "error")
        if broke:
            ok, msg = backup.restore(bid, root)
            state.clear_failure()
            return Result(False, f"TESTS FAILED after change -> ROLLED BACK ({msg}).{test_txt}", bid, True)
        if after.status == "pass":
            state.clear_failure()
        elif baseline is not None and baseline.status != "pass":
            test_txt += "\n(note: tests were already failing before this change)"

    # 7. git history
    git_txt = ""
    if use_git:
        g = git_integration.commit(root, rels, f"VIDHYUT: {reason or 'update'}")
        git_txt = ("\n" + g) if g else ""

    done = ", ".join(rels[:8]) + (" ..." if len(rels) > 8 else "")
    return Result(True, f"DONE. {len(rels)} file(s) saved ({done}). Backup: {bid}{test_txt}{git_txt}", bid, False, rels)


def replace_in_file(root: Path, rel: str, old: str, new: str, reason: str, approver, **kw) -> Result:
    """Targeted edit on the RAW file (keeps any secrets in it untouched)."""
    try:
        p = safety.resolve(root, rel)
        text = p.read_text(encoding="utf-8")
    except Exception as exc:                                    # noqa
        return Result(False, f"Cannot read {rel}: {exc}")
    if safety.is_secret_path(rel):
        return Result(False, "BLOCKED: secret/credential files are never touched.")
    if not old or text.count(old) != 1:
        return Result(False, f"old_text must appear exactly once in {rel} (found {text.count(old) if old else 0}).")
    return apply_changes(root, {rel: text.replace(old, new, 1)}, reason, approver, **kw)


# ------------------------------------------------------------------ deterministic auto-fixes
_NONE_CMP = re.compile(r"(?<![=!<>])\s*(==|!=)\s*None\b")


def _fix_text(text: str, issues):
    lines = text.split("\n")
    changed = False
    for i in issues:
        idx = i.line - 1
        if not 0 <= idx < len(lines):
            continue
        before = lines[idx]
        if i.code == "W-BARE-EXCEPT":
            lines[idx] = re.sub(r"^(\s*)except\s*:", r"\1except Exception:", before)
        elif i.code == "W-NONE-CMP" and len(_NONE_CMP.findall(before)) == 1:
            lines[idx] = _NONE_CMP.sub(lambda m: " is None" if m.group(1) == "==" else " is not None", before)
        changed |= lines[idx] != before
    return "\n".join(lines), changed


def auto_fix(root: Path, approver) -> str:
    """Scan -> apply every SAFE deterministic fix automatically (backup + tests + rollback) -> report what is left."""
    rep = scanner.scan_project(root)
    fixes = {}
    for rel in sorted({i.file for i in rep.issues if i.fixable}):
        mine = [i for i in rep.issues if i.file == rel and i.fixable]
        try:
            text = safety.resolve(root, rel).read_text(encoding="utf-8")
        except Exception:
            continue
        if safety.is_secret_path(rel) or safety.is_protected_core(root, rel):
            continue                                            # never auto-edit these
        new, changed = _fix_text(text, mine)
        if changed:
            fixes[rel] = new
    out = []
    if fixes:
        res = apply_changes(root, fixes, "auto-fix: safe code cleanups", approver, trusted=True)
        out.append(str(res))
    left = scanner.scan_project(root)
    out.append("\nREMAINING after auto-fix:\n" + left.text(40))
    errs = left.errors[:5]
    if errs:
        out.append("\nERRORS the AI must fix next (use dev_apply_changes / dev_replace_in_file with fix_error=true):")
        out += [f"{e}\n{scanner.context(root, e.file, e.line)}" for e in errs]
    return "\n".join(out)
