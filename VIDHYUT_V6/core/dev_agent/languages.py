"""Language table: which file types the agent knows and how a SYNTAX check is done (no code is executed).

External checkers are used only when installed (node, gcc, php, ruby, bash, gofmt, javac).  Missing toolchain
-> the file is simply not checked; the agent can still read/write that language.
"""
import shutil

# ext -> (language name, checker key)
LANGS = {
    ".py": ("Python", "python"), ".pyw": ("Python", "python"),
    ".js": ("JavaScript", "node"), ".mjs": ("JavaScript", "node"), ".cjs": ("JavaScript", "node"),
    ".jsx": ("React JSX", None), ".ts": ("TypeScript", None), ".tsx": ("React TSX", None),
    ".json": ("JSON", "json"), ".toml": ("TOML", "toml"), ".yaml": ("YAML", "yaml"), ".yml": ("YAML", "yaml"),
    ".c": ("C", "gcc"), ".h": ("C/C++ header", None), ".cpp": ("C++", "gpp"), ".cc": ("C++", "gpp"),
    ".cxx": ("C++", "gpp"), ".hpp": ("C++ header", None),
    ".java": ("Java", "javac"), ".kt": ("Kotlin", None), ".cs": ("C#", None), ".go": ("Go", "gofmt"),
    ".rs": ("Rust", None), ".php": ("PHP", "php"), ".rb": ("Ruby", "ruby"), ".swift": ("Swift", None),
    ".sh": ("Shell", "bash"), ".bash": ("Shell", "bash"), ".lua": ("Lua", None), ".pl": ("Perl", None),
    ".r": ("R", None), ".dart": ("Dart", None), ".sql": ("SQL", None),
    ".html": ("HTML", None), ".htm": ("HTML", None), ".css": ("CSS", None), ".scss": ("SCSS", None),
    ".vue": ("Vue", None), ".md": ("Markdown", None), ".txt": ("Text", None), ".xml": ("XML", "xml"),
    ".ini": ("INI", None), ".cfg": ("Config", None), ".csv": ("CSV", None),
    # Windows scripts: allowed to be written ONLY after explicit approval (see safety.py)
    ".bat": ("Batch", None), ".cmd": ("Batch", None), ".ps1": ("PowerShell", None),
}


def language_of(path_or_ext: str) -> str:
    ext = path_or_ext if path_or_ext.startswith(".") and "/" not in path_or_ext else "." + str(path_or_ext).rsplit(".", 1)[-1]
    return LANGS.get(ext.lower(), ("Unknown", None))[0]


def checker_of(ext: str):
    return LANGS.get(ext.lower(), ("", None))[1]


def toolchains() -> dict:
    """Which compilers / interpreters are installed on this PC."""
    names = {"python": "python", "node": "node", "gcc": "gcc", "g++": "g++", "javac": "javac", "java": "java",
             "go": "go", "cargo": "cargo", "php": "php", "ruby": "ruby", "bash": "bash", "git": "git",
             "dotnet": "dotnet", "tsc": "tsc"}
    return {k: bool(shutil.which(v)) for k, v in names.items()}


def supported_text() -> str:
    seen = {}
    for ext, (lang, chk) in LANGS.items():
        seen.setdefault(lang, []).append(ext)
    tc = toolchains()
    rows = [f"{lang}  ({' '.join(exts)})" for lang, exts in sorted(seen.items())]
    return ("Languages I can write / edit:\n  " + "\n  ".join(rows) +
            "\n\nInstalled on this PC: " + ", ".join(k for k, v in tc.items() if v) +
            "\nNot installed (syntax check skipped for them): " + ", ".join(k for k, v in tc.items() if not v))
