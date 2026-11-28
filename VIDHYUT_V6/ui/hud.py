"""HUD building blocks (VIDHYUT-style). Animated widgets have advance(dt); ONE master timer (in
CosmosBackground) drives them all so the whole window repaints once per frame."""
import math
import random
import time

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QConicalGradient, QFont, QPainter, QPen
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

CY = QColor(60, 225, 245)
GOLD = QColor(255, 184, 0)
NOPEN = Qt.PenStyle.NoPen


class HudCard(QFrame):
    """Dark glass panel: 'SYSTEM // TITLE' header, corner squares, faint scan line."""

    def __init__(self, title="", tag="", parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 9, 14, 12)
        lay.setSpacing(6)
        head = QHBoxLayout()
        a, b, t = QLabel("SYSTEM //"), QLabel(title), QLabel(tag)
        a.setObjectName("cardSys")
        b.setObjectName("cardTitle")
        t.setObjectName("cardTag")
        head.addWidget(a)
        head.addWidget(b)
        head.addStretch()
        head.addWidget(t)
        lay.addLayout(head)
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet("background: rgba(60,225,245,60);")
        lay.addWidget(line)
        self.body = QVBoxLayout()
        self.body.setSpacing(6)
        lay.addLayout(self.body, 1)

    def advance(self, dt):
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setBrush(QColor(3, 12, 18, 172))
        p.setPen(QPen(QColor(60, 225, 245, 72), 1))
        p.drawRect(r)
        y = r.top() + (time.time() * 38) % max(10, r.height())
        p.setPen(QPen(QColor(60, 225, 245, 20), 1))
        p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
        p.setPen(NOPEN)
        a = 150 + int(80 * math.sin(time.time() * 2.2))
        p.setBrush(QColor(60, 225, 245, a))
        for x, yy in ((r.left(), r.top()), (r.right(), r.top()), (r.left(), r.bottom()), (r.right(), r.bottom())):
            p.drawRect(QRectF(x - 2.5, yy - 2.5, 5, 5))


class StatBar(QWidget):
    def __init__(self, label, parent=None):
        super().__init__(parent)
        self.label, self.text, self.frac, self.shown = label, "", 0.0, 0.0
        self.setFixedHeight(32)

    def set(self, frac, text):
        self.frac, self.text = max(0.0, min(1.0, frac)), text

    def advance(self, dt):
        self.shown += (self.frac - self.shown) * 0.12
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        f = QFont("Consolas", 8)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.5)
        p.setFont(f)
        p.setPen(QColor(120, 165, 178))
        p.drawText(QRectF(0, 0, w * 0.6, 14), Qt.AlignmentFlag.AlignLeft, self.label)
        p.setPen(QColor(235, 250, 255))
        p.drawText(QRectF(0, 0, w, 14), Qt.AlignmentFlag.AlignRight, self.text)
        p.setPen(NOPEN)
        p.setBrush(QColor(60, 225, 245, 35))
        p.drawRect(QRectF(0, h - 10, w, 4))
        p.setBrush(QColor(60, 225, 245, 230))
        p.drawRect(QRectF(0, h - 10, w * self.shown, 4))
        p.setBrush(QColor(255, 255, 255, 230))
        p.drawRect(QRectF(max(0, w * self.shown - 2), h - 11, 2, 6))


class SpectrumBars(QWidget):
    """Voice waveform / spectrum: calm when idle, scanning when thinking, wild when speaking."""

    def __init__(self, n=34, parent=None):
        super().__init__(parent)
        self.n, self.state, self.t = n, "idle", 0.0
        self.vals = [0.1] * n
        self.setMinimumHeight(28)

    def set_state(self, s):
        self.state = s

    def advance(self, dt):
        self.t += dt
        for i in range(self.n):
            if self.state == "speaking":
                tgt = 0.25 + 0.75 * abs(math.sin(self.t * 9 + i * 0.7) * math.sin(self.t * 3.1 + i * 1.3)) \
                    + random.uniform(-0.1, 0.1)
            elif self.state == "thinking":
                tgt = 0.15 + 0.7 * max(0.0, math.sin(self.t * 6 - i * 0.45)) ** 3
            else:
                tgt = 0.10 + 0.07 * math.sin(self.t * 2 + i * 0.5)
            self.vals[i] += (max(0.04, min(1.0, tgt)) - self.vals[i]) * 0.35
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        w, h = self.width(), self.height()
        bw = w / self.n
        p.setPen(NOPEN)
        for i, v in enumerate(self.vals):
            bh = max(2.0, v * h)
            c = QColor(60, 225, 245, 120 + int(120 * v))
            p.setBrush(c)
            p.drawRect(QRectF(i * bw + bw * 0.2, (h - bh) / 2, bw * 0.6, bh))


class RadarWidget(QWidget):
    """Rotating radar sweep with fading blips."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.t = 0.0
        self.online = True
        self.blips = [(random.uniform(0, 6.28), random.uniform(0.2, 0.9)) for _ in range(7)]
        self.setMinimumHeight(110)

    def advance(self, dt):
        self.t += dt * (1.6 if self.online else 0.4)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        c = QPointF(w / 2, h / 2)
        R = min(w, h) / 2 - 4
        col = QColor(60, 225, 245) if self.online else QColor(255, 90, 100)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for k in (1.0, 0.66, 0.33):
            p.setPen(QPen(QColor(col.red(), col.green(), col.blue(), 70), 1))
            p.drawEllipse(c, R * k, R * k)
        p.setPen(QPen(QColor(col.red(), col.green(), col.blue(), 45), 1))
        p.drawLine(QPointF(c.x() - R, c.y()), QPointF(c.x() + R, c.y()))
        p.drawLine(QPointF(c.x(), c.y() - R), QPointF(c.x(), c.y() + R))
        ang = (self.t * 90) % 360
        g = QConicalGradient(c, -ang)
        g.setColorAt(0.0, QColor(col.red(), col.green(), col.blue(), 150))
        g.setColorAt(0.18, QColor(col.red(), col.green(), col.blue(), 0))
        g.setColorAt(1.0, QColor(col.red(), col.green(), col.blue(), 0))
        p.setPen(NOPEN)
        p.setBrush(g)
        p.drawEllipse(c, R, R)
        p.setPen(QPen(col, 1.5))
        a = math.radians(ang)
        p.drawLine(c, QPointF(c.x() + R * math.cos(a), c.y() - R * math.sin(a)))
        if self.online:
            for ba, br in self.blips:
                diff = (ang - math.degrees(ba)) % 360
                al = max(0, 255 - diff * 1.1)
                if al > 5:
                    p.setPen(NOPEN)
                    p.setBrush(QColor(255, 255, 255, int(al)))
                    p.drawEllipse(QPointF(c.x() + R * br * math.cos(ba), c.y() - R * br * math.sin(ba)), 2.5, 2.5)
