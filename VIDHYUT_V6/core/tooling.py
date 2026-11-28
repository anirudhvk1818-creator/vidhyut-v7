import functools
import json

from core.events import bus

# Results of side-effect tools (send email, upload, delete ...) executed during the CURRENT user message.
# If Gemini fails after a tool ran and the request is retried, the tool must NOT run twice.
_done = {}


def reset_turn():
    _done.clear()


def executed_actions():
    return list(_done.values())


def _wrap(fn, once):
    @functools.wraps(fn)
    def wrapper(*a, **k):
        key = None
        if once:
            key = fn.__name__ + json.dumps([a, k], sort_keys=True, default=str)
            if key in _done:
                return _done[key][1]        # already done in this turn -> no second email / upload / delete
        bus.status.emit(f"⚙ running {fn.__name__} …")
        try:
            res = fn(*a, **k)
        except Exception as e:  # noqa
            try:
                from core.v6.database import audit
                audit(fn.__name__, "arguments omitted for privacy", "error")
            except Exception:
                pass
            return f"ERROR in {fn.__name__}: {e}"
        try:
            from core.v6.database import audit
            audit(fn.__name__, "arguments omitted for privacy", "completed")
        except Exception:
            pass
        if once:
            _done[key] = (fn.__name__, res)
        return res
    return wrapper


def safe(fn):
    """Read-only tool: errors go back to Gemini as text instead of crashing the chat."""
    return _wrap(fn, False)


def safe_once(fn):
    """Side-effect tool: runs at most once per identical call within one user message."""
    return _wrap(fn, True)
