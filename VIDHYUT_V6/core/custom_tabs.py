"""User-made tabs ("Logins", "Notes", "Expenses" ...). Data layer only - the UI is ui/custom_tab.py.

A custom tab = name + icon + columns + rows + a per-tab lock flag. Stored in %APPDATA%\\VIDHYUT\\custom_tabs.json.

Columns marked *secret* (e.g. Password) are stored ENCRYPTED (Fernet / AES). The key lives in Windows
Credential Manager (same place as the Gemini key), not in the json file, so copying custom_tabs.json alone
does not reveal the passwords. The chat assistant can never read or write secret columns.
"""
import copy
import json
import os
import re
import threading
import uuid

from core import config
from core.events import bus

TABS_FILE = config.DATA_DIR / "custom_tabs.json"
MAX_TABS, MAX_COLS, MAX_NAME, MAX_VALUE = 25, 12, 24, 600
_lock = threading.RLock()

PRESETS = {
    "Logins / Passwords": ("🔐", "Site, Username, Password*, Notes", True),
    "Notes": ("📝", "Title, Details", False),
    "Contacts": ("📇", "Name, Phone, Email, Notes", False),
    "Expenses": ("💰", "Date, Item, Amount, Notes", False),
    "Study / Goals": ("🎯", "Goal, Deadline, Status, Notes", False),
    "Blank (my own columns)": ("📁", "Title, Details", False),
}
ICONS = ["📁", "🔐", "📝", "📇", "💰", "🎯", "📚", "🏠", "🛒", "💼", "🎬", "🎵", "✈", "🩺", "⭐"]


# ------------------------------------------------------------------ encryption of secret cells
_fernet_obj = None


def _fernet():
    global _fernet_obj
    if _fernet_obj is not None:
        return _fernet_obj
    with _lock:
        try:
            from cryptography.fernet import Fernet
            key = config.get_secret("custom_tabs_key")
            if not key:
                key = Fernet.generate_key().decode()
                config.set_secret("custom_tabs_key", key)
            _fernet_obj = Fernet(key.encode())
        except Exception:
            _fernet_obj = False                       # cryptography missing -> stored as plain: (see encrypt)
    return _fernet_obj


def encrypt(text: str) -> str:
    if not text:
        return ""
    f = _fernet()
    return "enc:" + f.encrypt(text.encode("utf-8")).decode() if f else "plain:" + text


def decrypt(token: str) -> str:
    if not token:
        return ""
    try:
        if token.startswith("enc:"):
            f = _fernet()
            return f.decrypt(token[4:].encode()).decode("utf-8") if f else ""
        if token.startswith("plain:"):
            return token[6:]
    except Exception:
        return "⚠ unreadable"                         # key lost / file edited by hand
    return token


def encryption_available() -> bool:
    return bool(_fernet())


# ------------------------------------------------------------------ file
def _load() -> dict:
    try:
        d = json.loads(TABS_FILE.read_text(encoding="utf-8"))
        if isinstance(d, dict) and isinstance(d.get("tabs"), list):
            return d
    except Exception:
        pass
    return {"tabs": []}


def _save(d: dict):
    tmp = TABS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, TABS_FILE)


def _slug(name: str, taken) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "tab"
    out, n = base, 2
    while out in taken:
        out, n = f"{base}-{n}", n + 1
    return out


def clean_name(name: str) -> str:
    return re.sub(r"\s+", " ", (name or "")).strip()[:MAX_NAME]


def parse_columns(columns=None, secret_columns=None) -> list:
    """['Site', 'Password*'] or 'Site, Password*' (+ optional secret list) -> [{'name', 'secret'}]. A trailing * = secret."""
    if isinstance(columns, str):
        columns = columns.split(",")
    if isinstance(secret_columns, str):
        secret_columns = secret_columns.split(",")
    secret_names = {clean_name(c).rstrip("*").strip().lower() for c in (secret_columns or []) if str(c).strip()}
    out, seen = [], set()
    for c in columns or []:
        raw = clean_name(str(c))
        secret = raw.endswith("*") or raw.rstrip("*").strip().lower() in secret_names
        name = raw.rstrip("*").strip()
        if name and name.lower() not in seen:
            seen.add(name.lower())
            out.append({"name": name, "secret": secret})
    return out[:MAX_COLS] or [{"name": "Title", "secret": False}, {"name": "Details", "secret": False}]


# ------------------------------------------------------------------ read
def list_tabs() -> list:
    with _lock:
        return copy.deepcopy(_load()["tabs"])


def get_tab(tab_id: str):
    return next((t for t in list_tabs() if t["id"] == tab_id), None)


