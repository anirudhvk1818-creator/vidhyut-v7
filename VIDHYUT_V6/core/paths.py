"""Where bundled files (assets) live: next to the code when running from source, in PyInstaller's folder in the .exe."""
import sys
from pathlib import Path


def resource_path(*parts) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base.joinpath(*parts)
