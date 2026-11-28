"""Project scanner: syntax errors + common bugs.  Nothing is executed - files are only parsed."""
import ast
import builtins
import json
import os
import shutil
import subprocess
import tempfile
import warnings
from dataclasses import dataclass, field
from pathlib import Path

from core.dev_agent import languages

IGNORED_DIRS = {".git", ".venv", "venv", "env", "node_modules", "__pycache__", ".pytest_cache", "dist", "build",
                "target", ".idea", ".vscode", ".mypy_cache", ".tox", "site-packages"}
MAX_FILES = 3000
MAX_EXTERNAL_CHECKS = 300
READ_LIMIT = 500_000


@dataclass
class Issue:
    file: str
    line: int
    severity: str          # error | warning | info
    code: str
    message: str
    fixable: bool = False

    def __str__(self):
        return f"[{self.severity.upper()}] {self.file}:{self.line}  {self.code}  {self.message}" + ("  (auto-fixable)" if self.fixable else "")


@dataclass
class Report:
    issues: list = field(default_factory=list)
    files: int = 0
    languages: dict = field(default_factory=dict)

    @property
    def errors(self):
        return [i for i in self.issues if i.severity == "error"]

    def text(self, limit: int = 60) -> str:
        head = (f"Scanned {self.files} file(s) | " + ", ".join(f"{k}: {v}" for k, v in sorted(self.languages.items())) +
                f"\nErrors: {len(self.errors)} | Warnings: {sum(i.severity == 'warning' for i in self.issues)} | "
                f"Info: {sum(i.severity == 'info' for i in self.issues)}")
        if not self.issues:
            return head + "\nNo problems found."
        rows = sorted(self.issues, key=lambda i: ({"error": 0, "warning": 1, "info": 2}[i.severity], i.file, i.line))
        return head + "\n" + "\n".join(str(i) for i in rows[:limit]) + (f"\n... and {len(rows) - limit} more" if len(rows) > limit else "")


def iter_files(root: Path, sub: Path = None):
    base = sub or root
    n = 0
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = [d for d in dirnames if d not in IGNORED_DIRS and not Path(dirpath, d).is_symlink()]
        for f in filenames:
            p = Path(dirpath) / f
            if p.is_symlink():
                continue
            yield p
            n += 1
            if n >= MAX_FILES:
                return



# ------------------------------------------------------------------ undefined names (NameError before it happens)
_MODULE_DUNDERS = {"__file__", "__name__", "__doc__", "__spec__", "__loader__", "__package__", "__path__",
                   "__builtins__", "__class__", "__debug__", "__annotations__", "__qualname__", "__module__"}


def _bound_names(tree):
    """Every name that is bound ANYWHERE in the file (any scope).  Deliberately generous so that a report
    means 'this name is never defined at all' - no false alarms from scoping subtleties."""
    names = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
            names.add(n.id)
        elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(n.name)
        elif isinstance(n, (ast.Import, ast.ImportFrom)):
            for a in n.names:
                names.add((a.asname or a.name).split(".")[0])
        elif isinstance(n, ast.ExceptHandler) and n.name:
            names.add(n.name)
        elif isinstance(n, ast.arg):
            names.add(n.arg)
        elif isinstance(n, (ast.Global, ast.Nonlocal)):
            names.update(n.names)
        elif isinstance(n, (ast.MatchAs, ast.MatchStar)) and getattr(n, "name", None):
            names.add(n.name)
        elif isinstance(n, ast.MatchMapping) and n.rest:
            names.add(n.rest)
        elif type(n).__name__ in ("TypeVar", "ParamSpec", "TypeVarTuple"):
            names.add(n.name)
    return names


def _undefined_name_issues(rel, tree):
    if any(isinstance(n, ast.ImportFrom) and any(a.name == "*" for a in n.names) for n in ast.walk(tree)):
        return []                                       # star-import: cannot know what it provides
    known = _bound_names(tree) | set(dir(builtins)) | _MODULE_DUNDERS
    seen, out = set(), []
    for n in ast.walk(tree):
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id not in known and n.id not in seen:
            seen.add(n.id)
            out.append(Issue(rel, n.lineno, "error", "E-UNDEFINED-NAME",
                             f"name '{n.id}' is used but never defined or imported (would raise NameError)"))
    return out

