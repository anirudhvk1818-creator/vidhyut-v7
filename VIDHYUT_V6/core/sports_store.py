"""Daily SPORTS + FITNESS tracker (data layer).

Everything lives in  %APPDATA%\\VIDHYUT\\sports_log.json  :
    { "2026-11-27": {"sessions": [{id, activity, category, minutes, intensity, note, ts}],
                     "metrics":  {weight, steps, sleep, water}} , ... }

Used by the SPORTS tab (ui/sports_tab.py) and by the chat tools (tools/registry.py).
Safe to call from any thread; the GUI is told to refresh through bus.sports_changed.
"""
import json
import os
import threading
import time
import uuid
from datetime import date, datetime, timedelta

from core import config
from core.events import bus

LOG_FILE = config.DATA_DIR / "sports_log.json"
_lock = threading.RLock()

INTENSITY = {"Light": 0.8, "Moderate": 1.0, "Hard": 1.25}
DEFAULT_WEIGHT = 65.0          # kg, only used for the calorie estimate until a weight is logged

# (activity, MET value) - MET is used for the rough calorie estimate: kcal = MET x kg x hours x intensity.
SPORTS = [
    # --- team / field games ---
    ("Cricket", 5.0), ("Football", 7.0), ("Hockey", 7.8), ("Kabaddi", 7.0), ("Kho-Kho", 7.0),
    ("Volleyball", 4.0), ("Basketball", 6.5), ("Handball", 8.0), ("Rugby", 8.3), ("Baseball / Softball", 5.0),
    ("Netball", 6.0), ("Ultimate Frisbee", 8.0), ("Polo", 8.0), ("Gilli-Danda", 4.0), ("Lagori (Seven Stones)", 5.0),
    ("Dodgeball", 5.0), ("Tug of War", 6.0),
    # --- racquet / bat sports ---
    ("Badminton", 5.5), ("Table Tennis", 4.0), ("Tennis", 7.3), ("Squash", 7.3), ("Pickleball", 4.5),
    # --- athletics ---
    ("Sprint (100m / 200m / 400m)", 10.0), ("Middle / Long Distance Run", 9.8), ("Marathon", 10.0), ("Relay Race", 10.0),
    ("Hurdles", 10.0), ("Long Jump / Triple Jump", 6.0), ("High Jump / Pole Vault", 6.0),
    ("Shot Put / Discus / Javelin", 4.0), ("Race Walking", 6.5), ("Cross Country", 9.0),
    # --- combat sports ---
    ("Wrestling (Kushti)", 6.0), ("Boxing", 7.8), ("Judo", 10.3), ("Karate", 10.3), ("Taekwondo", 10.3),
    ("Kickboxing", 10.0), ("MMA", 9.0), ("Fencing", 6.0), ("Kalaripayattu", 8.0),
    # --- water sports ---
    ("Swimming", 6.0), ("Water Polo", 10.0), ("Rowing", 7.0), ("Kayaking / Canoeing", 5.0), ("Diving", 3.0),
    ("Surfing", 3.0), ("Sailing", 3.0),
    # --- precision / strength / other ---
    ("Archery", 4.3), ("Shooting", 2.5), ("Golf", 4.8), ("Gymnastics", 3.8), ("Weightlifting", 6.0),
    ("Powerlifting", 6.0), ("Bodybuilding", 5.0), ("Mallakhamba", 5.0), ("Rock Climbing", 8.0),
    ("Skating (Roller / Ice)", 7.0), ("Skateboarding", 5.0), ("Horse Riding", 5.5), ("Cycling (Sport / Race)", 8.5),
    ("Trekking / Hiking", 6.0), ("Triathlon", 9.0),
    # --- indoor / mind sports ---
    ("Chess", 1.5), ("Carrom", 2.0), ("Billiards / Snooker", 2.5), ("Bowling", 3.0), ("Darts", 2.5),
]

