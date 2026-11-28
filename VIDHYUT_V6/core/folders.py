"""Favourite folders: short name -> real path.  Say the name and VIDHYUT opens it - no path needed.

Stored in %APPDATA%\\VIDHYUT\\favorite_folders.json.  Matching is local and instant (no Gemini round-trip),
and tolerant of small speech-recognition / spelling mistakes (difflib).
"""
import difflib
import json
import os
import re
import subprocess
import sys
import threading

from core import config

FILE = config.DATA_DIR / "favorite_folders.json"
_lock = threading.Lock()

OPEN_WORDS = {"kholo", "khol", "kholna", "kholdo", "kholiye", "open", "chalao", "chalu", "dikhao", "dikha", "show",
              "launch", "jao", "le", "chalo", "start", "kar", "karo", "do", "de", "dena", "dijiye", "please", "plz",
              "pls", "bhai", "ko", "me", "mein", "ka", "ki", "ke", "folder", "dir", "directory", "ek", "zara", "jara",
              "mera", "meri", "mere", "wala", "wali", "vo", "wo", "the", "my", "to", "go", "mujhe", "hamara", "apna"}
VERBS = {"kholo", "khol", "kholna", "kholdo", "kholiye", "open", "chalao", "dikhao", "dikha", "show", "launch",
         "jao", "chalo", "start"}


def _read() -> dict:
    try:
        d = json.loads(FILE.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _write(d: dict):
    FILE.write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")


def _key(name: str) -> str:
    return re.sub(r"\s+", " ", (name or "").strip().lower())


def list_all() -> dict:
    """{display name: path}"""
    with _lock:
        return {v["name"]: v["path"] for v in _read().values()}


def add(name: str, path: str) -> str:
    name = re.sub(r"\s+", " ", (name or "").strip())
    path = os.path.expandvars(os.path.expanduser((path or "").strip().strip('"')))
    if not name:
        raise ValueError("Folder ka koi naam do (jaise: projects, study, movies).")
    if not os.path.isdir(path):
        raise ValueError(f"Ye folder nahi mila: {path}")
    with _lock:
        d = _read()
        d[_key(name)] = {"name": name, "path": os.path.abspath(path)}
        _write(d)
    return name


def remove(name: str) -> bool:
    with _lock:
        d = _read()
        hit = d.pop(_key(name), None)
        if hit is None:                                   # also accept a close name
            m = difflib.get_close_matches(_key(name), list(d), n=1, cutoff=0.8)
            hit = d.pop(m[0], None) if m else None
        if hit is not None:
            _write(d)
        return hit is not None


def _tokens(t: str):
    return re.findall(r"[a-z0-9\u0900-\u097F]+", (t or "").lower())


def _tok_match(a: str, b: str) -> bool:
    if a == b:
        return True
    if len(a) >= 4 and len(b) >= 4:
        return difflib.SequenceMatcher(None, a, b).ratio() >= 0.84
    return False


def find(query: str):
    """Best favourite for a name / sentence -> (display name, path) or None."""
    favs = list_all()
    if not favs:
        return None
    q = _tokens(query)
    best, best_len = None, 0
    for name, path in favs.items():
        nt = _tokens(name)
        if not nt:
            continue
        if all(any(_tok_match(n, w) for w in q) for n in nt) and len(nt) > best_len:
            best, best_len = (name, path), len(nt)
    return best


def open_folder(path: str):
    if not os.path.isdir(path):
        raise FileNotFoundError(path)
    if os.name == "nt":
        os.startfile(path)                                # instant, no shell
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def match_open_command(text: str):
    """If the message is just 'open <favourite folder>' return (name, path), else None.

    Deliberately strict so normal chat is never hijacked: the message must be short, must contain the folder
    name, and either contain an 'open' word or consist of nothing but the folder name (+ the word 'folder')."""
    toks = _tokens(text)
    if not toks or len(toks) > 8:
        return None
    hit = find(text)
    if not hit:
        return None
    name_toks = _tokens(hit[0])
    rest = []
    used = set()
    for w in toks:                                        # words that are not part of the folder name
        idx = next((i for i, n in enumerate(name_toks) if i not in used and _tok_match(n, w)), None)
        if idx is None:
            rest.append(w)
        else:
            used.add(idx)
    has_verb = any(w in VERBS for w in rest)
    only_noise = all(w in OPEN_WORDS for w in rest)
    if (has_verb and only_noise) or (not rest) or (rest == ["folder"]):
        return hit
    return None
