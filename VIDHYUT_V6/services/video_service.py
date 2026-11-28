"""Download videos / audio from supported sites with yt-dlp."""
import shutil
from core import config
from core.approvals import DENIED, request_approval
from core.events import bus
from core.tooling import safe_once


class _Quiet:
    def debug(self, m): pass
    def info(self, m): pass
    def warning(self, m): pass
    def error(self, m): pass


def _ffmpeg():
    """Prefer imageio's bundled FFmpeg, then a system FFmpeg installation."""
    try:
        import imageio_ffmpeg
        path = imageio_ffmpeg.get_ffmpeg_exe()
        if path:
            return path
    except Exception:
        pass
    return shutil.which("ffmpeg")


@safe_once
def download_video(url: str, quality: str = "best", audio_only: bool = False) -> str:
    """Download a video with audio (or audio-only) using yt-dlp."""
    import yt_dlp
    out_dir = config.DOWNLOADS_DIR / "VIDHYUT"
    out_dir.mkdir(parents=True, exist_ok=True)
    r = request_approval("DOWNLOAD VIDEO",
                         {"URL": url, "Save to": str(out_dir), "Quality (best / 1080 / 720 / 480)": quality,
                          "Audio only (yes / no)": "yes" if audio_only else "no"},
                         editable=["URL", "Quality (best / 1080 / 720 / 480)", "Audio only (yes / no)"],
                         note="Download only videos you own or have permission to save.")
    if r is None:
        return DENIED
    url = r["URL"].strip()
    q = r["Quality (best / 1080 / 720 / 480)"].strip().lower()
    audio = r["Audio only (yes / no)"].strip().lower().startswith("y")
    ff = _ffmpeg()

    # Separate high-quality video/audio streams MUST be merged by FFmpeg.
    # Without FFmpeg, request a single muxed format so the saved video never becomes silent.
    if audio:
        if not ff:
            return "ERROR: MP3 conversion needs FFmpeg. Install FFmpeg or add it to PATH, then retry."
        fmt = "bestaudio/best"
    elif ff:
        if q.isdigit():
            fmt = f"bestvideo*[height<={q}]+bestaudio/best[height<={q}]/best"
        else:
            fmt = "bestvideo*+bestaudio/best"
    else:
        if q.isdigit():
            fmt = f"best[height<={q}][vcodec!=none][acodec!=none]/best[vcodec!=none][acodec!=none]"
        else:
            fmt = "best[vcodec!=none][acodec!=none]/best"

    def hook(d):
        if d.get("status") == "downloading":
            bus.status.emit(f"⬇ Downloading {d.get('_percent_str', '').strip()}  {d.get('_speed_str', '').strip()}")
        elif d.get("status") == "finished":
            bus.status.emit("Processing video and merging audio …")

    opts = {"outtmpl": str(out_dir / "%(title).80B [%(id)s].%(ext)s"), "format": fmt,
            "noplaylist": True, "quiet": True, "no_warnings": True, "logger": _Quiet(),
            "progress_hooks": [hook], "windowsfilenames": True, "retries": 5,
            "continuedl": True, "overwrites": False}
    if ff:
        opts["ffmpeg_location"] = ff
        if not audio:
            opts["merge_output_format"] = "mp4"
    cookies = config.DATA_DIR / "cookies.txt"
    if cookies.exists():
        opts["cookiefile"] = str(cookies)
    if audio:
        opts["postprocessors"] = [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"}]

    try:
        with yt_dlp.YoutubeDL(opts) as y:
            info = y.extract_info(url, download=True)
            # yt-dlp's final filename accounts for post-processing/merging where available.
            path = y.prepare_filename(info)
            if audio and path:
                import os
                base, _ = os.path.splitext(path)
                if os.path.exists(base + ".mp3"):
                    path = base + ".mp3"
            elif ff and path and not __import__("os").path.exists(path):
                # Merged output is commonly MP4 even when the source extension differs.
                base = __import__("os").path.splitext(path)[0]
                if __import__("os").path.exists(base + ".mp4"):
                    path = base + ".mp4"
        return f"Downloaded with audio: {path}"
    except Exception as e:  # noqa
        msg = str(e)
        low = msg.lower()
        if any(k in low for k in ("login required", "log in", "sign in", "use --cookies", "cookies", "private video",
                                  "confirm your age", "age-restricted", "members-only", "rate-limit")):
            return ("ERROR: this video needs a login. Export your browser cookies to a cookies.txt file "
                    f"and put it at {cookies}, then try again.")
        if "ffmpeg" in low or "merg" in low:
            return f"ERROR: video/audio merging failed. Check FFmpeg installation. Details: {msg[:180]}"
        return f"ERROR: could not download ({msg[:250]}). If it keeps failing, update yt-dlp: pip install -U yt-dlp"
