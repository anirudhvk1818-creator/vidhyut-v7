import os
import re
import shutil
import subprocess
import time
from pathlib import Path

import requests

from core import config, folders
from core.approvals import DENIED, request_approval
from core.tooling import safe, safe_once

RISKY = (".exe", ".msi", ".bat", ".cmd", ".ps1", ".vbs", ".scr", ".com")

# ------------------------------------------------------------------ path helpers + safety guards
KNOWN_FOLDERS = ("desktop", "documents", "downloads", "pictures", "videos", "music")
MAX_WRITE = 2_000_000          # biggest text file VIDHYUT will create (characters)


def _known_dir(name: str) -> Path:
    """Desktop / Documents / ... of this PC (also when Windows redirected them into OneDrive)."""
    home, n = Path.home(), name.capitalize()
    for cand in (home / n, home / "OneDrive" / n):
        if cand.exists():
            return cand
    return home / n


def _resolve(path: str) -> Path:
    """'desktop/a.txt', 'Downloads\\x', '~/y', '%USERPROFILE%\\z' or a full path -> absolute Path.
    A bare relative name (e.g. 'notes.txt') means the Desktop."""
    raw = os.path.expandvars(os.path.expanduser(str(path).strip().strip('"').strip("'")))
    p = Path(raw)
    if not p.is_absolute():
        parts = p.parts
        if parts and parts[0].lower() in KNOWN_FOLDERS:
            p = _known_dir(parts[0]).joinpath(*parts[1:])
        else:
            p = _known_dir("desktop") / p
    return Path(os.path.abspath(p))


def _norm(p) -> str:
    return os.path.normcase(os.path.realpath(str(p))).rstrip("\\/")


def _under(p, root) -> bool:
    a, b = _norm(p), _norm(root)
    return a == b or a.startswith(b + os.sep)


def _system_roots():
    roots = []
    if os.name == "nt":
        for v in ("SystemRoot", "windir", "ProgramFiles", "ProgramFiles(x86)", "ProgramW6432", "ProgramData"):
            if os.environ.get(v):
                roots.append(Path(os.environ[v]))
    else:
        roots += [Path(x) for x in ("/bin", "/boot", "/dev", "/etc", "/lib", "/lib64", "/proc", "/sbin", "/sys",
                                    "/usr", "/var", "/root")]
    return roots


def _guard(p: Path, writing: bool = True, structural: bool = False):
    """Return an error string if VIDHYUT must not touch this path, else None.
    * VIDHYUT's own data folder (API keys, password hash, memory) is never touched,
    * writing / deleting inside Windows / Program Files / system folders is refused,
    * structural=True (delete / move / rename) also protects drive roots, the user's home folder and
      Desktop / Documents / Downloads ... themselves."""
    if _under(p, config.DATA_DIR):
        return "Refused: that is VIDHYUT's private data folder."
    if writing:
        for r in _system_roots():
            if _under(p, r):
                return f"Refused: {p} is inside a protected system folder."
    if structural:
        if Path(os.path.realpath(str(p))).parent == Path(os.path.realpath(str(p))):
            return "Refused: that is a drive root."
        protected = [Path.home()] + [_known_dir(k) for k in KNOWN_FOLDERS] + [config.DOWNLOADS_DIR]
        if any(_norm(p) == _norm(x) for x in protected):
            return f"Refused: {p} is a main user folder - pick something inside it."
    return None


def _count_items(path: Path, limit: int = 5000) -> int:
    n = 0
    for _dp, dn, fn in os.walk(path):
        n += len(dn) + len(fn)
        if n >= limit:
            return limit
    return n


