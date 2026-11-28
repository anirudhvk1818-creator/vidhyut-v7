"""Instant commands that never need Gemini (no network, no waiting):

* "projects kholo"            -> opens your favourite folder
* "volume 40 karo", "mute", "awaaz badhao", "volume kam karo 20"

Each handler returns the reply text, or None when the message is not one of these (then it goes to Gemini).
Strict on purpose: only short messages that clearly look like such a command are caught.
"""
import re

from core import folders

_NUM = re.compile(r"(\d{1,3})")
_VOL_WORD = re.compile(r"\b(volume|sound|awaaz|awaz|aawaz|avaaz)\b")
_UP = re.compile(r"\b(badha\w*|badhao|increase|up|zyada|jyada|tez|loud|louder|unchi|oonchi|high)\b")
_DOWN = re.compile(r"\b(kam\w*|ghata\w*|decrease|down|dheema|dheemi|low|lower|quiet|halka|halki|neeche)\b")
_UNMUTE = re.compile(r"\b(unmute|un-mute)\b|\b(sound|awaaz|awaz|aawaz|volume)\s+(on|chalu|start)\b|"
                     r"\b(awaaz|awaz|aawaz)\s+(do|wapas|vapas)\b")
_MUTE = re.compile(r"\b(mute|silent|chup|shant)\b|\b(sound|awaaz|awaz|aawaz|volume)\s+(off|band)\b|"
                   r"\b(awaaz|awaz|aawaz)\s+band\b")


# Every word of a volume command must come from this list - so a normal sentence that merely contains the
# word "volume" or "sound" (e.g. "sound effects ke baare me batao") is never treated as a command.
_ALLOWED = set("""volume sound awaaz awaz aawaz avaaz badhao badha badhana badhado increase up zyada jyada tez loud louder
unchi oonchi high kam kar karo kr kro do de dena kardo krdo ghatao ghata ghatana decrease down dheema dheemi low lower
halka halki neeche mute unmute silent chup shant off on band chalu set par pe tak percent pratishat full max maximum
poori puri kitna kitni hai ho jao thoda thodi bahut ek please plz bhai pc ka ki ko se wapas vapas karna the make it
to by turn change current check what is my laptop speaker speakers aur thodasa""".split())


def _volume(text: str):
    t = text.lower().replace("%", " percent ").strip()
    words = re.findall(r"\w+", t)
    if not words or len(words) > 9:
        return None
    if any(not (w in _ALLOWED or w.isdigit()) for w in words):
        return None
    from services import volume_service as vs
    if _UNMUTE.search(t):
        return vs.mute(False)
    if _MUTE.search(t) and ("mute" in words or _VOL_WORD.search(t)):
        return vs.mute(True)
    if not _VOL_WORD.search(t):
        return None
    num = _NUM.search(t)
    if num and (_UP.search(t) or _DOWN.search(t)) and not re.search(r"\b(set|par|pe|tak|karo|kr|kar)\b", t.replace("kam kar", "")):
        n = int(num.group(1))
        return vs.change(n if _UP.search(t) else -n)
    if num:
        return vs.set_percent(int(num.group(1)))
    if _UP.search(t):
        return vs.change(10)
    if _DOWN.search(t):
        return vs.change(-10)
    if re.search(r"\b(full|max|maximum|poori|puri)\b", t):
        return vs.set_percent(100)
    if re.search(r"\b(kitna|kitni|what|current|check)\b", t):
        p, m = vs.get()
        return "Volume abhi " + (f"{p}%" if p is not None else "pata nahi chal raha") + (" (mute hai)" if m else "") + " hai."
    return None


def _folder(text: str):
    hit = folders.match_open_command(text)
    if not hit:
        return None
    name, path = hit
    try:
        folders.open_folder(path)
    except Exception as e:  # noqa
        return f"⚠ '{name}' folder nahi khul paya ({e}). SETTINGS → FAVOURITE FOLDERS me path check karo."
    return f"📂 '{name}' folder khol diya."


def try_handle(text: str):
    """-> reply string if handled locally, else None.  Never raises."""
    for fn in (_folder, _volume):
        try:
            r = fn(text)
        except Exception as e:  # noqa
            return f"⚠ {e}"
        if r:
            return r
    return None
