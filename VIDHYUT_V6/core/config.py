"""Settings + secrets. Everything lives in %APPDATA%\\VIDHYUT (same for .py and .exe)."""
import json
import os
import ctypes
from pathlib import Path

APP_NAME = "VIDHYUT"


def _data_dir() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA", str(Path.home()))) / APP_NAME
    else:
        base = Path.home() / ".vidhyut"
    base.mkdir(parents=True, exist_ok=True)
    return base


DATA_DIR = _data_dir()
TOKENS_DIR = DATA_DIR / "tokens"
TEMP_DIR = DATA_DIR / "temp"
PROFILE_DIR = DATA_DIR / "browser_profile"
for _d in (TOKENS_DIR, TEMP_DIR, PROFILE_DIR):
    _d.mkdir(parents=True, exist_ok=True)

CREDENTIALS_FILE = DATA_DIR / "credentials.json"   # Google OAuth client file
ACCOUNTS_FILE = DATA_DIR / "accounts.json"
SETTINGS_FILE = DATA_DIR / "settings.json"
SECRETS_FALLBACK = DATA_DIR / "secrets.json"       # only used if Windows keyring fails
OUTLOOK_CACHE = DATA_DIR / "outlook_cache.bin"
DOWNLOADS_DIR = Path.home() / "Downloads"

DEFAULTS = {
    "model": "gemini-3.8-flash",
    "voice": "en-IN-PrabhatNeural",       # English with Indian accent
    "hindi_voice": "hi-IN-MadhurNeural",  # used for Hindi / Hinglish
    "reply_style": "hinglish",            # hinglish | hindi | english
    "sarcastic_mode": False,               # optional playful/sarcastic replies
    "chrome_profile_directory": "Default",
    "image_model": "",
    "cloudflare_image_model": "@cf/black-forest-labs/flux-1-schnell",
    "muted": False,
    "user_name": "Boss",
    "timezone": "Asia/Kolkata",
    "outlook_client_id": "",
    "ig_user_id": "",
    "lock_hash": "",                       # password lock for ACCOUNTS / MEMORY / SETTINGS (salted PBKDF2 hash)
    "lock_salt": "",
    "lock_minutes": 5,                     # auto-lock after this many minutes
    # ---- v4.2: reply personality + chat look (all editable in SETTINGS)
    "persona_prompt": "",                  # free text, e.g. "sarcastic aur taunts se bhara reply do"
    "chat_font_family": "Consolas",
    "chat_font_size": 17,                  # px
    "chat_text_color": "",                 # "" = default HUD colour
    "chat_bold": False,
    "chat_italic": False,
    "coding_workspace": "",
    "github_user": "",                     # filled automatically after the token is verified
    "home_assistant_url": "",
    # ---- v5: Dev Agent (all switchable in the DEV AGENT tab)
    "dev_auto_fix": True,                  # fix detected errors in the workspace without asking (backup + rollback always on)
    "dev_auto_tests": True,                # run tests automatically after every change
    "dev_git": True,                       # local git commits of every successful change (never pushes)
}

_cache = None


def _load():
    global _cache
    if _cache is None:
        _cache = dict(DEFAULTS)
        try:
            _cache.update(json.loads(SETTINGS_FILE.read_text(encoding="utf-8")))
        except Exception:
            pass
        if _cache.get("voice") == "en-GB-RyanNeural":     # old default -> Indian accent
            _cache["voice"] = "en-IN-PrabhatNeural"
    return _cache


def get(key):
    return _load().get(key, DEFAULTS.get(key))


def set_many(**kw):
    _load().update(kw)
    SETTINGS_FILE.write_text(json.dumps(_load(), indent=2), encoding="utf-8")


