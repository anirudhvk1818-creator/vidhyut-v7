"""Long-term memory: (1) facts about the user, (2) full chat history on disk."""
import json
import re
import threading
import time

from core import config
from core.events import bus

FACTS = config.DATA_DIR / "memory.json"
HIST = config.DATA_DIR / "history.json"
_lock = threading.Lock()


def _read(p, default):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return default


def _write(p, data):
    p.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


# ---------- facts ----------
def list_facts():
    return _read(FACTS, [])


def add_fact(text: str) -> bool:
    text = text.strip()
    with _lock:
        facts = _read(FACTS, [])
        if not text or text.lower() in [f["text"].lower() for f in facts]:
            return False
        facts.append({"text": text, "ts": time.strftime("%Y-%m-%d")})
        _write(FACTS, facts[-200:])
    bus.memory_changed.emit()
    return True


def delete_fact(index: int):
    with _lock:
        facts = _read(FACTS, [])
        if 0 <= index < len(facts):
            facts.pop(index)
            _write(FACTS, facts)
    bus.memory_changed.emit()


def forget_matching(keyword: str) -> int:
    k = keyword.lower().strip()
    with _lock:
        facts = _read(FACTS, [])
        keep = [f for f in facts if k not in f["text"].lower()]
        _write(FACTS, keep)
    bus.memory_changed.emit()
    return len(facts) - len(keep)


def clear_facts():
    with _lock:
        _write(FACTS, [])
    bus.memory_changed.emit()


# ---------- chat history ----------
def append_turn(role: str, text: str):
    with _lock:
        h = _read(HIST, [])
        h.append({"role": role, "text": text[:4000], "ts": time.strftime("%Y-%m-%d %H:%M")})
        _write(HIST, h[-800:])


def recent_history(n: int = 24):
    return _read(HIST, [])[-n:]


def search_history(query: str, limit: int = 6):
    words = [w for w in re.findall(r"\w+", query.lower()) if len(w) > 2]
    if not words:
        return []
    scored = []
    for i, t in enumerate(_read(HIST, [])):
        low = t["text"].lower()
        sc = sum(1 for w in words if w in low)
        if sc:
            scored.append((sc, i, t))
    scored.sort(key=lambda x: (-x[0], -x[1]))
    return [t for _, _, t in scored[:limit]]


def clear_history():
    with _lock:
        _write(HIST, [])
    bus.memory_changed.emit()
