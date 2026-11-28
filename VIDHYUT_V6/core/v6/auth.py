"""PIN fallback using PBKDF2. Face recognition is intentionally not claimed as available."""
import hashlib, hmac, os
from core import config
ITERATIONS=240_000
def pin_is_set(): return bool(config.get_secret("v6_pin_hash") and config.get_secret("v6_pin_salt"))
def set_pin(pin):
    pin=str(pin)
    if not pin.isdigit() or not 6<=len(pin)<=12: return False,"PIN must be 6-12 digits."
    salt=os.urandom(16); digest=hashlib.pbkdf2_hmac("sha256",pin.encode(),salt,ITERATIONS)
    try:
        config.set_secret("v6_pin_salt",salt.hex()); config.set_secret("v6_pin_hash",digest.hex())
    except Exception as exc:
        return False,"Secure OS secret storage is unavailable; PIN was not saved. Configure Windows Credential Manager/keyring first. ("+str(exc)+")"
    return True,"V6 PIN stored using PBKDF2; no plaintext PIN is saved."
def verify_pin(pin):
    if not pin_is_set(): return False
    try:
        salt=bytes.fromhex(config.get_secret("v6_pin_salt"))
        expected=bytes.fromhex(config.get_secret("v6_pin_hash"))
        actual=hashlib.pbkdf2_hmac("sha256",str(pin).encode(),salt,ITERATIONS)
        return hmac.compare_digest(actual,expected)
    except Exception:return False
def face_status():
    return "Face authentication is not enabled in this build. No face images are collected or stored. Use the V6 PIN or Windows sign-in; face alone must never authorize sensitive actions."
