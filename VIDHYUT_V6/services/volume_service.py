"""PC sound control (Windows): volume get / set / change and mute.

Best path: pycaw (exact percentages).  If pycaw / comtypes are not installed, falls back to the keyboard volume
keys (works on every Windows PC, steps of 2%, can't read the current level).
"""
import os
import time

from core.tooling import safe, safe_once

_VK_MUTE, _VK_DOWN, _VK_UP = 0xAD, 0xAE, 0xAF


def _endpoint():
    """IAudioEndpointVolume of the default speakers (pycaw old + new API)."""
    from ctypes import POINTER, cast
    from comtypes import CLSCTX_ALL
    try:
        import comtypes
        comtypes.CoInitialize()                           # tools run on the worker thread
    except Exception:
        pass
    from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
    dev = AudioUtilities.GetSpeakers()
    ev = getattr(dev, "EndpointVolume", None)             # newer pycaw
    if ev is not None:
        return ev
    iface = dev.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
    return cast(iface, POINTER(IAudioEndpointVolume))


def _press(vk: int, times: int = 1):
    import ctypes
    for _ in range(times):
        ctypes.windll.user32.keybd_event(vk, 0, 0, 0)
        ctypes.windll.user32.keybd_event(vk, 0, 2, 0)     # key up
        time.sleep(0.004)


def _clamp(v) -> int:
    try:
        return max(0, min(100, int(round(float(v)))))
    except (TypeError, ValueError):
        raise ValueError("volume must be a number from 0 to 100")


# ---- plain functions (used by chat tools AND by the instant quick-commands)
def get() -> tuple:
    """-> (percent or None, muted or None)"""
    if os.name != "nt":
        raise RuntimeError("Volume control is only available on Windows.")
    try:
        ep = _endpoint()
        return int(round(ep.GetMasterVolumeLevelScalar() * 100)), bool(ep.GetMute())
    except Exception:
        return None, None


def set_percent(p: int) -> str:
    if os.name != "nt":
        raise RuntimeError("Volume control is only available on Windows.")
    p = _clamp(p)
    try:
        ep = _endpoint()
        ep.SetMute(0, None)
        ep.SetMasterVolumeLevelScalar(p / 100.0, None)
        return f"Volume {p}% par set ho gaya."
    except Exception:                                      # no pycaw -> keyboard keys (2% per press)
        _press(_VK_DOWN, 50)
        _press(_VK_UP, round(p / 2))
        return f"Volume lagbhag {p}% par set ho gaya."


def change(delta: int) -> str:
    if os.name != "nt":
        raise RuntimeError("Volume control is only available on Windows.")
    delta = max(-100, min(100, int(delta)))
    cur, _m = get()
    if cur is not None:
        return set_percent(cur + delta)
    _press(_VK_UP if delta > 0 else _VK_DOWN, max(1, abs(delta) // 2))
    return "Volume " + ("badha" if delta > 0 else "kam kar") + " diya."


def mute(on: bool = True) -> str:
    if os.name != "nt":
        raise RuntimeError("Volume control is only available on Windows.")
    try:
        _endpoint().SetMute(1 if on else 0, None)
    except Exception:
        _cur, muted = get()
        if muted is None or muted != on:                  # blind toggle only if we cannot read the state
            _press(_VK_MUTE)
    return "Sound mute kar diya." if on else "Sound unmute kar diya."


# ---- tools exposed to Gemini
@safe
def get_volume() -> str:
    """Current PC speaker volume (0-100) and whether the sound is muted."""
    p, m = get()
    if p is None:
        return "Could not read the volume (install pycaw: pip install pycaw). Setting it still works."
    return f"Volume is {p}%." + (" Sound is MUTED." if m else "")


@safe_once
def set_volume(percent: int) -> str:
    """Set the PC speaker volume to an exact percentage (0-100). Also unmutes."""
    return "DONE. " + set_percent(percent)


@safe_once
def change_volume(change_by: int) -> str:
    """Make the PC volume louder (positive number, e.g. 10) or quieter (negative number, e.g. -10), in percentage points."""
    return "DONE. " + change(change_by)


@safe_once
def mute_volume(muted: bool = True) -> str:
    """Mute (muted=True) or unmute (muted=False) the PC sound."""
    return "DONE. " + mute(bool(muted))
