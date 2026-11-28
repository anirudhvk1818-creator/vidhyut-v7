"""Voice output: Indian-accent English + proper Hindi (Devanagari) through edge-tts. Hinglish replies are
converted to Devanagari first so the Hindi neural voice pronounces them correctly."""
import asyncio
import re
import threading
import uuid

import edge_tts
from PyQt6.QtCore import QObject, QUrl, pyqtSignal
from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer

from core import config
from core.events import bus

DEVA = re.compile(r"[\u0900-\u097F]")
HI_WORDS = frozenset("""hai hain hoon hu ho tha thi the kar kro karo karna kya kyu kyun aap tum main mai mujhe mera meri
mere aapka aapke apna apni nahi nahin haan ji bhai accha achha theek thik sab kuch abhi phir lekin aur ya se ko ka ki ke
me mein par pe liye wala wali bhej bhejo diya kiya gaya gayi raha rahi rahe hoga hogi sakta sakte sakti chahiye dekho
bolo batao bata abhi mat toh to bhi jaldi kaam mail email video download kar diye gaye""".split())

CONVERT = ("Rewrite the text below so a Hindi text-to-speech voice can read it aloud naturally. Write every Hindi word "
           "in Devanagari script; keep English words, names and brands (Gmail, YouTube, email, Instagram) in Latin "
           "letters. No emojis, no markdown. Output ONLY the rewritten text.\n\nTEXT:\n")


def looks_hinglish(t: str) -> bool:
    words = re.findall(r"[a-z]+", t.lower())
    if not words:
        return False
    hits = sum(1 for w in words if w in HI_WORDS)
    return hits >= 2 and hits / len(words) >= 0.18


def clean_for_speech(t: str) -> str:
    t = re.sub(r"```.*?```", " ", t, flags=re.S)
    t = re.sub(r"https?://\S+", "", t)
    t = re.sub(r"[\U00010000-\U0010ffff]|[⚠✔✖•›▌]", "", t)
    t = re.sub(r"[*_#`>|]", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    if len(t) > 650:
        cut = t[:650]
        i = max(cut.rfind(". "), cut.rfind("? "), cut.rfind("! "), cut.rfind("।"))
        t = cut[: i + 1] if i > 200 else cut
    return t


class Speaker(QObject):
    speaking_changed = pyqtSignal(bool)
    _ready = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.player = QMediaPlayer()
        self.audio = QAudioOutput()
        self.player.setAudioOutput(self.audio)
        self.player.playbackStateChanged.connect(
            lambda s: self.speaking_changed.emit(s == QMediaPlayer.PlaybackState.PlayingState))
        self._ready.connect(self._play)
        self.muted = bool(config.get("muted"))
        self._gen = 0
        for f in config.TEMP_DIR.glob("tts_*.mp3"):
            try:
                f.unlink()
            except Exception:
                pass

    def speak(self, text: str, force: bool = False):
        text = clean_for_speech(text)
        if (self.muted and not force) or not text:
            return
        self._gen += 1
        threading.Thread(target=self._synth, args=(text, self._gen, force), daemon=True).start()

    def _synth(self, text, gen, force):
        try:
            voice, rate = config.get("voice"), "+4%"
            if DEVA.search(text):
                voice, rate = config.get("hindi_voice"), "+0%"
            elif looks_hinglish(text):
                try:
                    from core.gemini_engine import engine
                    conv = clean_for_speech(engine.quick_text(CONVERT + text))
                    if DEVA.search(conv):
                        text, voice, rate = conv, config.get("hindi_voice"), "+0%"
                except Exception:
                    pass                      # fall back to Indian-English voice reading the Roman text
            if gen != self._gen:
                return
            path = config.TEMP_DIR / f"tts_{uuid.uuid4().hex}.mp3"
            asyncio.run(edge_tts.Communicate(text, voice, rate=rate).save(str(path)))
            if gen == self._gen and (force or not self.muted):
                self._ready.emit(str(path))
        except Exception as e:  # noqa
            bus.status.emit(f"Voice error (internet needed for TTS): {e}")

    def _play(self, path):
        self.player.setSource(QUrl.fromLocalFile(path))
        self.player.play()

    def stop(self):
        self._gen += 1
        self.player.stop()

    def set_muted(self, m: bool):
        self.muted = m
        config.set_many(muted=m)
        if m:
            self.stop()
