"""Connectivity-aware task policy. Cloud/Gmail/browser requests are never faked offline."""
from core.v6 import runtime, database
ONLINE_ONLY={"gemini","gmail","browser","web_search","cloud","github"}
def status():
    online=runtime.online(force=True)
    return "ONLINE: Gemini and connected cloud services can be used." if online else "OFFLINE: local notes, PC status, and approved local file actions remain available. Gemini, Gmail, web search, and cloud actions are unavailable."
def can_run(kind): return runtime.online() or str(kind).lower() not in ONLINE_ONLY
def queue(title,kind,payload=""):
    if kind in ONLINE_ONLY and runtime.online(): return "Internet is available; run this task now instead of queueing."
    database.notification("queued_task","Queued for reconnect",f"{title} ({kind})",f"queued:{kind}:{title}")
    database.audit("offline_queue",f"{kind}: {title}","queued")
    return f"Queued as eligible work only. It has NOT been executed. Reconnect before running {kind}."
