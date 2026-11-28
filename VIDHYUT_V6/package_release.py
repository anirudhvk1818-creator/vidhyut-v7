"""Create a clean VIDHYUT source release ZIP without caches or local secrets.

Run from the project folder: python package_release.py [output.zip]
The archive is written outside this source directory by default.
"""
from __future__ import annotations

import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEFAULT_OUTPUT = ROOT.parent / "Vidhyut_V6_Source.zip"
EXCLUDED_DIRS = {
    "__pycache__", ".git", ".venv", "venv", "env", "dist", "build",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", "node_modules",
}
EXCLUDED_NAMES = {
    ".env", ".env.local", "secrets.json", "token.json", "credentials.json",
    "client_secret.json",
}
EXCLUDED_SUFFIXES = {".pyc", ".pyo", ".log", ".pem", ".p12", ".pfx", ".key"}


def should_include(path: Path) -> bool:
    rel = path.relative_to(ROOT)
    if any(part in EXCLUDED_DIRS for part in rel.parts):
        return False
    if path.name in EXCLUDED_NAMES or path.suffix.lower() in EXCLUDED_SUFFIXES:
        return False
    if path.name.startswith(".env."):
        return False
    return path.is_file() and not path.is_symlink()


def build_release(output: Path) -> tuple[int, int]:
    output = output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    files = sorted(p for p in ROOT.rglob("*") if should_include(p) and p.resolve() != output)
    if not files:
        raise RuntimeError("No source files found; refusing to create an empty release.")
    count = 0
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in files:
            archive.write(path, Path(ROOT.name) / path.relative_to(ROOT))
            count += 1
    with zipfile.ZipFile(output, "r") as archive:
        bad = archive.testzip()
        if bad:
            raise RuntimeError(f"ZIP verification failed at: {bad}")
        return count, output.stat().st_size


if __name__ == "__main__":
    destination = Path(sys.argv[1]).expanduser() if len(sys.argv) > 1 else DEFAULT_OUTPUT
    file_count, size = build_release(destination)
    print(f"Created {destination} with {file_count} files ({size:,} bytes). ZIP integrity: PASS")