def _size(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


@safe
def special_folders() -> str:
    """Real paths of this PC's Desktop, Documents, Downloads, Pictures, Videos and Music folders."""
    return "\n".join(f"{k.capitalize()}: {_known_dir(k)}" for k in KNOWN_FOLDERS)


@safe
def list_folder(path: str = "desktop", max_items: int = 100) -> str:
    """List the files and sub-folders inside a folder (path may be 'desktop', 'downloads/work' or a full path)."""
    p = _resolve(path)
    if _under(p, config.DATA_DIR):
        return "Refused: that is VIDHYUT's private data folder."
    if not p.is_dir():
        return f"Not a folder / not found: {p}"
    rows = []
    for e in sorted(p.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower())):
        try:
            rows.append(f"[DIR]  {e.name}" if e.is_dir() else f"       {e.name}  ({_size(e.stat().st_size)})")
        except OSError:
            continue
        if len(rows) >= max_items:
            rows.append(f"... (first {max_items} shown)")
            break
    return f"{p}\n" + ("\n".join(rows) or "(empty folder)")


@safe
def read_text_file(path: str, max_chars: int = 4000) -> str:
    """Read the beginning of a text file (txt, md, csv, json, py, log ...)."""
    p = _resolve(path)
    if _under(p, config.DATA_DIR):
        return "Refused: that is VIDHYUT's private data folder."
    if not p.is_file():
        return f"Not found: {p}"
    with open(p, "rb") as f:
        raw = f.read(int(max_chars) * 4 + 1)
    if b"\x00" in raw[:2000]:
        return "This looks like a binary file, not text."
    return raw.decode("utf-8", errors="replace")[: int(max_chars)]


@safe_once
def create_folder(path: str) -> str:
    """Create a new folder (and any missing parent folders). path may be 'desktop/Project' or a full path."""
    p = _resolve(path)
    bad = _guard(p)
    if bad:
        return bad
    if p.exists():
        return f"Already exists: {p}"
    p.mkdir(parents=True)
    return f"Created folder: {p}"


@safe_once
def create_file(path: str, content: str = "", overwrite: bool = False) -> str:
    """Create a text file with the given content (e.g. notes.txt on the Desktop). A bare name means the Desktop.
    Existing files are NOT replaced unless overwrite=True, which needs user approval."""
    p = _resolve(path)
    bad = _guard(p)
    if bad:
        return bad
    if len(content) > MAX_WRITE:
        return "Refused: content too large."
    if p.is_dir():
        return f"Refused: {p} is a folder."
    if p.exists():
        if not overwrite:
            return f"Refused: {p} already exists. Ask the user whether to overwrite, or pick another name."
        if request_approval("OVERWRITE FILE", {"Path": str(p), "New content": content[:600]},
                            note="The existing file will be replaced.") is None:
            return DENIED
    elif p.suffix.lower() in RISKY:
        if request_approval("CREATE PROGRAM / SCRIPT FILE", {"Path": str(p), "Content": content[:900]},
                            note="Script files can run commands when opened. Check the content.") is None:
            return DENIED
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    return f"Created file: {p} ({_size(p.stat().st_size)})"


@safe_once
def copy_file(source: str, destination: str) -> str:
    """Copy a file or folder. destination may be an existing folder (copy goes inside) or a new path. Never overwrites."""
    src, dst = _resolve(source), _resolve(destination)
    if not src.exists():
        return f"Not found: {src}"
    if _under(src, config.DATA_DIR):
        return "Refused: that is VIDHYUT's private data folder."
    if dst.is_dir():
        dst = dst / src.name
    bad = _guard(dst)
    if bad:
        return bad
    if dst.exists():
        return f"Refused: {dst} already exists."
    if src.is_dir() and _under(dst, src):
        return "Refused: cannot copy a folder into itself."
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.is_dir():
        shutil.copytree(src, dst)
    else:
        shutil.copy2(src, dst)
    return f"Copied to {dst}"


@safe_once
def rename_file(path: str, new_name: str) -> str:
    """Rename a file or folder (new_name is only the name, e.g. 'report-final.docx'). Never overwrites."""
    src = _resolve(path)
    if not src.exists():
        return f"Not found: {src}"
    if not new_name or re.search(r'[\\/:*?"<>|]', new_name) or new_name in (".", ".."):
        return "Refused: new_name must be a plain file name without slashes or special characters."
    dst = src.with_name(new_name)
    bad = _guard(src, structural=True) or _guard(dst)
    if bad:
        return bad
    if dst.exists() and _norm(dst) != _norm(src):
        return f"Refused: {dst} already exists."
    os.rename(src, dst)
    return f"Renamed to {dst}"



