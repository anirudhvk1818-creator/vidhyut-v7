"""Discover and resolve the user's existing Google Chrome profiles."""
import json
import os
import sys
from pathlib import Path


def user_data_dir() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
        return base / "Google" / "Chrome" / "User Data"
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/Google/Chrome"
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "google-chrome"


def list_profiles() -> list[dict]:
    """Return profile directory/name/email from Chrome's Local State, without reading passwords."""
    state = user_data_dir() / "Local State"
    try:
        data = json.loads(state.read_text(encoding="utf-8"))
        cache = data.get("profile", {}).get("info_cache", {})
    except (OSError, ValueError, TypeError):
        return []
    profiles = []
    for directory, info in cache.items():
        info = info if isinstance(info, dict) else {}
        profiles.append({
            "directory": directory,
            "name": info.get("name") or directory,
            "email": info.get("user_name", ""),
        })
    return sorted(profiles, key=lambda p: (p["directory"] != "Default", p["name"].lower()))


def resolve_profile(query: str = "") -> dict:
    profiles = list_profiles()
    if not profiles:
        raise RuntimeError("No Chrome profiles found. Open Chrome once and create/sign in to your profiles first.")
    q = (query or "").strip().casefold()
    if not q:
        from core import config
        q = str(config.get("chrome_profile_directory") or "Default").casefold()
    matches = [p for p in profiles if q in {
        p["directory"].casefold(), p["name"].casefold(), p["email"].casefold()
    } or q in p["name"].casefold() or (p["email"] and q in p["email"].casefold())]
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        raise RuntimeError("Chrome profile name is ambiguous. Available profiles: " + ", ".join(
            f'{p["name"]} ({p["directory"]})' for p in matches))
    available = ", ".join(f'{p["name"]} ({p["directory"]})' for p in profiles)
    raise RuntimeError(f"Chrome profile '{query}' not found. Available profiles: {available}")
