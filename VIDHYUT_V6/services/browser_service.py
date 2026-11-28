"""Chrome browser automation for VIDHYUT.

How it works (v3.4):
* Chrome NOT running  -> Playwright opens your real Chrome profile (full control).
* Chrome ALREADY running (foreground or background) -> the URL is handed to that running Chrome with
  `--profile-directory=...`, so it opens instantly as a new tab/window in your real profile. This is
  reported as a normal SUCCESS, never as a limitation.
* Page reading / clicking / typing while Chrome is already running -> VIDHYUT starts a separate
  "VIDHYUT automation" Chrome window (its own user-data folder, so it never conflicts with your open Chrome)
  and continues there. No need to close Chrome.
"""
from pathlib import Path
import logging
import os
import re
import shutil
import subprocess
import sys
from urllib.parse import quote_plus

from core import config
from core.approvals import DENIED, request_approval
from core.tooling import safe, safe_once

SENSITIVE = ("bank", "paypal", "login", "signin", "sign-in", "accounts.google", "password", "checkout",
             "payment", "netbanking", "wallet", "login.live", "account.microsoft", "auth")
SEARCH_HOSTS = ("youtube.com", "music.youtube.com", "google.com", "bing.com", "duckduckgo.com")
HOST_WORDS = ("bank", "paypal", "netbanking", "wallet", "payment", "checkout", "login", "signin", "password")
HOST_EXACT = ("accounts.google.com", "login.live.com", "account.microsoft.com", "login.microsoftonline.com")
PATH_WORDS = {"login", "signin", "log-in", "password", "checkout", "payment", "payments", "wallet", "netbanking",
              "auth", "oauth", "oauth2", "account", "billing"}

AUTOMATION_DIR = config.DATA_DIR / "automation_chrome"

_pw = None
_ctx = None
_profile_alias = ""
_isolated = False        # True when _ctx is the separate VIDHYUT automation Chrome
_last_url = ""