FITNESS = [
    ("Running / Jogging", 9.0), ("Walking", 3.5), ("Brisk Walking", 4.5), ("Treadmill / Cardio Machine", 8.0),
    ("Gym - Weight Training", 5.0), ("Gym - Chest / Triceps", 5.0), ("Gym - Back / Biceps", 5.0),
    ("Gym - Legs", 5.5), ("Gym - Shoulders", 5.0), ("Gym - Full Body", 5.5),
    ("Push-ups", 8.0), ("Pull-ups", 8.0), ("Sit-ups / Crunches", 3.8), ("Plank / Core", 3.8), ("Squats", 5.0),
    ("Lunges", 4.0), ("Burpees", 8.0), ("Skipping / Jump Rope", 11.0), ("HIIT", 8.5), ("CrossFit", 8.0),
    ("Calisthenics", 6.0), ("Resistance Bands", 3.5), ("Stair Climbing", 8.8), ("Cycling (Fitness)", 7.5),
    ("Yoga", 2.8), ("Surya Namaskar", 3.3), ("Pranayama / Meditation", 1.5), ("Stretching / Mobility", 2.3),
    ("Warm-up", 3.0), ("Cool-down", 2.5), ("Zumba / Aerobics", 6.5), ("Dance", 5.0), ("Pilates", 3.0),
    ("Foam Rolling / Recovery", 1.8), ("Sprint Drills", 10.0), ("Agility / Ladder Drills", 6.0),
]

CATEGORIES = ("SPORT", "FITNESS")
_CATALOGUE = {CATEGORIES[0]: dict(SPORTS), CATEGORIES[1]: dict(FITNESS)}
_ALL = {name.lower(): (name, cat, met) for cat, items in _CATALOGUE.items() for name, met in items.items()}


def activities(category: str):
    return [n for n, _ in (SPORTS if category == "SPORT" else FITNESS)]


ALIASES = {
    "gym": "Gym - Weight Training", "workout": "Gym - Full Body", "weights": "Gym - Weight Training",
    "weight training": "Gym - Weight Training", "pushup": "Push-ups", "pushups": "Push-ups", "push ups": "Push-ups",
    "pullup": "Pull-ups", "pullups": "Pull-ups", "situps": "Sit-ups / Crunches", "sit ups": "Sit-ups / Crunches",
    "crunches": "Sit-ups / Crunches", "plank": "Plank / Core", "run": "Running / Jogging", "running": "Running / Jogging",
    "jogging": "Running / Jogging", "daud": "Running / Jogging", "walk": "Walking", "walking": "Walking",
    "cycling": "Cycling (Fitness)", "cycle": "Cycling (Fitness)", "skipping": "Skipping / Jump Rope",
    "rope": "Skipping / Jump Rope", "soccer": "Football", "tt": "Table Tennis", "ping pong": "Table Tennis",
    "kushti": "Wrestling (Kushti)", "wrestling": "Wrestling (Kushti)", "suryanamaskar": "Surya Namaskar",
    "meditation": "Pranayama / Meditation", "pranayam": "Pranayama / Meditation", "stretching": "Stretching / Mobility",
    "aerobics": "Zumba / Aerobics", "zumba": "Zumba / Aerobics", "kho kho": "Kho-Kho", "kokho": "Kho-Kho",
    "gilli danda": "Gilli-Danda", "marathon": "Marathon", "sprint": "Sprint (100m / 200m / 400m)",
    "athletics": "Middle / Long Distance Run", "hiit": "HIIT", "swim": "Swimming", "tennis": "Tennis",
}


def find_activity(text: str):
    """(canonical name, category, MET) for a typed name. Unknown names become custom SPORT activities."""
    t = " ".join((text or "").split())
    low = t.lower()
    if low in _ALL:
        return _ALL[low]
    if low in ALIASES:
        return _ALL[ALIASES[low].lower()]
    if low:
        # typed text contains a known name ('cricket practice') -> longest known name wins
        inside = [k for k in _ALL if len(k) > 3 and k in low]
        if inside:
            return _ALL[max(inside, key=len)]
        for w in low.replace("-", " ").split():                 # 'soccer match' -> alias word 'soccer'
            if len(w) >= 3 and w in ALIASES:
                return _ALL[ALIASES[w].lower()]
        # a few words of a name ('swim', 'wrestl') -> names that START with it
        if len(low) >= 4:
            starts = [k for k in _ALL if k.startswith(low)]
            if starts:
                return _ALL[min(starts, key=len)]
    return (t.title() if t else "Activity"), "SPORT", 4.0