# ------------------------------------------------------------------ python
def _py_checks(rel, text):
    issues = []
    try:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            compile(text, rel, "exec", dont_inherit=True)
        for w in caught:
            if issubclass(w.category, SyntaxWarning):
                issues.append(Issue(rel, w.lineno or 1, "warning", "W-SYNTAX-WARNING", str(w.message)))
        tree = ast.parse(text, rel)
    except SyntaxError as e:
        return [Issue(rel, e.lineno or 1, "error", "E-SYNTAX", f"{e.msg}" + (f" -> {e.text.strip()[:80]}" if e.text else ""))]
    except (ValueError, RecursionError) as e:
        return [Issue(rel, 1, "error", "E-PARSE", str(e)[:150])]

    issues.extend(_undefined_name_issues(rel, tree))
    top = {}
    imported = {}
    used = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler) and node.type is None:
            issues.append(Issue(rel, node.lineno, "warning", "W-BARE-EXCEPT", "bare 'except:' also hides Ctrl+C / SystemExit", True))
        elif isinstance(node, ast.Compare):
            for op, comp in zip(node.ops, node.comparators):
                if isinstance(op, (ast.Eq, ast.NotEq)) and isinstance(comp, ast.Constant) and comp.value is None:
                    issues.append(Issue(rel, node.lineno, "warning", "W-NONE-CMP", "use 'is None' / 'is not None'", True))
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for d in list(node.args.defaults) + [x for x in node.args.kw_defaults if x is not None]:
                if isinstance(d, (ast.List, ast.Dict, ast.Set)):
                    issues.append(Issue(rel, node.lineno, "warning", "W-MUTABLE-DEFAULT",
                                        f"function '{node.name}' has a mutable default argument"))
        elif isinstance(node, ast.Name):
            used.add(node.id)
        elif isinstance(node, ast.Attribute):
            pass
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if node.name in top:
                issues.append(Issue(rel, node.lineno, "warning", "W-DUP-DEF", f"'{node.name}' is defined twice (first at line {top[node.name]})"))
            top[node.name] = node.lineno
        elif isinstance(node, ast.Import):
            for a in node.names:
                imported[(a.asname or a.name).split(".")[0]] = node.lineno
        elif isinstance(node, ast.ImportFrom) and node.module != "__future__":
            for a in node.names:
                if a.name != "*":
                    imported[a.asname or a.name] = node.lineno
    if not rel.endswith("__init__.py"):
        strings = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and len(n.value) < 200]
        for name, line in imported.items():
            if name not in used and not any(name in s for s in strings):
                issues.append(Issue(rel, line, "info", "I-UNUSED-IMPORT", f"'{name}' imported but never used"))
    return issues


# ------------------------------------------------------------------ other languages
def _run(cmd, timeout=20):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, shell=False,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return p.returncode, (p.stdout + "\n" + p.stderr).strip()
    except Exception as exc:                            # noqa
        return None, str(exc)


