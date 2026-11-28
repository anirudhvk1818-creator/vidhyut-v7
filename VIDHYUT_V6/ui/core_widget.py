"""Central AI core: VIDHYUT-style wireframe rings, dashed orbit, spokes, rotating markers, voice-reactive ticks."""
import math
import random

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QBrush, QColor, QFont, QPainter, QPen, QRadialGradient
from PyQt6.QtWidgets import QWidget

CY = QColor(60, 225, 245)
GOLD = QColor(255, 184, 0)
LABEL = {"idle": "ACTIVE", "thinking": "PROCESSING", "speaking": "TRANSMITTING"}


class CoreWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(220, 220)
        self.state, self.t, self.level = "idle", 0.0, 0.1

    def set_state(self, s):
        self.state = s

    def advance(self, dt):
        speed = {"idle": 1.0, "thinking": 3.0, "speaking": 1.8}[self.state]
        self.t += dt * speed
        if self.state == "speaking":
            tgt = 0.45 + 0.55 * abs(math.sin(self.t * 6) * math.sin(self.t * 2.1 + 1)) + random.uniform(-0.05, 0.05)
        elif self.state == "thinking":
            tgt = 0.35 + 0.15 * math.sin(self.t * 4)
        else:
            tgt = 0.12 + 0.05 * math.sin(self.t * 1.5)
        self.level += (max(0.0, min(1.0, tgt)) - self.level) * 0.25
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        c = QPointF(w / 2, h / 2 - 6)
        R = min(w, h) / 2 - 22
        L, t = self.level, self.t
        accent = GOLD if self.state == "speaking" else CY

        g = QRadialGradient(c, R)
        g.setColorAt(0, QColor(60, 225, 245, int(70 + 110 * L)))
        g.setColorAt(0.6, QColor(30, 120, 170, int(14 + 40 * L)))
        g.setColorAt(1, QColor(0, 0, 0, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(g))
        p.drawEllipse(c, R, R)
        p.setBrush(Qt.BrushStyle.NoBrush)

        # dashed outer orbit
        pen = QPen(QColor(60, 225, 245, 130), 1.4)
        pen.setDashPattern([2.5, 5.5])
        pen.setDashOffset(-t * 6)
        p.setPen(pen)
        p.drawEllipse(c, R * 1.0, R * 1.0)
        # tick ring (voice reactive)
        for i in range(120):
            a = math.radians(i * 3 + t * 5)
            r1 = R * 0.90
            ln = (6 if i % 10 == 0 else 3) + (L * 11 * abs(math.sin(i * 0.9 + t * 9)) if self.state == "speaking" else 0)
            p.setPen(QPen(QColor(60, 225, 245, 190 if i % 10 == 0 else 80), 1))
            p.drawLine(QPointF(c.x() + r1 * math.cos(a), c.y() + r1 * math.sin(a)),
                       QPointF(c.x() + (r1 - ln) * math.cos(a), c.y() + (r1 - ln) * math.sin(a)))
        # main thin ring
        p.setPen(QPen(QColor(60, 225, 245, 150), 1.2))
        p.drawEllipse(c, R * 0.80, R * 0.80)
        # spokes
        p.setPen(QPen(QColor(60, 225, 245, 45), 1))
        for k in range(3):
            a = math.radians(k * 60 - t * 4)
            dx, dy = math.cos(a), math.sin(a)
            p.drawLine(QPointF(c.x() + dx * R * 0.30, c.y() + dy * R * 0.30), QPointF(c.x() + dx * R * 0.80, c.y() + dy * R * 0.80))
            p.drawLine(QPointF(c.x() - dx * R * 0.30, c.y() - dy * R * 0.30), QPointF(c.x() - dx * R * 0.80, c.y() - dy * R * 0.80))
        # rotating bright markers on the main ring
        rect = QRectF(c.x() - R * 0.80, c.y() - R * 0.80, R * 1.6, R * 1.6)
        for off in (0, 180):
            start = (t * 38 + off) * 16
            glow = QPen(QColor(accent.red(), accent.green(), accent.blue(), 60), 9)
            glow.setCapStyle(Qt.PenCapStyle.FlatCap)
            p.setPen(glow)
            p.drawArc(rect, int(start), int(16 * 16))
            core = QPen(accent, 4)
            core.setCapStyle(Qt.PenCapStyle.FlatCap)
            p.setPen(core)
            p.drawArc(rect, int(start), int(16 * 16))
        # inner segmented ring
        r2 = R * 0.54
        rect2 = QRectF(c.x() - r2, c.y() - r2, 2 * r2, 2 * r2)
        p.setPen(QPen(QColor(60, 225, 245, 170), 2))
        for k in range(6):
            p.drawArc(rect2, int((k * 60 + 6 - t * 25) * 16), int(44 * 16))
        # pulse ring
        pr = R * (0.40 + 0.2 * L)
        p.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), int(40 + 120 * L)), 1.5))
        p.drawEllipse(c, pr, pr)
        # inner disc
        ir = R * 0.34
        dg = QRadialGradient(c, ir)
        dg.setColorAt(0, QColor(10, 50, 66, 235))
        dg.setColorAt(1, QColor(3, 16, 24, 235))
        p.setBrush(QBrush(dg))
        p.setPen(QPen(QColor(60, 225, 245, 230), 1.6))
        p.drawEllipse(c, ir, ir)
        # 3x3 glyph
        p.setPen(Qt.PenStyle.NoPen)
        s = ir * 0.16
        for gy in range(3):
            for gx in range(3):
                on = (gx + gy * 3 + int(t * 3)) % 4 != 0 or self.state == "idle"
                p.setBrush(QColor(60, 225, 245, 200 if on else 50))
                p.drawRect(QRectF(c.x() + (gx - 1) * s * 1.7 - s / 2, c.y() - ir * 0.62 + gy * s * 1.7, s, s))
        p.setPen(QColor(235, 250, 255))
        f = QFont("Consolas", max(7, int(ir * 0.19)))
        f.setBold(True)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 2)
        p.setFont(f)
        p.drawText(QRectF(c.x() - ir, c.y() + ir * 0.12, 2 * ir, ir * 0.3), Qt.AlignmentFlag.AlignCenter, "CORE")
        f2 = QFont("Consolas", max(6, int(ir * 0.15)))
        f2.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.5)
        p.setFont(f2)
        p.setPen(QColor(accent))
        p.drawText(QRectF(c.x() - ir * 1.2, c.y() + ir * 0.42, 2.4 * ir, ir * 0.3), Qt.AlignmentFlag.AlignCenter,
                   LABEL[self.state])