@safe
def search_files(name_query: str, folder: str = "", max_results: int = 20) -> str:
    """Search for files/folders on the PC by part of the name. folder empty = Desktop, Documents, Downloads, Videos, Pictures, Music."""
    home = Path.home()
    roots = [Path(folder)] if folder else [home / d for d in ("Desktop", "Documents", "Downloads", "Videos", "Pictures", "Music")]
    q, found, deadline = name_query.lower(), [], time.time() + 20
    for root in roots:
        for dp, dn, fn in os.walk(root):
            dn[:] = [d for d in dn if not d.startswith(".") and d not in ("node_modules", "__pycache__", "AppData")]
            for n in dn + fn:
                if q in n.lower():
                    found.append(os.path.join(dp, n))
                    if len(found) >= max_results:
                        return "\n".join(found)
            if time.time() > deadline:
                return "\n".join(found) + "\n(search time limit reached)"
    return "\n".join(found) or "Nothing found."


@safe
def open_path(path: str) -> str:
    """Open a file or folder with its default program (not executables - use install tool for those)."""
    if not os.path.exists(path):
        return f"Not found: {path}"
    if path.lower().endswith(RISKY):
        return "Refused: executables must go through run_installer (needs approval)."
    os.startfile(path) if os.name == "nt" else subprocess.Popen(["xdg-open", path])
    return f"Opened {path}"


# Friendly names -> what Windows can start directly (exe in App Paths / PATH, or a ms-... URI).
APP_ALIASES = {
    "notepad": "notepad.exe", "calculator": "calc.exe", "calc": "calc.exe", "paint": "mspaint.exe",
    "cmd": "cmd.exe", "command prompt": "cmd.exe", "powershell": "powershell.exe", "terminal": "wt.exe",
    "task manager": "taskmgr.exe", "explorer": "explorer.exe", "file explorer": "explorer.exe",
    "control panel": "control.exe", "settings": "ms-settings:", "snipping tool": "snippingtool.exe",
    "wordpad": "write.exe", "word": "winword.exe", "excel": "excel.exe", "powerpoint": "powerpnt.exe",
    "outlook": "outlook.exe", "chrome": "chrome.exe", "google chrome": "chrome.exe", "edge": "msedge.exe",
    "firefox": "firefox.exe", "vs code": "code", "vscode": "code", "visual studio code": "code",
    "camera": "microsoft.windows.camera:", "photos": "ms-photos:", "store": "ms-windows-store:",
    "clock": "ms-clock:", "alarms": "ms-clock:", "maps": "bingmaps:", "mail": "outlookmail:",
}


def _start_menu_dirs():
    dirs = []
    for env in ("ProgramData", "APPDATA"):
        if os.environ.get(env):
            dirs.append(Path(os.environ[env]) / "Microsoft" / "Windows" / "Start Menu" / "Programs")
    return [d for d in dirs if d.exists()]


def _start_menu_shortcuts():
    """-> {display name: path of .lnk/.url} for every Start Menu shortcut."""
    found = {}
    for d in _start_menu_dirs():
        for dp, _dn, fn in os.walk(d):
            for f in fn:
                if f.lower().endswith((".lnk", ".url")):
                    found.setdefault(Path(f).stem, os.path.join(dp, f))
    return found


def _store_apps():
    """-> {name: AppID} from PowerShell Get-StartApps (Microsoft Store / UWP apps such as WhatsApp, Netflix)."""
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command",
                            "Get-StartApps | ForEach-Object { $_.Name + '|' + $_.AppID }"],
                           capture_output=True, text=True, timeout=20, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        out = {}
        for line in r.stdout.splitlines():
            if "|" in line:
                name, appid = line.rsplit("|", 1)
                out[name.strip()] = appid.strip()
        return out
    except Exception:
        return {}


