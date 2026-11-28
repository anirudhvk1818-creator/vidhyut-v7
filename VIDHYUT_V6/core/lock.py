"""Password lock for the ACCOUNTS, MEMORY and SETTINGS tabs.

Only a salted PBKDF2-SHA256 hash is stored (settings.json) - never the password itself.
A session unlock lasts `lock_minutes` minutes after the last time a protected tab was used.
"""
import hashlib
import hmac
import os
import time

from core import config

ITER = 200_000
MIN_LEN = 4
_unlocked_at = 0.0          # monotonic time of the last unlock / use of a protected tab (0 = locked)


def _hash(password: str, salt: bytes) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITER).hex()


def is_set() -> bool:
    return bool(config.get("lock_hash")) and bool(config.get("lock_salt"))


def set_password(password: str):
    salt = os.urandom(16)
    config.set_many(lock_salt=salt.hex(), lock_hash=_hash(password, salt))
    touch()


def verify(password: str) -> bool:
    if not is_set():
        return True
    try:
        salt = bytes.fromhex(config.get("lock_salt"))
    except ValueError:
        return False
    ok = hmac.compare_digest(_hash(password, salt), config.get("lock_hash"))
    if ok:
        touch()
    return ok


def remove_password():
    config.set_many(lock_salt="", lock_hash="")
    lock_now()


def minutes() -> int:
    try:
        return max(1, int(config.get("lock_minutes")))
    except (TypeError, ValueError):
        return 5


def set_minutes(m: int):
    config.set_many(lock_minutes=max(1, min(240, int(m))))


def touch():
    global _unlocked_at
    _unlocked_at = time.monotonic()


def lock_now():
    global _unlocked_at
    _unlocked_at = 0.0


def is_unlocked() -> bool:
    return bool(_unlocked_at) and (time.monotonic() - _unlocked_at) < minutes() * 60
