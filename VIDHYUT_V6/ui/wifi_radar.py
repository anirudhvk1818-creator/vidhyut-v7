"""WIFI RADAR: nearby Wi-Fi networks shown as blips on a sweeping radar (strong signal = near the centre)."""
import math
import threading

from PyQt6.QtCore import Qt, QRectF, QPointF, pyqtSignal
from PyQt6.QtGui import QColor, QConicalGradient, QFont, QPainter, QPen
from PyQt6.QtWidgets import QWidget

from services import wifi_service

CYAN = QColor(60, 225, 245)
GREEN = QColor(40, 255, 140)
RED = QColor(255, 80, 100)
GOLD = QColor(255, 200, 70)


def _bars(sig):
    return "▂▄▆█" [:max(1, min(4, 1 + sig // 28))].ljust(4, "▁")


class WifiRadar(QWidget):
    scanned = pyqtSignal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(292, 76)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.t = 0.0
        self.res = None
        self._busy = False
        self._next = 1.2                       # first scan shortly after start
        self.scanned.connect(self._on_scan)

    # driven by the window's single master animation timer
    def advance(self, dt):
        self.t += dt
        self._next -= dt
        if self._next <= 0 and self.isVisible():
            self.rescan()
        if self.isVisible():
            self.update()

    def rescan(self, force=False):
        if self._busy:
            return
        self._busy = True
        self._next = 14.0
        threading.Thread(target=self._work, args=(force,), daemon=True).start()

    def _work(self, force):
        self.scanned.emit(wifi_service.scan(force=force))

    def _on_scan(self, res):
        self._busy = False
        self.res = res
        if res["ok"] and res["networks"]:
            self.setToolTip("\n".join(f"{n['ssid']}  {n['signal']}%  {'🔒' if n['secure'] else 'OPEN'}"
                                      for n in res["networks"][:14]) + "\n\n(click = rescan)")
        else:
            self.setToolTip(res.get("error") or "No networks")
        self.update()

    def mousePressEvent(self, _):
        self.rescan(force=True)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        W, H = self.width(), self.height()
        p.fillRect(self.rect(), QColor(2, 12, 18, 170))
        nets = self.res["networks"] if self.res and self.res["ok"] else []
        c = QPointF(40, H / 2)
        R = 31.0
        p.setBrush(Qt.BrushStyle.NoBrush)
        for k in (1.0, .66, .33):
            p.setPen(QPen(QColor(60, 225, 245, 70), 1))
            p.drawEllipse(c, R * k, R * k)
        p.setPen(QPen(QColor(60, 225, 245, 40), 1))
        p.drawLine(QPointF(c.x() - R, c.y()), QPointF(c.x() + R, c.y()))
        p.drawLine(QPointF(c.x(), c.y() - R), QPointF(c.x(), c.y() + R))
        ang = (self.t * 80) % 360
        g = QConicalGradient(c, -ang)
        g.setColorAt(0.0, QColor(60, 225, 245, 150))
        g.setColorAt(0.2, QColor(60, 225, 245, 0))
        g.setColorAt(1.0, QColor(60, 225, 245, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(g)
        p.drawEllipse(c, R, R)
        p.setPen(QPen(CYAN, 1.4))
        a = math.radians(ang)
        p.drawLine(c, QPointF(c.x() + R * math.cos(a), c.y() - R * math.sin(a)))
        # networks: stronger = closer to the centre
        for n in nets[:14]:
            r = R * (0.92 - 0.78 * n["signal"] / 100)
            x, y = c.x() + r * math.cos(n["angle"]), c.y() - r * math.sin(n["angle"])
            col = QColor(GOLD if n["connected"] else (GREEN if n["secure"] else RED))
            diff = (ang - math.degrees(n["angle"])) % 360
            flash = max(0.0, 1 - diff / 140)
            col.setAlpha(int(90 + 165 * flash))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(col)
            size = 3.6 if n["connected"] else 2.6
            p.drawEllipse(QPointF(x, y), size, size)
            if n["connected"]:
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(QColor(255, 200, 70, 150), 1))
                p.drawEllipse(QPointF(x, y), size + 3 + 2 * math.sin(self.t * 4), size + 3 + 2 * math.sin(self.t * 4))
        # text on the right
        p.setPen(QColor(120, 215, 230))
        f = QFont("Consolas")
        f.setPixelSize(9)
        f.setBold(True)
        p.setFont(f)
        head = "◈ WIFI RADAR" + (f" · {len(nets)} FOUND" if nets else "")
        p.drawText(QRectF(84, 3, W - 90, 14), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, head)
        f.setBold(False)
        p.setFont(f)
        if self.res is None:
            p.setPen(QColor(150, 190, 200))
            p.drawText(QRectF(84, 20, W - 90, 40), Qt.TextFlag.TextWordWrap, "scanning nearby networks…")
        elif not self.res["ok"] or not nets:
            p.setPen(QColor(255, 170, 90))
            p.drawText(QRectF(84, 20, W - 90, 52), Qt.TextFlag.TextWordWrap,
                       self.res.get("error") or "Aas-paas koi Wi-Fi nahi mila")
        else:
            y = 19
            for n in nets[:5]:
                p.setPen(QColor(GOLD if n["connected"] else (QColor(190, 235, 245) if n["secure"] else RED)))
                name = n["ssid"] if len(n["ssid"]) <= 14 else n["ssid"][:13] + "…"
                p.drawText(QRectF(84, y, W - 90, 11), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                           f"{_bars(n['signal'])} {name}")
                p.drawText(QRectF(84, y, W - 90, 11), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                           f"{n['signal']}% {'🔒' if n['secure'] else '⚠'}")
                y += 11
        # frame + brackets
        p.setPen(QPen(QColor(60, 225, 245, 80), 1))
        p.drawRect(QRectF(.5, .5, W - 1, H - 1))
        p.setPen(QPen(QColor(60, 225, 245, 230), 2))
        for px, py, dx, dy in ((1, 1, 1, 1), (W - 2, 1, -1, 1), (1, H - 2, 1, -1), (W - 2, H - 2, -1, -1)):
            p.drawLine(px, py, px + dx * 9, py)
            p.drawLine(px, py, px, py + dy * 9)
        p.end()