def _external(rel, path: Path, kind: str, root: Path):
    which = shutil.which
    cmd = None
    if kind == "node" and which("node"):
        cmd = ["node", "--check", str(path)]
    elif kind == "gcc" and which("gcc"):
        cmd = ["gcc", "-fsyntax-only", "-x", "c", f"-I{root}", f"-I{path.parent}", str(path)]
    elif kind == "gpp" and which("g++"):
        cmd = ["g++", "-fsyntax-only", "-x", "c++", f"-I{root}", f"-I{path.parent}", str(path)]
    elif kind == "php" and which("php"):
        cmd = ["php", "-l", str(path)]
    elif kind == "ruby" and which("ruby"):
        cmd = ["ruby", "-c", str(path)]
    elif kind == "bash" and which("bash"):
        cmd = ["bash", "-n", str(path)]
    elif kind == "gofmt" and which("gofmt"):
        cmd = ["gofmt", "-e", str(path)]
    elif kind == "javac" and which("javac"):
        tmp = tempfile.mkdtemp(prefix="vidhyut_javac_")
        try:
            code, out = _run(["javac", "-proc:none", "-Xlint:none", "-d", tmp, str(path)], 30)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        lines = [l for l in out.splitlines() if "error:" in l and "cannot find symbol" not in l and "does not exist" not in l]
        return [Issue(rel, _line_no(l), "error", "E-SYNTAX", l.split("error:", 1)[-1].strip()[:150]) for l in lines[:3]]
    if not cmd:
        return []
    code, out = _run(cmd)
    if code in (0, None):
        return []
    lines = [l for l in out.splitlines() if l.strip()][:3]
    return [Issue(rel, _line_no(l), "error", "E-SYNTAX", l.strip()[:170]) for l in lines[:1]] or \
           [Issue(rel, 1, "error", "E-SYNTAX", "syntax check failed")]


def _line_no(s):
    import re
    m = re.search(r":(\d+)(?::\d+)?[:\s]", s) or re.search(r"line (\d+)", s)
    return int(m.group(1)) if m else 1


def check_file(root: Path, path: Path, text: str = None, allow_external: bool = True):
    rel = path.relative_to(root).as_posix()
    ext = path.suffix.lower()
    kind = languages.checker_of(ext)
    if kind is None:
        return []
    if text is None:
        try:
            if path.stat().st_size > READ_LIMIT:
                return []
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            return [Issue(rel, 1, "warning", "W-ENCODING", "file is not valid UTF-8")]
        except OSError:
            return []
    if kind == "python":
        return _py_checks(rel, text)
    if kind == "json":
        try:
            json.loads(text)
        except json.JSONDecodeError as e:
            return [Issue(rel, e.lineno, "error", "E-JSON", e.msg)]
        return []
    if kind == "toml":
        try:
            import tomllib
            tomllib.loads(text)
        except ImportError:
            return []
        except Exception as e:                          # noqa
            return [Issue(rel, 1, "error", "E-TOML", str(e)[:150])]
        return []
    if kind == "yaml":
        try:
            import yaml
            yaml.safe_load(text)
        except ImportError:
            return []
        except Exception as e:                          # noqa
            return [Issue(rel, getattr(getattr(e, "problem_mark", None), "line", 0) + 1, "error", "E-YAML", str(e).splitlines()[0][:150])]
        return []
    if kind == "xml":
        try:
            import xml.etree.ElementTree as ET
            ET.fromstring(text)
        except Exception as e:                          # noqa
            return [Issue(rel, 1, "error", "E-XML", str(e)[:150])]
        return []
    if not allow_external:
        return []
    return _external(rel, path, kind, root)


def scan_project(root: Path, sub: Path = None) -> Report:
    rep = Report()
    external = 0
    for p in iter_files(root, sub):
        lang = languages.language_of(p.suffix) if p.suffix else "Unknown"
        if lang == "Unknown":
            continue
        rep.files += 1
        rep.languages[lang] = rep.languages.get(lang, 0) + 1
        allow = external < MAX_EXTERNAL_CHECKS
        if languages.checker_of(p.suffix.lower()) not in (None, "python", "json", "toml", "yaml", "xml"):
            external += 1
        rep.issues.extend(check_file(root, p, allow_external=allow))
    return rep


def context(root: Path, rel: str, line: int, radius: int = 4) -> str:
    """A few lines around an error so the AI can fix it."""
    try:
        lines = (root / rel).read_text(encoding="utf-8").splitlines()
    except Exception:
        return ""
    a, b = max(0, line - 1 - radius), min(len(lines), line + radius)
    return "\n".join(f"{'>>' if i + 1 == line else '  '} {i + 1:4d} | {lines[i]}" for i in range(a, b))