def _best_match(query: str, names):
    """Exact > starts-with > all words contained; shortest name wins ties."""
    q = query.lower().strip()
    words = q.split()
    scored = []
    for n in names:
        nl = n.lower()
        if nl == q:
            scored.append((0, len(n), n))
        elif nl.startswith(q):
            scored.append((1, len(n), n))
        elif all(w in nl for w in words):
            scored.append((2, len(n), n))
    return min(scored)[2] if scored else None


@safe
def list_installed_apps(query: str = "") -> str:
    """List apps installed on this PC (Start Menu + Microsoft Store apps). query filters by name."""
    names = set(_start_menu_shortcuts()) | set(_store_apps())
    q = query.lower().strip()
    hits = sorted(n for n in names if not q or all(w in n.lower() for w in q.split()))
    return "\n".join(hits[:60]) or "No matching installed app found."


@safe_once
def launch_app(name: str) -> str:
    """Open ANY application on this PC by its name (e.g. notepad, calculator, chrome, spotify, whatsapp, photoshop,
    vlc, word, excel, vs code, settings) or by a full path to a .exe / shortcut. If unsure of the exact name call
    list_installed_apps first. Opening a raw .exe/.bat path needs user approval."""
    name = (name or "").strip().strip('"')
    if not name or re.search(r"[\x00-\x1f|<>]", name):
        return "Refused: invalid app name."
    if os.name != "nt":
        exe = shutil.which(name)
        if not exe:
            return f"App not found: {name}"
        subprocess.Popen([exe], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return f"Launching {name}"

    key = name.lower()
    # 1) friendly alias (notepad, calculator, word, settings ...)
    if key in APP_ALIASES:
        try:
            os.startfile(APP_ALIASES[key])
            return f"DONE. Opened {name}."
        except OSError:
            pass
    # 2) an explicit path
    exp = os.path.expandvars(name)
    if os.path.exists(exp):
        if exp.lower().endswith(RISKY) and request_approval(
                "RUN PROGRAM", {"Program": exp}, note="VIDHYUT wants to start this program file.") is None:
            return DENIED
        os.startfile(exp)
        return f"DONE. Opened {exp}."
    # 3) Start Menu shortcuts (every normally installed app)
    shortcuts = _start_menu_shortcuts()
    hit = _best_match(name, shortcuts)
    if hit:
        os.startfile(shortcuts[hit])
        return f"DONE. Opened {hit}."
    # 4) Microsoft Store / UWP apps
    store = _store_apps()
    hit = _best_match(name, store)
    if hit:
        subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{store[hit]}"])
        return f"DONE. Opened {hit}."
    # 5) anything on PATH / registered in App Paths
    exe = shutil.which(name)
    if exe:
        subprocess.Popen([exe])
        return f"DONE. Opened {exe}."
    try:
        os.startfile(name if name.lower().endswith(".exe") else name + ".exe")
        return f"DONE. Opened {name}."
    except OSError:
        pass
    return f"Could not find an app called '{name}'. Call list_installed_apps('{name.split()[0]}') to see the exact names."


@safe_once
def delete_file(path: str) -> str:
    """Delete a file or folder (moved to Recycle Bin). User approval required."""
    from send2trash import send2trash
    p = _resolve(path)
    if not p.exists():
        return f"Not found: {p}"
    bad = _guard(p, structural=True)
    if bad:
        return bad
    fields = {"Path": str(p)}
    if p.is_dir():
        fields["Contains"] = f"{_count_items(p)} items (folder)"
    else:
        fields["Size"] = _size(p.stat().st_size)
    if request_approval("DELETE FILE / FOLDER", fields, note="Goes to the Recycle Bin.") is None:
        return DENIED
    send2trash(str(p))
    return f"Moved to Recycle Bin: {p}"


@safe_once
def move_file(source: str, destination: str) -> str:
    """Move a file or folder to another folder/path. Will not overwrite existing files (use rename_file to rename)."""
    src, dest = _resolve(source), _resolve(destination)
    if not src.exists():
        return f"Not found: {src}"
    if dest.is_dir():
        dest = dest / src.name
    bad = _guard(src, structural=True) or _guard(dest)
    if bad:
        return bad
    if dest.exists():
        return f"Refused: {dest} already exists."
    if src.is_dir() and _under(dest, src):
        return "Refused: cannot move a folder into itself."
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src), str(dest))
    return f"Moved to {dest}"


