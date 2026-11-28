"""Microphone -> text. Uses Qt's built-in audio (no extra install) and Gemini for Hindi/Hinglish/English transcription.

Click mic -> speak -> it stops by itself when you go quiet (or click again / Ctrl+M to stop early).
"""
import io
import math
import threading
import time
import wave
from array import array

from PyQt6.QtCore import QObject, QTimer, pyqtSignal
from PyQt6.QtMultimedia import QAudioFormat, QAudioSource, QMediaDevices

from core import config

PROMPT = ("Transcribe the speech in this audio exactly. The speaker uses Hindi, English or a mix (Hinglish). "
          "Write Hindi words in Roman letters (Hinglish) the way a person would type them in a chat; keep English "
          "words as they are. Output ONLY the transcript, with no quotes or explanation. "
          "If there is no clear speech, output nothing.")


class VoiceInput(QObject):
    state_changed = pyqtSignal(str)      # idle | listening | transcribing
    level = pyqtSignal(float)            # 0..1 loudness for the mic button
    heard = pyqtSignal(str)              # final text
    failed = pyqtSignal(str)             # human readable problem
    _done = pyqtSignal(str, str)         # text, error (from worker thread)

    MAX_SEC, NO_SPEECH_SEC, SILENCE_SEC = 30.0, 8.0, 1.4

    def __init__(self, parent=None):
        super().__init__(parent)
        self.src = None
        self.io = None
        self.state = "idle"
        self._done.connect(self._on_done)
        self._set_format(16000, 1, "i16")
        self._reset()

    @property
    def listening(self):
        return self.state == "listening"

    # ------------------------------------------------------------ setup
    def _set_format(self, rate, channels, kind):
        self.rate, self.ch, self.kind = rate, channels, kind

    def _reset(self):
        self.buf = bytearray()
        self.t = 0.0                      # seconds of audio received
        self.noise = 0.0
        self.threshold = 600.0
        self.speech = False
        self.last_voice = 0.0

    def _pick_format(self, dev):
        F = QAudioFormat.SampleFormat
        for rate, ch in ((16000, 1), (48000, 1), (44100, 1), (16000, 2), (48000, 2), (44100, 2)):
            fmt = QAudioFormat()
            fmt.setSampleRate(rate)
            fmt.setChannelCount(ch)
            fmt.setSampleFormat(F.Int16)
            if dev.isFormatSupported(fmt):
                self._set_format(rate, ch, "i16")
                return fmt
        fmt = dev.preferredFormat()
        kind = {F.Int16: "i16", F.Float: "f32", F.Int32: "i32", F.UInt8: "u8"}.get(fmt.sampleFormat(), "i16")
        self._set_format(fmt.sampleRate(), fmt.channelCount(), kind)
        return fmt

    # ------------------------------------------------------------ control
    def start(self):
        if self.state != "idle":
            return
        dev = QMediaDevices.defaultAudioInput()
        if dev.isNull():
            self.failed.emit("No microphone detected. Voice input is optional; type commands normally. "
                             "Connect a USB/Bluetooth mic later to enable speech input.")
            return
        try:
            fmt = self._pick_format(dev)
            self._reset()
            self.src = QAudioSource(dev, fmt, self)
            self.io = self.src.start()
            if self.io is None:
                raise RuntimeError("audio device could not start")
            self.io.readyRead.connect(self._on_ready)
        except Exception as exc:  # noqa
            self._release()
            self.failed.emit(f"Mic start nahi hua: {exc}")
            return
        self._set_state("listening")

    def stop(self):
        if self.state == "listening":
            self._finish()

    def _release(self):
        try:
            if self.src:
                self.src.stop()
        except Exception:
            pass
        self.src = self.io = None

    def _set_state(self, s):
        self.state = s
        self.state_changed.emit(s)

    # ------------------------------------------------------------ audio
    def _on_ready(self):
        if self.io is not None:
            self._feed(bytes(self.io.readAll()))

    def _to_int16(self, data: bytes) -> array:
        if self.kind == "f32":
            n = len(data) // 4
            src = array("f")
            src.frombytes(data[:n * 4])
            return array("h", (max(-32768, min(32767, int(v * 32767))) for v in src))
        if self.kind == "i32":
            n = len(data) // 4
            src = array("i")
            src.frombytes(data[:n * 4])
            return array("h", (v >> 16 for v in src))
        if self.kind == "u8":
            return array("h", ((v - 128) << 8 for v in data))
        out = array("h")
        out.frombytes(data[:len(data) // 2 * 2])
        return out

    def _feed(self, data: bytes):
        if not data or self.state != "listening":
            return
        s16 = self._to_int16(data)
        if not len(s16):
            return
        self.buf += s16.tobytes()
        dt = len(s16) / (self.rate * self.ch)
        self.t += dt
        rms = math.sqrt(sum(v * v for v in s16) / len(s16))
        self.level.emit(min(1.0, rms / 6000.0))
        if self.t <= 0.5:                                   # calibrate on room noise
            self.noise = max(self.noise, rms)
            self.threshold = max(500.0, self.noise * 2.5)
        elif rms > self.threshold:
            self.speech, self.last_voice = True, self.t
        if self.speech and self.t - self.last_voice > self.SILENCE_SEC:
            self._finish()
        elif not self.speech and self.t > self.NO_SPEECH_SEC:
            self._finish()
        elif self.t > self.MAX_SEC:
            self._finish()

    def _finish(self):
        had_speech = self.speech and self.t > 0.4
        pcm = bytes(self.buf)
        self._release()
        if not had_speech:
            self._set_state("idle")
            self.failed.emit("Kuch sunai nahi diya 🎤 — mic ke paas thoda zor se bolo.")
            return
        bio = io.BytesIO()
        with wave.open(bio, "wb") as w:
            w.setnchannels(self.ch)
            w.setsampwidth(2)
            w.setframerate(self.rate)
            w.writeframes(pcm)
        self._set_state("transcribing")
        self._start_transcribe(bio.getvalue())

    # ------------------------------------------------------------ transcription
    def _start_transcribe(self, wav: bytes):
        threading.Thread(target=self._transcribe, args=(wav,), daemon=True).start()

    def _transcribe(self, wav: bytes):
        try:
            from google.genai import types
            from core.gemini_engine import engine
            model, tried, err = config.get("model"), {config.get("model")}, ""
            for attempt in range(3):
                try:
                    r = engine.client().models.generate_content(
                        model=model,
                        contents=[types.Part.from_bytes(data=wav, mime_type="audio/wav"), PROMPT])
                    self._done.emit((r.text or "").strip().strip('"').strip(), "")
                    return
                except Exception as exc:  # noqa
                    err = str(exc)
                    low = err.lower()
                    if "api key" in low or "api_key" in low:
                        break
                    time.sleep(1.5)
                    alt = engine._pick_alternative(tried, prefer_lite=True)
                    if alt:
                        tried.add(alt)
                        model = alt
            self._done.emit("", err or "unknown error")
        except Exception as exc:  # noqa
            self._done.emit("", str(exc))

    def _on_done(self, text, err):
        self._set_state("idle")
        if err:
            self.failed.emit(f"Voice samajh nahi aaya (Gemini error): {err[:160]}")
            return
        if text.lower() in ("", "empty", "[silence]", "(silence)", "no speech"):
            self.failed.emit("Kuch clear sunai nahi diya, ek baar phir bolo 🎤")
            return
        self.heard.emit(text)
