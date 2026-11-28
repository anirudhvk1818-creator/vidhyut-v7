"""Live Lorenz strange attractor: runs faster and brighter while VIDHYUT thinks / speaks."""
from collections import deque

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QPainter, QPen, QPolygonF, QRadialGradient
from PyQt6.QtWidgets import QWidget
from core.performance import (ATTRACTOR_TRAIL_LENGTH, ATTRACTOR_STEPS_MIN,
                              ATTRACTOR_STEPS_EXTRA)


class AttractorWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(100)
        self.x, self.y, self.z = 0.1, 0.0, 0.0
        self.trail = deque(maxlen=ATTRACTOR_TRAIL_LENGTH)
        self.energy, self.target = 0.15, 0.15

    def set_state(self, s):
        self.target = {"idle": 0.15, "thinking": 0.65, "speaking": 1.0}.get(s, 0.15)

    def advance(self, dt_):
        self.energy += (self.target - self.energy) * 0.08
        dt = 0.006
        x, y, z = self.x, self.y, self.z
        for _ in range(ATTRACTOR_STEPS_MIN + int(ATTRACTOR_STEPS_EXTRA * self.energy)):
            dx, dy, dz = 10 * (y - x), x * (28 - z) - y, x * y - 8 / 3 * z
            x, y, z = x + dx * dt, y + dy * dt, z + dz * dt
            self.trail.append((x, z))
        self.x, self.y, self.z = x, y, z
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        pts = list(self.trail)
        if len(pts) > 2:
            def m(q):
                return QPointF(w * 0.5 + q[0] / 24 * w * 0.45, h - 14 - q[1] / 52 * (h - 30))
            n, chunk = len(pts), 32
            for i in range(0, n - 1, chunk):
                seg = pts[i:i + chunk + 1]
                f = i / n
                col = QColor(int(40 + 215 * f), int(190 + 40 * f), int(245 - 150 * f), int(25 + 205 * f))
                p.setPen(QPen(col, 1.0 + 1.2 * f))
                p.drawPolyline(QPolygonF([m(q) for q in seg]))
            head = m(pts[-1])
            g = QRadialGradient(head, 9)
            g.setColorAt(0, QColor(255, 255, 255, 255))
            g.setColorAt(1, QColor(255, 184, 0, 0))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(g)
            p.drawEllipse(head, 9, 9)
        p.setPen(QColor(110, 175, 205, 160))
        f = QFont("Consolas", 7)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 2)
        p.setFont(f)
        
