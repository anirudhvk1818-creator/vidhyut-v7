"""ASCII tree of a project folder."""
from pathlib import Path

from core.dev_agent.scanner import IGNORED_DIRS


def render(root: Path, sub: Path = None, depth: int = 4, max_entries: int = 400) -> str:
    base = sub or root
    lines = [f"{base.name or str(base)}/"]
    count = [0]

    def walk(folder: Path, prefix: str, level: int):
        try:
            items = sorted(folder.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
        except OSError:
            return
        items = [p for p in items if p.name not in IGNORED_DIRS and not p.is_symlink()]
        for i, p in enumerate(items):
            if count[0] >= max_entries:
                if count[0] == max_entries:
                    lines.append(prefix + "└── ... (more files not shown)")
                    count[0] += 1
                return
            last = i == len(items) - 1
            lines.append(f"{prefix}{'└── ' if last else '├── '}{p.name}{'/' if p.is_dir() else ''}")
            count[0] += 1
            if p.is_dir() and level < depth:
                walk(p, prefix + ("    " if last else "│   "), level + 1)

    walk(base, "", 1)
    return "\n".join(lines)