# ------------------------------------------------------------------ storage
def _read() -> dict:
    try:
        data = json.loads(LOG_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _write(data: dict):
    tmp = LOG_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, LOG_FILE)                                   # never leaves a half-written file


def parse_day(text) -> str:
    """'' / today / aaj -> today;  yesterday -> yesterday;  YYYY-MM-DD (or DD-MM-YYYY) -> that day."""
    t = (str(text) if text else "").strip().lower()
    if t in ("", "today", "aaj", "ajj"):
        return date.today().isoformat()
    if t in ("yesterday", "kal", "beeta kal"):
        return (date.today() - timedelta(days=1)).isoformat()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(t, fmt).date().isoformat()
        except ValueError:
            pass
    raise ValueError(f"Unknown date '{text}'. Use YYYY-MM-DD, 'today' or 'yesterday'.")


def get_day(day: str) -> dict:
    d = _read().get(day) or {}
    return {"sessions": list(d.get("sessions", [])), "metrics": dict(d.get("metrics", {}))}


def all_days() -> dict:
    return _read()


def latest_weight(upto: str = "") -> float:
    """Most recent logged weight on/before `upto` (a day string); falls back to DEFAULT_WEIGHT."""
    data = _read()
    for day in sorted(data, reverse=True):
        if upto and day > upto:
            continue
        w = (data[day].get("metrics") or {}).get("weight")
        if w:
            return float(w)
    return DEFAULT_WEIGHT


def calories(activity: str, minutes: float, intensity: str, weight: float) -> int:
    met = find_activity(activity)[2]
    return int(round(met * weight * (minutes / 60.0) * INTENSITY.get(intensity, 1.0)))


# ------------------------------------------------------------------ changes
def add_session(day: str, activity: str, minutes: float, intensity: str = "Moderate", note: str = "",
                category: str = "") -> dict:
    name, cat, _ = find_activity(activity)
    if category.upper() in CATEGORIES and name.lower() not in _ALL:
        cat = category.upper()                                  # user-typed custom activity keeps the chosen category
    minutes = int(max(1, min(1440, round(float(minutes)))))
    intensity = intensity.title() if intensity.title() in INTENSITY else "Moderate"
    s = {"id": uuid.uuid4().hex[:8], "activity": name, "category": cat, "minutes": minutes,
         "intensity": intensity, "note": (note or "").strip()[:200], "ts": time.strftime("%H:%M")}
    with _lock:
        data = _read()
        data.setdefault(day, {"sessions": [], "metrics": {}}).setdefault("sessions", []).append(s)
        _write(data)
    bus.sports_changed.emit()
    return s


def delete_session(day: str, session_id: str) -> bool:
    with _lock:
        data = _read()
        d = data.get(day)
        if not d:
            return False
        before = len(d.get("sessions", []))
        d["sessions"] = [s for s in d.get("sessions", []) if s.get("id") != session_id]
        if not d["sessions"] and not d.get("metrics"):
            data.pop(day, None)
        _write(data)
        changed = before != len(d.get("sessions", []))
    if changed:
        bus.sports_changed.emit()
    return changed


def set_metrics(day: str, **kw) -> dict:
    """weight (kg), steps, sleep (hours), water (glasses). A value of None / 0 clears that metric."""
    keys = {"weight": float, "steps": int, "sleep": float, "water": int}
    with _lock:
        data = _read()
        d = data.setdefault(day, {"sessions": [], "metrics": {}})
        m = d.setdefault("metrics", {})
        for k, cast in keys.items():
            if k in kw:
                v = kw[k]
                if v in (None, "", 0, 0.0):
                    m.pop(k, None)
                else:
                    m[k] = round(cast(v), 1) if cast is float else cast(v)
        if not d.get("sessions") and not m:
            data.pop(day, None)
        _write(data)
        out = dict(m)
    bus.sports_changed.emit()
    return out


