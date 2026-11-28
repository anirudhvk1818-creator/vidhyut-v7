"""Automated test runner.  Fixed allow-list of commands (no shell, no arbitrary commands), 120 s timeout,
API keys / tokens stripped from the environment of the child process."""
import importlib.util
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from core.dev_agent import scanner, state

TIMEOUT = 120
_SECRET_ENV = re.compile(r"(KEY|TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL)", re.I)


@dataclass
class TestResult:
    status: str            # pass | fail | timeout | none | error
    command: str = ""
    output: str = ""

    def text(self) -> str:
        if self.status == "none":
            return "No automated tests found for this project (syntax check still ran)."
        return f"Tests: {self.status.upper()}  ({self.command})\n{self.output[-3500:]}"


def python_exe():
    """sys.executable is Vidhyut.exe when frozen - never run that as 'python'."""
    if not getattr(sys, "frozen", False):
        return sys.executable
    return shutil.which("python") or shutil.which("python3") or shutil.which("py")


def _clean_env():
    env = {k: v for k, v in os.environ.items() if not _SECRET_ENV.search(k)}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def _find(root: Path, patterns):
    """Every project file whose name matches one of the regexes."""
    return [p for p in scanner.iter_files(root) if any(re.fullmatch(pt, p.name) for pt in patterns)]


def detect(root: Path):
    """List of (label, command, cwd) test steps.  Works for projects that live in sub-folders of the workspace."""
    steps = []
    py = python_exe()
    if py:
        groups = {}
        for tf in _find(root, [r"test_.*\.py", r".*_test\.py"]):
            tdir = tf.parent
            proj = tdir.parent if tdir.name in ("tests", "test") else tdir
            groups.setdefault(proj, set()).add(tdir)
        for proj, tdirs in sorted(groups.items())[:4]:
            tdir = sorted(tdirs)[0]
            rel = tdir.relative_to(proj).as_posix() or "."
            if importlib.util.find_spec("pytest") and not getattr(sys, "frozen", False):
                steps.append(("pytest", [py, "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider", rel], proj))
            else:
                steps.append(("unittest", [py, "-m", "unittest", "discover", "-s", rel, "-p", "test*.py"], proj))
    if shutil.which("node"):
        for tf in _find(root, [r".*\.test\.m?js", r".*\.spec\.m?js"])[:1]:
            proj = next((p for p in [tf.parent, *tf.parents] if (p / "package.json").exists() or p == root), root)
            steps.append(("node --test", ["node", "--test"], proj))
    if shutil.which("go"):
        for gm in _find(root, [r"go\.mod"])[:2]:
            if _find(gm.parent, [r".*_test\.go"]):
                steps.append(("go test", ["go", "test", "./..."], gm.parent))
    if shutil.which("cargo"):
        for ct in _find(root, [r"Cargo\.toml"])[:2]:
            steps.append(("cargo test", ["cargo", "test", "-q"], ct.parent))
    return steps


def _failed_files(root: Path, output: str):
    found = set()
    for m in re.finditer(r'File "([^"]+)", line \d+|([\w./\\-]+\.(?:py|js|mjs|go|rs|c|cpp|java|php|rb)):\d+', output):
        raw = m.group(1) or m.group(2)
        try:
            p = Path(raw)
            p = p if p.is_absolute() else (root / p)
            found.add(p.resolve().relative_to(root.resolve()).as_posix())
        except Exception:
            continue
    return found


def run(root: Path, kind: str = "auto") -> TestResult:
    steps = detect(root)
    if kind not in ("auto", ""):
        steps = [s for s in steps if kind.lower() in s[0].lower()]
    if not steps:
        return TestResult("none")
    results, status = [], "pass"
    for label, cmd, cwd in steps:
        try:
            p = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, timeout=TIMEOUT, shell=False,
                               env=_clean_env(), creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            out = (p.stdout + "\n" + p.stderr).strip()
            no_tests = p.returncode == 5 or "NO TESTS RAN" in out
            if p.returncode != 0 and not no_tests:
                status = "fail"
            results.append(f"--- {label} (exit {p.returncode}) ---\n{out[-2500:]}")
        except subprocess.TimeoutExpired:
            status = "timeout" if status != "fail" else status
            results.append(f"--- {label}: timed out after {TIMEOUT}s ---")
        except Exception as exc:                        # noqa
            status = "error" if status == "pass" else status
            results.append(f"--- {label}: could not run: {exc} ---")
    output = "\n".join(results)
    cmdtxt = " + ".join(s[0] for s in steps)
    if status == "pass":
        state.clear_failure()
    else:
        state.set_failure(_failed_files(root, output), output)
    return TestResult(status, cmdtxt, output)