# ---- secrets: OS credential vault first, encrypted per-user fallback on Windows ----
def _dpapi_transform(data: bytes, protect: bool) -> bytes:
    """Encrypt/decrypt bytes with Windows DPAPI, bound to the current Windows user."""
    if os.name != "nt":
        raise RuntimeError("Secure secret storage requires Windows DPAPI or an installed OS keyring.")
    class DATA_BLOB(ctypes.Structure):
        _fields_ = [("cbData", ctypes.c_ulong), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]

    raw = ctypes.create_string_buffer(data)
    in_blob = DATA_BLOB(len(data), ctypes.cast(raw, ctypes.POINTER(ctypes.c_ubyte)))
    out_blob = DATA_BLOB()
    from ctypes import wintypes
    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    if protect:
        fn = crypt.CryptProtectData
        fn.argtypes = [ctypes.POINTER(DATA_BLOB), wintypes.LPCWSTR, ctypes.c_void_p,
                       ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(DATA_BLOB)]
        fn.restype = wintypes.BOOL
        ok = fn(ctypes.byref(in_blob), "VIDHYUT secrets", None, None, None, 0, ctypes.byref(out_blob))
    else:
        fn = crypt.CryptUnprotectData
        fn.argtypes = [ctypes.POINTER(DATA_BLOB), ctypes.POINTER(wintypes.LPWSTR), ctypes.c_void_p,
                       ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(DATA_BLOB)]
        fn.restype = wintypes.BOOL
        ok = fn(ctypes.byref(in_blob), None, None, None, None, 0, ctypes.byref(out_blob))
    if not ok:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        kernel.LocalFree.argtypes = [ctypes.c_void_p]
        kernel.LocalFree.restype = ctypes.c_void_p
        kernel.LocalFree(ctypes.cast(out_blob.pbData, ctypes.c_void_p))


def _read_fallback_secrets() -> dict:
    if not SECRETS_FALLBACK.exists():
        return {}
    raw = SECRETS_FALLBACK.read_bytes()
    if raw.startswith(b"VIDHYUT-DPAPI-1:"):
        plain = _dpapi_transform(raw.split(b":", 1)[1], False)
        return json.loads(plain.decode("utf-8"))
    # Migrate the old plaintext fallback immediately; never continue writing plaintext.
    legacy = json.loads(raw.decode("utf-8"))
    if not isinstance(legacy, dict):
        raise ValueError("Invalid legacy secrets file.")
    _write_fallback_secrets(legacy)
    return legacy


def _write_fallback_secrets(data: dict):
    encrypted = _dpapi_transform(json.dumps(data).encode("utf-8"), True)
    tmp = SECRETS_FALLBACK.with_suffix(".json.tmp")
    tmp.write_bytes(b"VIDHYUT-DPAPI-1:" + encrypted)
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    tmp.replace(SECRETS_FALLBACK)


def _usable_keyring():
    try:
        import keyring
        backend = keyring.get_keyring()
        if getattr(backend, "priority", 0) > 0:
            return keyring
    except Exception:
        pass
    return None


def _migrate_legacy_secret_file():
    # On Windows, encrypt any pre-upgrade plaintext fallback file even when keyring works.
    try:
        _read_fallback_secrets()
    except Exception:
        pass


def get_secret(name: str) -> str:
    _migrate_legacy_secret_file()
    keyring = _usable_keyring()
    if keyring:
        try:
            value = keyring.get_password(APP_NAME, name)
            if value:
                return value
        except Exception:
            pass
    try:
        return str(_read_fallback_secrets().get(name, ""))
    except Exception:
        return ""


def set_secret(name: str, value: str):
    """Store secrets in an OS credential vault; fall back only to per-user Windows DPAPI."""
    _migrate_legacy_secret_file()
    keyring = _usable_keyring()
    if keyring:
        try:
            if value:
                keyring.set_password(APP_NAME, name, value)
            else:
                try:
                    keyring.delete_password(APP_NAME, name)
                except Exception:
                    pass
            return
        except Exception:
            pass
    data = _read_fallback_secrets()
    if value:
        data[name] = value
    else:
        data.pop(name, None)
    _write_fallback_secrets(data)
