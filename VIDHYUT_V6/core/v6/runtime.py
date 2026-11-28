"""Shared runtime state, network mode and cooperative emergency stop."""
import socket, threading, time
from core.v6 import database
_lock=threading.RLock()
_stop=threading.Event()
_mode="unknown"
def emergency_stop():
    _stop.set(); database.audit("emergency_stop","User requested stop","stop flag set")
    return "Emergency stop is active. New V6 automation tasks are blocked until resumed."
def resume():
    _stop.clear(); database.audit("resume","User resumed automation","active")
    return "V6 automation resumed."
def stopped(): return _stop.is_set()
def check_stop():
    if stopped(): raise RuntimeError("Emergency stop is active; operation cancelled.")
def online(force=False):
    global _mode
    if force or _mode=="unknown":
        try:
            s=socket.create_connection(("1.1.1.1",53),timeout=1.5); s.close(); _mode="online"
        except OSError: _mode="offline"
    return _mode=="online"
def mode(): online(); return _mode
def set_mode(value):
    global _mode
    _mode=value
    database.audit("connectivity_mode",value,"updated")