@safe_once
def download_file(url: str, filename: str = "") -> str:
    """Download a file from the internet into the Downloads folder."""
    name = filename or url.split("?")[0].rstrip("/").split("/")[-1] or "download.bin"
    dest = config.DOWNLOADS_DIR / name
    if dest.suffix.lower() in RISKY:
        if request_approval("DOWNLOAD PROGRAM FILE", {"URL": url, "Save as": str(dest)}) is None:
            return DENIED
    with requests.get(url, stream=True, timeout=60) as r:
        r.raise_for_status()
        with open(dest, "wb") as f:
            for chunk in r.iter_content(1024 * 256):
                f.write(chunk)
    return f"Downloaded to {dest}"


@safe_once
def run_installer(path: str) -> str:
    """Run a downloaded installer (.exe/.msi). User approval required; Windows may also show a UAC prompt."""
    if not os.path.isfile(path):
        return f"Not found: {path}"
    if request_approval("INSTALL SOFTWARE", {"Installer": path},
                        note="Only approve installers you downloaded from a source you trust.") is None:
        return DENIED
    os.startfile(path)
    return "Installer started. Follow its window / UAC prompt."


@safe
def winget_search(query: str) -> str:
    """Search for installable software with Windows Package Manager (winget)."""
    r = subprocess.run(["winget", "search", query, "--accept-source-agreements"], capture_output=True, text=True, timeout=60)
    return r.stdout[-3000:] or r.stderr[-500:]


@safe_once
def winget_install(package_id: str) -> str:
    """Install software silently via winget using its exact package id (e.g. VideoLAN.VLC). User approval required."""
    if not re.fullmatch(r"[\w.\-+]+", package_id):
        return "Refused: invalid package id."
    if request_approval("INSTALL SOFTWARE (winget)", {"Package": package_id}) is None:
        return DENIED
    flags = subprocess.CREATE_NEW_CONSOLE if os.name == "nt" else 0
    subprocess.Popen(["winget", "install", "--id", package_id, "-e", "--accept-package-agreements",
                      "--accept-source-agreements"], creationflags=flags)
    return f"Installing {package_id} in a separate console window."


# ------------------------------------------------------------------ FAVOURITE FOLDERS (open by name, no path)
@safe
def open_favorite_folder(name: str) -> str:
    """Open one of the user's FAVOURITE FOLDERS by its short name (e.g. 'projects', 'study'). No path needed.
    Call list_favorite_folders if unsure of the names."""
    hit = folders.find(name)
    if not hit:
        names = ", ".join(folders.list_all()) or "none saved yet"
        return f"No favourite folder called '{name}'. Saved favourites: {names}."
    try:
        folders.open_folder(hit[1])
    except Exception as e:  # noqa
        return f"Could not open {hit[1]}: {e}"
    return f"DONE. Opened favourite folder '{hit[0]}' ({hit[1]})."


@safe
def list_favorite_folders() -> str:
    """List the user's favourite folders (short name -> path)."""
    fav = folders.list_all()
    return "\n".join(f"{n} -> {p}" for n, p in fav.items()) or "No favourite folders saved yet (SETTINGS -> FAVOURITE FOLDERS)."


@safe_once
def add_favorite_folder(name: str, path: str) -> str:
    """Save a folder as a favourite so the user can open it later just by saying its name. path = full path or
    'desktop/Project'. name = short word(s) the user will say."""
    p = _resolve(path)
    if _under(p, config.DATA_DIR):
        return "Refused: that is VIDHYUT's private data folder."
    return f"DONE. Saved favourite folder '{folders.add(name, str(p))}' -> {p}"


@safe_once
def remove_favorite_folder(name: str) -> str:
    """Remove a favourite folder shortcut (the real folder is NOT deleted)."""
    return f"DONE. Removed favourite '{name}'." if folders.remove(name) else f"No favourite folder called '{name}'."
