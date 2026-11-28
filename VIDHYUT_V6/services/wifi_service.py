"""Nearby Wi-Fi scan for the WIFI RADAR. Local only: nothing is sent anywhere, no password is read.

Windows: `netsh wlan show networks mode=bssid`   (Linux: nmcli, for testing)
"""
import re
import subprocess
import sys
import threading
import time
import zlib

_lock = threading.Lock()
_cache = (0.0, None)
TTL = 6.0


def _run(cmd, timeout=15):
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
    r = subprocess.run(cmd, capture_output=True, timeout=timeout, creationflags=flags)
    return (r.stdout or b"").decode("utf-8", errors="replace") + (r.stderr or b"").decode("utf-8", errors="replace")


def _angle(ssid):
    return (zlib.crc32(ssid.encode("utf-8", "replace")) % 3600) / 3600 * 6.2831853      # stable place on the radar


def _finish(nets, connected):
    best = {}
    for n in nets:
        key = n["ssid"] or "(hidden)"
        n["ssid"] = key
        if key not in best or n["signal"] > best[key]["signal"]:
            best[key] = n
    out = sorted(best.values(), key=lambda n: -n["signal"])
    for n in out:
        n["connected"] = bool(connected) and n["ssid"] == connected
        n["dbm"] = int(n["signal"] / 2 - 100)
        n["angle"] = _angle(n["ssid"])
    return out


def _scan_windows():
    out = _run(["netsh", "wlan", "show", "networks", "mode=bssid"])
    low = out.lower()
    nets, cur, bss = [], None, None
    for line in out.splitlines():
        m = re.match(r"^\s*SSID\s+\d+\s*:\s*(.*)$", line)
        if m:
            cur = {"ssid": m.group(1).strip(), "signal": 0, "secure": True, "channel": None}
            nets.append(cur)
            bss = None
            continue
        if cur is None:
            continue
        if re.match(r"^\s*Authentication\s*:\s*(.+)$", line):
            cur["secure"] = "open" not in line.lower().split(":", 1)[1]
        elif re.match(r"^\s*BSSID\s+\d+\s*:", line):
            bss = {"signal": 0, "channel": None}
        else:
            ms = re.match(r"^\s*[^:]+:\s*(\d+)\s*%\s*$", line)          # 'Signal : 78%'
            if ms and bss is not None:
                bss["signal"] = int(ms.group(1))
                if bss["signal"] >= cur["signal"]:
                    cur["signal"] = bss["signal"]
                continue
            mc = re.match(r"^\s*Channel\s*:\s*(\d+)", line)
            if mc and bss is not None and bss["signal"] >= cur["signal"]:
                cur["channel"] = int(mc.group(1))
    if not nets:
        if "location" in low:
            return {"ok": False, "error": "Windows Location ON karo (Settings → Privacy → Location) — tabhi Wi-Fi list milti hai.", "networks": []}
        if "no wireless interface" in low or "wlansvc" in low or "not running" in low:
            return {"ok": False, "error": "Is PC mein Wi-Fi adapter nahi mila.", "networks": []}
        return {"ok": True, "error": "", "networks": []}
    cur_ssid = ""
    try:
        for line in _run(["netsh", "wlan", "show", "interfaces"]).splitlines():
            m = re.match(r"^\s*SSID\s*:\s*(.+)$", line)
            if m:
                cur_ssid = m.group(1).strip()
                break
    except Exception:
        pass
    return {"ok": True, "error": "", "networks": _finish(nets, cur_ssid)}


def _scan_linux():
    out = _run(["nmcli", "-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY,CHAN", "dev", "wifi", "list"])
    nets, connected = [], ""
    for line in out.splitlines():
        parts = [p.replace("\\:", ":") for p in re.split(r"(?<!\\):", line)]
        if len(parts) < 5 or not parts[2].strip().isdigit():
            continue
        if parts[0].strip() == "*":
            connected = parts[1]
        nets.append({"ssid": parts[1], "signal": int(parts[2]), "secure": bool(parts[3].strip()),
                     "channel": int(parts[4]) if parts[4].strip().isdigit() else None})
    if not nets:
        return {"ok": False, "error": "Wi-Fi adapter / scan available nahi.", "networks": []}
    return {"ok": True, "error": "", "networks": _finish(nets, connected)}


def scan(force=False):
    """-> {'ok': bool, 'error': str, 'networks': [{ssid, signal(0-100), dbm, secure, channel, connected, angle}]}"""
    global _cache
    with _lock:
        if not force and _cache[1] is not None and time.time() - _cache[0] < TTL:
            return _cache[1]
    try:
        res = _scan_windows() if sys.platform == "win32" else _scan_linux()
    except FileNotFoundError:
        res = {"ok": False, "error": "Wi-Fi scan is system par supported nahi.", "networks": []}
    except Exception as exc:  # noqa
        res = {"ok": False, "error": f"Wi-Fi scan error: {exc}", "networks": []}
    with _lock:
        _cache = (time.time(), res)
    return res


def text_summary():
    res = scan(force=True)
    if not res["ok"]:
        return res["error"]
    if not res["networks"]:
        return "Aas-paas koi Wi-Fi network nahi mila."
    rows = []
    for n in res["networks"][:15]:
        tag = " (connected)" if n["connected"] else ""
        rows.append(f"{n['ssid']}{tag} - signal {n['signal']}% ({n['dbm']} dBm), "
                    f"{'secured' if n['secure'] else 'OPEN'}" + (f", channel {n['channel']}" if n["channel"] else ""))
    return f"{len(res['networks'])} Wi-Fi networks nearby:\n" + "\n".join(rows)