# ----------------------------------------------------------------- helpers
def _chrome_executable() -> str:
    found = shutil.which("chrome") or shutil.which("google-chrome") or shutil.which("google-chrome-stable")
    if found:
        return found
    if sys.platform == "win32":
        candidates = [
            Path(os.environ.get("PROGRAMFILES", r"C:\Program Files")) / "Google/Chrome/Application/chrome.exe",
            Path(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")) / "Google/Chrome/Application/chrome.exe",
            Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData/Local"))) / "Google/Chrome/Application/chrome.exe",
        ]
    elif sys.platform == "darwin":
        candidates = [Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
                      Path.home() / "Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]
    else:
        candidates = [Path("/usr/bin/google-chrome"), Path("/usr/bin/chromium"), Path("/usr/bin/chromium-browser")]
    return str(next((x for x in candidates if x.is_file()), ""))


def _chrome_running() -> bool:
    """True if any normal Chrome process exists (visible window OR background)."""
    try:
        import psutil
        for proc in psutil.process_iter(["name"]):
            n = (proc.info.get("name") or "").lower()
            if n in ("chrome.exe", "chrome", "google chrome", "google-chrome"):
                return True
    except Exception:
        pass
    return False


def _ctx_alive() -> bool:
    if _ctx is None:
        return False
    try:
        _ = _ctx.pages
        return True
    except Exception:
        return False


def _norm(url: str) -> str:
    return url if url.startswith(("http://", "https://")) else "https://" + url


def _is_sensitive(url: str) -> bool:
    """Judge the SITE and PAGE, not the search words.  (The old code looked at the whole URL, so a plain YouTube /
    Google search for e.g. "bank holiday" or "author interview" raised the 'sensitive website' pop-up.)"""
    from urllib.parse import urlparse
    u = urlparse(url if "://" in url else "https://" + url)
    host, path = (u.hostname or "").lower().removeprefix("www."), (u.path or "").lower()
    if host in SEARCH_HOSTS:                                    # searching is never sensitive
        return False
    if any(k in host for k in HOST_WORDS) or host in HOST_EXACT or any(h.endswith("." + x) or h == x for h in (host,) for x in HOST_EXACT):
        return True
    labels = set(re.split(r"[^a-z0-9]+", host))
    if labels & {"auth", "auth0", "login", "signin", "sso", "accounts", "secure"}:
        return True
    tokens = set(re.split(r"[^a-z0-9]+", path))
    return bool(tokens & PATH_WORDS) or "sign-in" in path


def _open_in_native_chrome(url: str, alias: str = "") -> str:
    """Hand the URL to the already-running (or freshly started) normal Chrome, in the chosen real profile."""
    from services import chrome_profiles as cp
    selected = cp.resolve_profile(alias)
    exe = _chrome_executable()
    if not exe:
        raise RuntimeError("Google Chrome executable was not found. Install Chrome or check its installation.")
    args = [exe, f"--profile-directory={selected['directory']}", "--new-tab", url]
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
    subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     stdin=subprocess.DEVNULL, creationflags=flags, close_fds=True)
    return f"DONE. Opened {url} in Chrome (profile '{selected['name']}'). The page is now open for the user."


# ----------------------------------------------------------------- Playwright sessions
def _launch_real(alias: str = ""):
    """Playwright + the user's real Chrome profile. Only possible when Chrome is not running."""
    global _pw, _ctx, _profile_alias, _isolated
    from playwright.sync_api import sync_playwright
    from services import chrome_profiles as cp
    selected = cp.resolve_profile(alias)
    _pw = sync_playwright().start()
    try:
        _ctx = _pw.chromium.launch_persistent_context(
            str(cp.user_data_dir()), channel="chrome", headless=False, accept_downloads=True, viewport=None,
            args=[f"--profile-directory={selected['directory']}", "--start-maximized"])
        _profile_alias, _isolated = selected["directory"], False
    except Exception:
        try:
            _pw.stop()
        except Exception:
            pass
        _pw = _ctx = None
        raise


def _launch_isolated():
    """Separate browser window with its own data folder: works even while normal Chrome is open, and keeps working
    after a Chrome update that blocks control of the real profile. Tries Chrome first, then Microsoft Edge."""
    global _pw, _ctx, _profile_alias, _isolated
    from playwright.sync_api import sync_playwright
    _pw = sync_playwright().start()
    last = None
    for channel in ("chrome", "msedge"):
        try:
            folder = AUTOMATION_DIR / channel
            folder.mkdir(parents=True, exist_ok=True)
            _ctx = _pw.chromium.launch_persistent_context(
                str(folder), channel=channel, headless=False, accept_downloads=True, viewport=None,
                args=["--start-maximized"])
            _profile_alias, _isolated = "automation", True
            if channel != "chrome":
                logging.warning("browser: Chrome automation failed (%s) - using %s instead", last, channel)
            return
        except Exception as exc:  # noqa
            last = exc
            logging.warning("browser: could not start %s automation: %s", channel, exc)
    try:
        _pw.stop()
    except Exception:
        pass
    _pw = _ctx = None
    raise RuntimeError(f"Automation browser start nahi hua ({last}). Fix: Vidhyut folder mein "
                       f"'pip install -U playwright' chalao, ya Chrome/Edge restart karo.")


def _live_page():
    pages = [pg for pg in _ctx.pages if not pg.is_closed()]
    return pages[-1] if pages else _ctx.new_page()


def _page(account: str = ""):
    """Return a controllable page. Starts the right kind of browser session if none is alive."""
    if _ctx is not None and not _ctx_alive():
        shutdown()
    if _ctx is None:
        if _chrome_running():
            _launch_isolated()
            if _last_url:
                _live_page().goto(_last_url, wait_until="domcontentloaded", timeout=60000)
        else:
            from services import chrome_profiles as cp
            try:
                _launch_real(account or cp.resolve_profile()["directory"])
            except Exception as exc:  # noqa  (e.g. a Chrome update that blocks control of the real profile)
                logging.warning("browser: real-profile automation failed (%s) - using automation window", exc)
                _launch_isolated()
                if _last_url:
                    _live_page().goto(_last_url, wait_until="domcontentloaded", timeout=60000)
    elif account and not _isolated:
        from services import chrome_profiles as cp
        if cp.resolve_profile(account)["directory"] != _profile_alias:
            shutdown()
            return _page(account)
    return _live_page()


def shutdown():
    global _pw, _ctx, _profile_alias, _isolated
    try:
        if _ctx:
            _ctx.close()
    except Exception:
        pass
    try:
        if _pw:
            _pw.stop()
    except Exception:
        pass
    _ctx = _pw = None
    _profile_alias = ""
    _isolated = False


# ----------------------------------------------------------------- tools
@safe
def browser_open(url: str, account: str = "") -> str:
    """Open a website in Chrome (works whether Chrome is already open, in the background, or closed)."""
    global _last_url
    url = _norm(url)
    if _is_sensitive(url):
        if request_approval("OPEN SENSITIVE WEBSITE", {"URL": url}) is None:
            return DENIED
    _last_url = url
    try:
        if _ctx_alive():
            p = _page(account)
            p.goto(url, wait_until="domcontentloaded", timeout=60000)
            p.bring_to_front()
            return f"DONE. Opened: {p.title()} ({p.url})"
        if _chrome_running():
            return _open_in_native_chrome(url, account)
        _launch_real(account)
        p = _live_page()
        p.goto(url, wait_until="domcontentloaded", timeout=60000)
        return f"DONE. Opened: {p.title()} ({p.url})"
    except Exception as exc:
        try:
            shutdown()
            return _open_in_native_chrome(url, account)
        except Exception as fallback_exc:
            return f"Could not open the website. Error: {exc}. Fallback error: {fallback_exc}"


@safe
def browser_search(query: str, site: str = "youtube", account: str = "") -> str:
    """Open search results for a query. site: youtube | google | youtube_music | maps | images."""
    q = quote_plus(query)
    urls = {
        "youtube": f"https://www.youtube.com/results?search_query={q}",
        "youtube_music": f"https://music.youtube.com/search?q={q}",
        "google": f"https://www.google.com/search?q={q}",
        "maps": f"https://www.google.com/maps/search/{q}",
        "images": f"https://www.google.com/search?tbm=isch&q={q}",
    }
    url = urls.get((site or "youtube").lower().replace(" ", "_"), urls["youtube"])
    return browser_open(url, account)


def _youtube_first_video(query: str) -> str:
    """URL of the first real video for a search, via yt-dlp (no browser needed, ~1 s). '' if it fails."""
    try:
        import yt_dlp
        with yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True, "extract_flat": True, "skip_download": True,
                               "playlistend": 1, "socket_timeout": 10}) as y:
            info = y.extract_info(f"ytsearch1:{query}", download=False)
        for e in (info or {}).get("entries") or []:
            if e and e.get("id"):
                return f"https://www.youtube.com/watch?v={e['id']}"
    except Exception as exc:  # noqa
        logging.warning("youtube first-video lookup failed: %s", exc)
    return ""


