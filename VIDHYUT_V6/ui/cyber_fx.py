"""Hacker-movie style animated widgets for VIDHYUT (matrix rain, glitch title, fake intrusion log, radar).

PURELY DECORATIVE: everything shown here is a visual effect. No network scanning or hacking happens.
"""
import math
import random
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer, QRectF
from core.paths import resource_path
from core.performance import CYBER_INTERVAL_MS
from PyQt6.QtGui import QPainter, QColor, QPen, QFont, QPixmap, QLinearGradient
from PyQt6.QtWidgets import QWidget

CYAN = (60, 225, 245)
GREEN = (40, 255, 140)
RED = (255, 60, 90)
AMBER = (255, 189, 82)
GLYPHS = "01ｱｲｳｴｵｶｷｸｹｺｻｼｽｾｿﾀﾁﾂﾃﾄ0123456789ABCDEF<>/\\|{}[]#$%&*=+"
PHRASES = [
    "INITIATING NEURAL BREACH PROTOCOL",
    "BYPASSING FIREWALL  ▸▸▸  [ 100% ]",
    "DECRYPTING DATA UPLINK  0xA7F3C9",
    "ROOT ACCESS GRANTED  //  WELCOME BOSS",
    "TRACE ROUTE SPOOFED  //  PROXY x7 ACTIVE",
    "INJECTING PAYLOAD  ▸▸▸  SUCCESS",
    "SCANNING 65535 PORTS ...  OPEN: 3",
    "AI CORE ONLINE  //  ALL SYSTEMS NOMINAL",
]
LOGS = [
    ("[ OK ]", GREEN, "handshake  node-{n}  established"),
    ("[ OK ]", GREEN, "packet stream  0x{h}  decrypted"),
    ("[WARN]", AMBER, "intrusion probe  port {p}  detected"),
    ("[ OK ]", GREEN, "firewall rule {n}  bypassed"),
    ("[ !! ]", RED, "ALERT  hostile signature  blocked"),
    ("[ OK ]", GREEN, "uplink  {n}.{n}.{n}.{n}  secure"),
    ("[INFO]", CYAN, "neural cache  {p} MB  synced"),
    ("[ OK ]", GREEN, "token 0x{h}  verified"),
]


def _c(rgb, a=255):
    return QColor(rgb[0], rgb[1], rgb[2], max(0, min(255, int(a))))


def _rand_hex(n=6):
    return "".join(random.choice("0123456789ABCDEF") for _ in range(n))


def _log_line():
    tag, col, text = random.choice(LOGS)
    text = text.format(n=random.randint(1, 254), h=_rand_hex(6), p=random.randint(20, 9999))
    return tag, col, text


