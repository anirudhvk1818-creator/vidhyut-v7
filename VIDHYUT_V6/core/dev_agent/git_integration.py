"""Optional git history.  Local commits only - NEVER pushes, never touches remotes or credentials."""
import shutil
import subprocess
from pathlib import Path

_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def available() -> bool:
    return bool(shutil.which("git"))


def _git(root: Path, *args, timeout=30):
    p = subprocess.run(["git", "-c", "user.name=VIDHYUT", "-c", "user.email=vidhyut@localhost",
                        "-c", "commit.gpgsign=false", *args],
                       cwd=str(root), capture_output=True, text=True, timeout=timeout, shell=False, creationflags=_FLAGS)
    return p.returncode, (p.stdout + p.stderr).strip()


def repo_toplevel(root: Path):
    if not available():
        return None
    try:
        code, out = _git(root, "rev-parse", "--show-toplevel")
        return Path(out).resolve() if code == 0 and out else None
    except Exception:
        return None


def ensure_repo(root: Path, allow_init: bool = True) -> bool:
    """True when `root` itself is a git repo (created here if allowed).  A workspace nested in someone else's
    repo is left alone."""
    if not available():
        return False
    top = repo_toplevel(root)
    if top is not None:
        return top == root.resolve()
    if not allow_init:
        return False
    try:
        return _git(root, "init")[0] == 0
    except Exception:
        return False


def commit(root: Path, rels, message: str):
    """Stage exactly the given files and commit.  Returns a short status string ('' if nothing to do)."""
    try:
        if not ensure_repo(root, True):
            return ""
        paths = [r for r in rels if (root / r).exists()]
        if not paths:
            return ""
        _git(root, "add", "--", *paths)
        code, out = _git(root, "commit", "-m", message[:200], "--", *paths)
        if code == 0:
            return "git: committed - " + message[:80]
        return "" if "nothing to commit" in out else f"git: commit skipped ({out[:100]})"
    except Exception as exc:                            # noqa
        return f"git: skipped ({exc})"


def log(root: Path, count: int = 10) -> str:
    try:
        if repo_toplevel(root) is None:
            return "No git history in this workspace yet."
        code, out = _git(root, "log", f"-{int(count)}", "--pretty=format:%h  %ad  %s", "--date=short")
        return out if code == 0 and out else "No commits yet."
    except Exception as exc:                            # noqa
        return f"git unavailable: {exc}"