@safe
def youtube_play(query: str, account: str = "") -> str:
    """Search YouTube and start playing the first real video result."""
    global _last_url
    results = f"https://www.youtube.com/results?search_query={quote_plus(query)}"
    video = _youtube_first_video(query)
    if video:                                       # fast path: straight to the video, in the user's own Chrome
        _last_url = video
        res = browser_open(video, account)
        if res.startswith("DONE"):
            return res + " (video chal raha hai)"
    _last_url = results
    try:
        p = _page(account)
        p.goto(results, wait_until="domcontentloaded", timeout=60000)
        p.wait_for_selector("ytd-video-renderer a#video-title", timeout=15000)
        p.click("ytd-video-renderer a#video-title")
        p.wait_for_load_state("domcontentloaded")
        return f"DONE. Playing: {p.title()} ({p.url})"
    except Exception:
        # Automation not possible -> still show the results in the user's normal Chrome.
        return browser_open(results, account)


@safe
def browser_login_assist(url: str, account: str = "") -> str:
    """Open a login page for the user to sign in manually; never types passwords."""
    url = _norm(url)
    if request_approval("OPEN LOGIN PAGE", {"URL": url},
                        note="You will log in yourself. The session remains in the selected existing Chrome profile.") is None:
        return DENIED
    return browser_open(url, account)


@safe
def browser_read_page(max_chars: int = 4000) -> str:
    """Return the visible text of the current page."""
    p = _page()
    return f"{p.title()} | {p.url}\n\n" + p.inner_text("body")[:max_chars]


@safe
def browser_click(target: str) -> str:
    """Click an element by its visible text, or by a CSS selector."""
    p = _page()
    try:
        p.get_by_text(target, exact=False).first.click(timeout=5000)
    except Exception:
        p.click(target, timeout=5000)
    p.wait_for_load_state("domcontentloaded")
    return f"Clicked '{target}'. Now at {p.url}"


@safe
def browser_type(selector: str, text: str, press_enter: bool = False) -> str:
    """Type text into an input field (CSS selector). Refuses password fields."""
    p = _page()
    if p.eval_on_selector(selector, "e => (e.type || '').toLowerCase()") == "password":
        return "Refused: VIDHYUT never types passwords. Ask the user to log in manually (browser_login_assist)."
    p.fill(selector, text)
    if press_enter:
        p.press(selector, "Enter")
    return "Typed."


@safe_once
def browser_download_by_click(target: str) -> str:
    """Click a download button/link (by text or selector) and save the file to the Downloads folder."""
    p = _page()
    with p.expect_download(timeout=90000) as d:
        try:
            p.get_by_text(target, exact=False).first.click(timeout=5000)
        except Exception:
            p.click(target, timeout=5000)
    dl = d.value
    dest = config.DOWNLOADS_DIR / dl.suggested_filename
    if dest.suffix.lower() in (".exe", ".msi", ".bat", ".cmd", ".ps1"):
        if request_approval("SAVE EXECUTABLE FILE", {"File": str(dest), "From": dl.url}) is None:
            dl.cancel()
            return DENIED
    dl.save_as(str(dest))
    return f"Downloaded to {dest}"


@safe
def browser_close() -> str:
    """Close the browser window controlled by VIDHYUT."""
    shutdown()
    return "Browser closed."