class _Rain:
    """Falling glyph columns (shared by banner and strips)."""
    def __init__(self, font_px=12, color=CYAN):
        self.font_px = font_px
        self.color = color
        self.cols = []
        self.w = 0
        self.h = 0

    def resize(self, w, h):
        if (w, h) == (self.w, self.h):
            return
        self.w, self.h = w, h
        n = max(1, w // (self.font_px - 1))
        self.cols = [{"y": random.uniform(-h, 0), "v": random.uniform(0.35, 1.0),
                      "len": random.randint(6, 16), "ch": [random.choice(GLYPHS) for _ in range(24)]}
                     for _ in range(n)]

    def step(self):
        step_px = self.font_px
        for c in self.cols:
            c["y"] += c["v"] * step_px * 0.55
            if random.random() < 0.15:
                c["ch"][random.randrange(len(c["ch"]))] = random.choice(GLYPHS)
            if c["y"] - c["len"] * step_px > self.h:
                c["y"] = random.uniform(-self.h * 0.4, 0)
                c["v"] = random.uniform(0.35, 1.0)

    def paint(self, p, alpha=1.0):
        f = QFont("Consolas", max(6, self.font_px - 3))
        p.setFont(f)
        cw = self.font_px - 1
        for i, c in enumerate(self.cols):
            x = i * cw
            for k in range(c["len"]):
                y = c["y"] - k * self.font_px
                if y < -self.font_px or y > self.h + self.font_px:
                    continue
                fade = (1 - k / c["len"])
                if k == 0:
                    p.setPen(_c((220, 255, 255), 255 * alpha))
                else:
                    p.setPen(_c(self.color, 190 * fade * fade * alpha))
                p.drawText(int(x), int(y), c["ch"][k % len(c["ch"])])


def _corner_brackets(p, r, alpha, size=12):
    p.setPen(QPen(_c(CYAN, alpha), 2))
    x1, y1, x2, y2 = r.left(), r.top(), r.right(), r.bottom()
    for (x, y, dx, dy) in ((x1, y1, 1, 1), (x2, y1, -1, 1), (x1, y2, 1, -1), (x2, y2, -1, -1)):
        p.drawLine(int(x), int(y), int(x + dx * size), int(y))
        p.drawLine(int(x), int(y), int(x), int(y + dy * size))


def _glitch_text(p, x, y, text, font, glitch, main=(235, 252, 255)):
    p.setFont(font)
    dx = random.randint(2, 6) if glitch else 1
    p.setPen(_c(RED, 150))
    p.drawText(int(x - dx), int(y), text)
    p.setPen(_c(CYAN, 170))
    p.drawText(int(x + dx), int(y + (1 if glitch else 0)), text)
    p.setPen(_c(main, 255))
    p.drawText(int(x), int(y), text)


def _radar(p, cx, cy, radius, phase):
    p.setBrush(Qt.BrushStyle.NoBrush)
    for k, a in ((1.0, 120), (0.7, 100), (0.4, 90)):
        p.setPen(QPen(_c(CYAN, a), 1))
        p.drawEllipse(QRectF(cx - radius * k, cy - radius * k, radius * 2 * k, radius * 2 * k))
    p.setPen(QPen(_c(CYAN, 60), 1))
    p.drawLine(int(cx - radius), int(cy), int(cx + radius), int(cy))
    p.drawLine(int(cx), int(cy - radius), int(cx), int(cy + radius))
    # sweeping wedge with trailing glow
    for i in range(22):
        ang = math.radians(phase - i * 3)
        p.setPen(QPen(_c(GREEN, 200 - i * 9), 2))
        p.drawLine(int(cx), int(cy), int(cx + radius * math.cos(ang)), int(cy + radius * math.sin(ang)))
    # random blips
    random.seed(int(phase // 40))
    for _ in range(4):
        a = random.uniform(0, math.tau)
        d = random.uniform(0.25, 0.95) * radius
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(_c(RED, 220))
        p.drawEllipse(QRectF(cx + d * math.cos(a) - 2, cy + d * math.sin(a) - 2, 4, 4))
    random.seed()
    p.setBrush(Qt.BrushStyle.NoBrush)


def _hexagon(p, cx, cy, r, rot, color, alpha):
    pts = [(cx + r * math.cos(math.radians(rot + 60 * i)), cy + r * math.sin(math.radians(rot + 60 * i)))
           for i in range(7)]
    p.setPen(QPen(_c(color, alpha), 1.4))
    for a, b in zip(pts, pts[1:]):
        p.drawLine(int(a[0]), int(a[1]), int(b[0]), int(b[1]))


def _draw_cover(p, pix, rect, opacity):
    if pix.isNull():
        return
    sr = pix.rect()
    ratio = rect.width() / rect.height()
    if sr.width() / sr.height() > ratio:
        w = int(sr.height() * ratio)
        src = QRectF((sr.width() - w) / 2, 0, w, sr.height())
    else:
        h = int(sr.width() / ratio)
        src = QRectF(0, (sr.height() - h) / 2, sr.width(), h)
    p.setOpacity(opacity)
    p.drawPixmap(rect, pix, src)
    p.setOpacity(1.0)


class CyberBanner(QWidget):
    """Big animated header: matrix rain over glitching artwork, RGB-split title, typing status, radar, live log."""
    def __init__(self, compact=False, parent=None):
        super().__init__(parent)
        self.compact = compact
        self.setFixedHeight(78 if compact else 150)
        self.rain = _Rain(font_px=12, color=CYAN)
        self.t = 0
        self.glitch = 0
        self.phrase_i = 0
        self.typed = 0
        self.log = [_log_line() for _ in range(5)]
        self.images = []
        if not compact:
            base = resource_path("assets", "tech_visuals")
            self.images = [QPixmap(str(base / n)) for n in ("hud_cyan.jpg", "energy_core.jpg", "hud_orbital.jpg")]
        self.img_i = 0
        self.img_next = 0
        self.trans = 0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)

    def showEvent(self, e):
        self.timer.start(CYBER_INTERVAL_MS)
        super().showEvent(e)

    def hideEvent(self, e):
        self.timer.stop()
        super().hideEvent(e)

    def _tick(self):
        self.t += 1
        self.rain.step()
        if self.glitch > 0:
            self.glitch -= 1
        elif random.random() < 0.03:
            self.glitch = random.randint(3, 8)
        # typing status line
        full = PHRASES[self.phrase_i]
        if self.typed < len(full) + 40:
            self.typed += 1
        else:
            self.phrase_i = (self.phrase_i + 1) % len(PHRASES)
            self.typed = 0
        if self.t % 14 == 0:
            self.log.append(_log_line())
            self.log = self.log[-5:]
        # artwork glitch-cut every ~6 s
        if self.images:
            if self.trans > 0:
                self.trans -= 1
                if self.trans == 0:
                    self.img_i = self.img_next
            elif self.t % 150 == 0:
                self.img_next = (self.img_i + 1) % len(self.images)
                self.trans = 14
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        r = QRectF(1, 1, w - 2, h - 2)
        self.rain.resize(w, h)
        p.fillRect(self.rect(), QColor(1, 8, 12))

        # artwork layer with glitch slice transition
        if self.images:
            cur, nxt = self.images[self.img_i], self.images[self.img_next]
            _draw_cover(p, cur, r, 0.30)
            if self.trans:
                random.seed(self.t)
                for _ in range(6):
                    sy = random.randint(0, max(1, h - 20))
                    sh = random.randint(6, 26)
                    dx = random.randint(-30, 30)
                    p.save()
                    p.setClipRect(0, sy, w, sh)
                    p.translate(dx, 0)
                    _draw_cover(p, nxt, r, 0.55)
                    p.restore()
                random.seed()
        # dark gradient so text stays readable
        g = QLinearGradient(0, 0, w, 0)
        g.setColorAt(0, QColor(0, 8, 12, 190))
        g.setColorAt(0.6, QColor(0, 8, 12, 60))
        g.setColorAt(1, QColor(0, 8, 12, 150))
        p.fillRect(self.rect(), g)

        self.rain.paint(p, 0.55)

        # horizontal scan beam
        sy = (self.t * 3) % (h + 40) - 20
        beam = QLinearGradient(0, sy - 14, 0, sy + 14)
        beam.setColorAt(0, QColor(60, 225, 245, 0))
        beam.setColorAt(0.5, QColor(60, 225, 245, 70))
        beam.setColorAt(1, QColor(60, 225, 245, 0))
        p.fillRect(0, int(sy - 14), w, 28, beam)

        # RGB-split glitch title
        title_font = QFont("Consolas", 12 if self.compact else 17)
        title_font.setBold(True)
        title_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 2)
        _glitch_text(p, 16, 26 if self.compact else 34, "VIDHYUT // NEURAL BREACH INTERFACE", title_font, self.glitch > 0)

        # typed status line + blinking cursor
        p.setFont(QFont("Consolas", 8 if self.compact else 10))
        txt = PHRASES[self.phrase_i][:self.typed]
        p.setPen(_c(GREEN, 235))
        p.drawText(16, 46 if self.compact else 60, "root@vidhyut:~# " + txt + ("█" if (self.t // 8) % 2 == 0 else " "))

        # live intrusion log (banner only)
        if not self.compact:
            p.setFont(QFont("Consolas", 8))
            y = 82
            for tag, col, text in self.log:
                p.setPen(_c(col, 230))
                p.drawText(16, y, tag)
                p.setPen(_c((170, 215, 225), 210))
                p.drawText(66, y, text)
                y += 13

        # right side: rotating hexagons + radar
        rad = 27 if self.compact else 52
        cx, cy = w - rad - 22, h / 2
        _hexagon(p, cx, cy, rad + 12, self.t * 1.4, CYAN, 120)
        _hexagon(p, cx, cy, rad + 18, -self.t * 0.9, GREEN, 90)
        _radar(p, cx, cy, rad, self.t * 6)

        # frame
        p.setPen(QPen(_c(CYAN, 70 + 50 * abs(math.sin(self.t / 18))), 1))
        p.drawRect(r)
        _corner_brackets(p, r, 150 + 100 * abs(math.sin(self.t / 12)))
        p.end()


class CyberStrip(QWidget):
    """Small animated header for each panel: glitch label, flickering hex readouts, equaliser bars, mini radar."""
    def __init__(self, label, parent=None):
        super().__init__(parent)
        self.label = label
        self.setFixedHeight(66)
        self.rain = _Rain(font_px=10, color=GREEN)
        self.t = 0
        self.glitch = 0
        self.bars = [random.random() for _ in range(18)]
        self.hexv = _rand_hex(8)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)

    def showEvent(self, e):
        self.timer.start(CYBER_INTERVAL_MS)
        super().showEvent(e)

    def hideEvent(self, e):
        self.timer.stop()
        super().hideEvent(e)

    def _tick(self):
        self.t += 1
        self.rain.step()
        self.bars = [max(0.05, min(1.0, b + random.uniform(-0.25, 0.25))) for b in self.bars]
        if self.t % 4 == 0:
            self.hexv = _rand_hex(8)
        if self.glitch > 0:
            self.glitch -= 1
        elif random.random() < 0.035:
            self.glitch = random.randint(2, 6)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        self.rain.resize(w, h)
        p.fillRect(self.rect(), QColor(1, 10, 14))
        self.rain.paint(p, 0.35)
        f = QFont("Consolas", 10)
        f.setBold(True)
        _glitch_text(p, 12, 22, self.label, f, self.glitch > 0, main=(200, 250, 255))
        p.setFont(QFont("Consolas", 7))
        p.setPen(_c(GREEN, 210))
        p.drawText(12, 38, f"0x{self.hexv}  ▸  LINK {'SECURE' if (self.t // 30) % 4 else 'RE-KEYING'}")
        # equaliser bars
        bx = 12
        for b in self.bars:
            bh = int(14 * b)
            p.fillRect(bx, 58 - bh, 5, bh, _c(CYAN if b < 0.8 else AMBER, 210))
            bx += 7
        _radar(p, w - 36, h / 2, 22, self.t * 7)
        p.setPen(QPen(_c(CYAN, 90), 1))
        p.drawRect(QRectF(0.5, 0.5, w - 1, h - 1))
        _corner_brackets(p, QRectF(1, 1, w - 2, h - 2), 200, 8)
        p.end()