# ------------------------------------------------------------------ statistics
def day_totals(day: str, data: dict = None) -> dict:
    data = data if data is not None else _read()
    d = data.get(day) or {}
    ss = d.get("sessions", [])
    w = latest_weight(day)
    return {"sessions": len(ss), "minutes": sum(s["minutes"] for s in ss),
            "kcal": sum(calories(s["activity"], s["minutes"], s.get("intensity", "Moderate"), w) for s in ss),
            "sport_min": sum(s["minutes"] for s in ss if s.get("category") == "SPORT"),
            "fit_min": sum(s["minutes"] for s in ss if s.get("category") == "FITNESS")}


def streak(today: str = "") -> int:
    """Consecutive active days up to today (if today is still empty the streak from yesterday still counts)."""
    data = _read()
    d = date.fromisoformat(today) if today else date.today()
    if not (data.get(d.isoformat()) or {}).get("sessions"):
        d -= timedelta(days=1)
    n = 0
    while (data.get(d.isoformat()) or {}).get("sessions"):
        n += 1
        d -= timedelta(days=1)
    return n


def last_days(n: int, end: str = "") -> list:
    """[(day_iso, minutes)] for the n days ending at `end` (default today), oldest first."""
    data = _read()
    e = date.fromisoformat(end) if end else date.today()
    return [((e - timedelta(days=i)).isoformat(), day_totals((e - timedelta(days=i)).isoformat(), data)["minutes"])
            for i in range(n - 1, -1, -1)]


def top_activities(days: int = 30, limit: int = 8) -> list:
    """[(activity, total_minutes, sessions)] for the last `days` days."""
    data, start = _read(), (date.today() - timedelta(days=days - 1)).isoformat()
    agg = {}
    for day, d in data.items():
        if day >= start:
            for s in d.get("sessions", []):
                m, c = agg.get(s["activity"], (0, 0))
                agg[s["activity"]] = (m + s["minutes"], c + 1)
    return sorted(((a, m, c) for a, (m, c) in agg.items()), key=lambda x: -x[1])[:limit]


def weight_change(days: int = 30):
    """(latest, change_vs_oldest_in_window) or None when fewer than one weight was logged."""
    data, start = _read(), (date.today() - timedelta(days=days)).isoformat()
    pts = [(day, (d.get("metrics") or {}).get("weight")) for day, d in sorted(data.items())]
    pts = [(day, w) for day, w in pts if w]
    if not pts:
        return None
    window = [w for day, w in pts if day >= start] or [pts[-1][1]]
    return pts[-1][1], round(pts[-1][1] - window[0], 1)


def text_summary(days: int = 7) -> str:
    """Plain-text report for the chat assistant."""
    data = _read()
    today = date.today()
    lines, tot_min, active = [], 0, 0
    for i in range(days):
        day = (today - timedelta(days=i)).isoformat()
        t = day_totals(day, data)
        d = data.get(day) or {}
        if t["sessions"] or d.get("metrics"):
            what = ", ".join(f"{s['activity']} {s['minutes']}m" for s in d.get("sessions", []))
            met = ", ".join(f"{k} {v}" for k, v in (d.get("metrics") or {}).items())
            lines.append(f"{day}: {t['minutes']} min, ~{t['kcal']} kcal | {what}" + (f" | {met}" if met else ""))
            tot_min += t["minutes"]
            active += 1 if t["sessions"] else 0
    head = f"Last {days} days: {active} active day(s), {tot_min} minutes total. Current streak: {streak()} day(s)."
    top = top_activities(days if days >= 7 else 7, 5)
    if top:
        head += " Top: " + ", ".join(f"{a} ({m} min)" for a, m, _ in top) + "."
    return head + ("\n" + "\n".join(lines) if lines else "\nNothing logged yet.")
