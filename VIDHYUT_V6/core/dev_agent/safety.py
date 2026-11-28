"""Hard safety rules of the Dev Agent.  Nothing here can be switched off by the AI model.

* Only the configured coding workspace is ever touched - never the system / Windows / Program Files / home root.
* API keys, passwords, tokens, private keys: never read raw, never overwritten, never committed.
* Vidhyut's own core automation (approvals, lock, worker, registry ...) always needs an explicit approval.
"""
import fnmatch
import os
import re
from pathlib import Path

MAX_FILE_BYTES = 500_000
MAX_FILES_PER_CHANGE = 40

HARD_BLOCK_EXT = {".exe", ".dll", ".sys", ".drv", ".com", ".lnk", ".scr", ".msi"}
APPROVAL_EXT = {".bat", ".cmd", ".ps1", ".reg", ".vbs"}          # scripts that can change the PC -> always ask

SECRET_GLOBS = [".env", ".env.*", "*.pem", "*.key", "*.pfx", "*.p12", "id_rsa*", "id_ed25519*", "id_ecdsa*",
                "credentials*.json", "client_secret*.json", "secrets*.json", "token*.json", "*.kdbx",
                "*.keystore", ".npmrc", ".pypirc", ".netrc", "*.ovpn", "*.vidhyut.bak"]
SECRET_OK = {".env.example", ".env.sample", ".env.template"}
SECRET_DIRS = {".ssh", ".aws", ".gnupg", "tokens", ".kube"}

CORE_PROTECTED = ["main.py", "core/approvals.py", "core/lock.py", "core/tooling.py", "core/worker.py",
                  "core/events.py", "core/config.py", "core/agent_tools.py", "core/gemini_engine.py",
                  "core/dev_agent/*", "tools/registry.py", "services/google_accounts.py",
                  "ui/lock_dialog.py", "ui/approval_dialog.py"]

_SECRET_PATTERNS = [
    r"AIza[0-9A-Za-z_\-]{30,}", r"sk-[A-Za-z0-9_\-]{20,}", r"gh[pousr]_[A-Za-z0-9]{30,}",
    r"xox[baprs]-[A-Za-z0-9\-]{10,}", r"AKIA[0-9A-Z]{16}",
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----",
    r"(?i:api[_-]?key|secret|password|passwd|token)\s*[:=]\s*['\"][^'\"\n]{6,}['\"]",
]
_SECRET_RE = re.compile("|".join(f"(?:{p})" for p in _SECRET_PATTERNS))
REDACTED = "[REDACTED]"


class SafetyError(Exception):
    pass


# ------------------------------------------------------------------ system / workspace
def _norm(p) -> str:
    return os.path.normcase(os.path.realpath(str(p)))


def _system_dirs():
    dirs = []
    if os.name == "nt":
        for var in ("SystemRoot", "windir", "ProgramFiles", "ProgramFiles(x86)", "ProgramData"):
            v = os.environ.get(var)
            if v:
                dirs.append(v)
    else:
        dirs += ["/etc", "/bin", "/sbin", "/usr", "/boot", "/dev", "/proc", "/sys", "/lib", "/lib64",
                 "/System", "/Library", "/private/etc"]
    home = Path.home()
    dirs += [str(home / d) for d in (".ssh", ".aws", ".gnupg", ".kube")]
    return [_norm(d) for d in dirs]


def _inside(child: str, parent: str) -> bool:
    return child == parent or child.startswith(parent.rstrip("\\/") + os.sep)


def workspace_problem(root: Path):
    """Return a reason string when this folder must NOT be used as a coding workspace, else None."""
    r = _norm(root)
    if r == _norm(Path(r).anchor or "/") or r == _norm(Path.home()):
        return "Folder is too broad (drive root / home folder). Choose a specific project folder."
    for d in _system_dirs():
        if _inside(r, d):
            return f"'{root}' is inside a protected system folder. Dev Agent never works there."
    try:
        from core import config
        data = _norm(config.DATA_DIR)
        if _inside(r, data) or _inside(data, r):
            return "VIDHYUT's own settings/token folder cannot be a coding workspace."
    except Exception:
        pass
    return None


def resolve(root: Path, relative) -> Path:
    """Relative path -> absolute path, guaranteed inside root, no '..', no symlinks anywhere on the way."""
    supplied = Path(str(relative or ".")).expanduser()
    if supplied.is_absolute():
        raise SafetyError("Use a path relative to the workspace (no absolute paths).")
    cur = root
    for part in supplied.parts:
        if part in ("", "."):
            continue
        if part == "..":
            raise SafetyError("'..' is not allowed in paths.")
        cur = cur / part
        if cur.is_symlink():
            raise SafetyError("Symbolic links are not allowed.")
    target = cur.resolve()
    if target != root.resolve() and root.resolve() not in target.parents:
        raise SafetyError("Path escapes the workspace.")
    return target


# ------------------------------------------------------------------ secrets
def is_secret_path(rel) -> bool:
    p = Path(str(rel).replace("\\", "/"))
    if any(part.lower() in SECRET_DIRS for part in p.parts[:-1]):
        return True
    name = p.name.lower()
    if name in SECRET_OK:
        return False
    return any(fnmatch.fnmatch(name, g) for g in SECRET_GLOBS)


def secrets_in(text: str) -> set:
    return {m.group(0) for m in _SECRET_RE.finditer(text or "")}


def redact(text: str) -> str:
    return _SECRET_RE.sub(REDACTED, text or "")


# ------------------------------------------------------------------ core protection
def looks_like_vidhyut(root: Path) -> bool:
    return (root / "core" / "approvals.py").exists() and (root / "main.py").exists()


def is_protected_core(root: Path, rel) -> bool:
    if not looks_like_vidhyut(root):
        return False
    r = str(rel).replace("\\", "/").lstrip("./")
    return any(fnmatch.fnmatch(r, g) for g in CORE_PROTECTED)


# ------------------------------------------------------------------ one place that classifies a change
def classify(root: Path, rel: str, content: str):
    """Returns (blocked_reason | None, [reasons why approval is mandatory])."""
    ext = Path(rel).suffix.lower()
    if is_secret_path(rel):
        return "Secret/credential files are never touched by the Dev Agent.", []
    if ext in HARD_BLOCK_EXT:
        return f"'{ext}' files (binaries) are blocked.", []
    if len(content.encode("utf-8", "replace")) > MAX_FILE_BYTES:
        return "File is larger than 500 KB; split it into smaller files.", []
    if REDACTED in content:
        return ("Content contains the '[REDACTED]' placeholder (secrets were hidden when reading). "
                "Use dev_replace_in_file for targeted edits instead of rewriting the whole file."), []
    target = resolve(root, rel)
    if target.exists():
        if not target.is_file():
            return "Destination exists and is not a regular file.", []
        try:
            old = target.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            return "Existing file is not UTF-8 text (binary) - refusing to overwrite.", []
        lost = secrets_in(old) - secrets_in(content)
        if lost:
            return "This edit would remove/alter an API key / password stored in the file. Refused.", []
    needs = []
    if ext in APPROVAL_EXT:
        needs.append(f"{ext} scripts can change your PC - approval is mandatory")
    if is_protected_core(root, rel):
        needs.append("VIDHYUT core automation file - approval is mandatory")
    return None, needs