def find(ref: str):
    """Find a tab by id or by name (exact, then 'starts with', then 'contains'); case-insensitive."""
    r = (ref or "").strip().lower()
    if not r:
        return None
    tabs = list_tabs()
    for test in (lambda t: r in (t["id"], t["name"].lower()),
                 lambda t: t["name"].lower().startswith(r),
                 lambda t: r in t["name"].lower() or t["name"].lower() in r,
                 lambda t: any(len(w) >= 4 and (t["name"].lower().startswith(w) or w.startswith(t["name"].lower()))
                               for w in re.findall(r"\w+", r))):
        hits = [t for t in tabs if test(t)]
        if hits:
            return hits[0]
    return None


def secret_names(tab: dict) -> list:
    return [c["name"] for c in tab["columns"] if c["secret"]]


# ------------------------------------------------------------------ structure changes
def create_tab(name: str, columns=None, secret_columns=None, icon: str = "", locked: bool = False) -> dict:
    name = clean_name(name)
    if not name:
        raise ValueError("Tab needs a name.")
    with _lock:
        d = _load()
        if len(d["tabs"]) >= MAX_TABS:
            raise ValueError(f"Maximum {MAX_TABS} custom tabs reached. Delete one first.")
        if any(t["name"].lower() == name.lower() for t in d["tabs"]):
            raise ValueError(f"A tab named '{name}' already exists.")
        tab = {"id": _slug(name, {t["id"] for t in d["tabs"]}), "name": name, "icon": (icon or "📁")[:2],
               "columns": parse_columns(columns, secret_columns), "locked": bool(locked), "rows": []}
        d["tabs"].append(tab)
        _save(d)
    bus.tabs_changed.emit()
    return copy.deepcopy(tab)


def delete_tab(tab_id: str) -> bool:
    with _lock:
        d = _load()
        n = len(d["tabs"])
        d["tabs"] = [t for t in d["tabs"] if t["id"] != tab_id]
        if len(d["tabs"]) == n:
            return False
        _save(d)
    bus.tabs_changed.emit()
    return True


def set_locked(tab_id: str, locked: bool) -> bool:
    with _lock:
        d = _load()
        t = next((t for t in d["tabs"] if t["id"] == tab_id), None)
        if not t:
            return False
        t["locked"] = bool(locked)
        _save(d)
    bus.tabs_changed.emit()
    return True


def add_column(tab_id: str, name: str, secret: bool = False) -> bool:
    name = clean_name(name).rstrip("*").strip()
    with _lock:
        d = _load()
        t = next((t for t in d["tabs"] if t["id"] == tab_id), None)
        if not t or not name or len(t["columns"]) >= MAX_COLS:
            return False
        if any(c["name"].lower() == name.lower() for c in t["columns"]):
            return False
        t["columns"].append({"name": name, "secret": bool(secret)})
        _save(d)
    bus.tabs_changed.emit()
    return True


# ------------------------------------------------------------------ rows
def _store_values(tab: dict, values: dict, old: dict = None) -> dict:
    out = dict(old or {})
    for c in tab["columns"]:
        if c["name"] in values:
            v = str(values[c["name"]] or "").strip()[:MAX_VALUE]
            out[c["name"]] = encrypt(v) if (c["secret"] and v) else v
    return out


def add_row(tab_id: str, values: dict) -> dict:
    with _lock:
        d = _load()
        t = next((t for t in d["tabs"] if t["id"] == tab_id), None)
        if not t:
            raise ValueError("Tab not found.")
        row = {"id": uuid.uuid4().hex[:8], "values": _store_values(t, values)}
        t["rows"].append(row)
        _save(d)
    bus.tab_rows_changed.emit(tab_id)
    return row


def update_row(tab_id: str, row_id: str, values: dict) -> bool:
    with _lock:
        d = _load()
        t = next((t for t in d["tabs"] if t["id"] == tab_id), None)
        r = next((r for r in (t or {}).get("rows", []) if r["id"] == row_id), None)
        if not r:
            return False
        r["values"] = _store_values(t, values, r["values"])
        _save(d)
    bus.tab_rows_changed.emit(tab_id)
    return True


def delete_row(tab_id: str, row_id: str) -> bool:
    with _lock:
        d = _load()
        t = next((t for t in d["tabs"] if t["id"] == tab_id), None)
        if not t:
            return False
        n = len(t["rows"])
        t["rows"] = [r for r in t["rows"] if r["id"] != row_id]
        if len(t["rows"]) == n:
            return False
        _save(d)
    bus.tab_rows_changed.emit(tab_id)
    return True


def public_rows(tab: dict) -> list:
    """Rows for the chat assistant: secret cells are replaced by '••••' (or '' when empty)."""
    sec = set(secret_names(tab))
    return [{c["name"]: (("••••" if r["values"].get(c["name"]) else "") if c["name"] in sec
                         else r["values"].get(c["name"], "")) for c in tab["columns"]} for r in tab["rows"]]
