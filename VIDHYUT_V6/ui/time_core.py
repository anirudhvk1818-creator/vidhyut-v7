"""VIDHYUT TIME CORE - native port of the HTML clock (no web engine, works offline).

Click the clock = 12H/24H, click background = change colour, key H or the HACK MODE button = intrusion mode,
move the mouse = scan. The hacking text is a visual effect only.
"""
import math
import random
from datetime import datetime

from PyQt6.QtCore import Qt, QTimer, QRectF, QPointF, pyqtSignal
from PyQt6.QtGui import QPainter, QColor, QPen, QFont, QFontMetrics, QImage, QPainterPath, QCursor
from PyQt6.QtWidgets import QWidget, QPushButton
from core.performance import TIME_CORE_INTERVAL_MS, MINI_CLOCK_INTERVAL_MS

COLS = ["#19e3ff", "#ff3b3b", "#2cff7a", "#ffb020"]
BG = QColor(2, 6, 12)
LINES = ["> bypassing firewall...", "> injecting payload 0x7F3A", "> decrypting RSA-4096", "> handshake OK",
         "> root access granted", "> scanning ports 22,80,443", "> uplink: satellite 7", "> syncing atomic clock",
         "> trace blocked", "> kernel patched"]
BOOT = ["VIDHYUT v2.6.9", "> loading time core...", "> calibrating atomic sync...", "> neural link established",
        "> SYSTEM READY"]
DAYS = ["SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"]
MONS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
TIP = ["TAP CLOCK: 12H / 24H", "CLICK BG: CHANGE COLOR", "KEY H: HACK MODE", "MOVE MOUSE: SCAN"]


def _font(px, bold=False, spacing=0.0, family="Consolas"):
    f = QFont(family)
    f.setPixelSize(int(px))
    f.setBold(bold)
    if spacing:
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing)
    return f


def draw_ring(p, color, r, w, seg, gap, sp, a, alpha, t):
    """Glowing segmented ring around (0,0); shared by the big TIME CORE and the console mini panel."""
    c = QColor(color)
    step = 2 * math.pi / seg
    rect = QRectF(-r, -r, 2 * r, 2 * r)
    for width, al in ((w + 5, alpha * 0.18), (w, alpha)):
        c.setAlphaF(min(1.0, al))
        p.setPen(QPen(c, width))
        for i in range(seg):
            st = a + sp * t + i * step
            p.drawArc(rect, int(-math.degrees(st) * 16), int(-math.degrees(step * (1 - gap)) * 16))


class TimeCore(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMinimumSize(420, 320)
        self.ci, self.hack, self.h12 = 0, False, False
        self.t, self.frame, self.glitch = 0.0, 0, 0
        self.mx = self.my = -1.0
        self.buf = []
        self.boot_i, self.boot_wait, self.boot_alpha, self.boot_done = 0, 0, 1.0, False
        self.trail = None
        self.drops = []
        self.time_rect = QRectF()
        self.btn = QPushButton("⚠ HACK MODE", self)
        self.btn.setObjectName("chip")
        self.btn.setCheckable(True)
        self.btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn.clicked.connect(self.toggle_hack)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)

    # ------------------------------------------------------------ state
    def col(self):
        return QColor(COLS[self.ci])

    def log(self, s):
        self.buf.append(s)
        self.buf = self.buf[-7:]

    def toggle_hack(self):
        self.hack = not self.hack
        self.ci = 2 if self.hack else 0
        self.btn.setChecked(self.hack)
        self.log("INTRUSION MODE ON" if self.hack else "INTRUSION MODE OFF")

    def set_hack(self, on: bool):
        if on != self.hack:
            self.toggle_hack()

    def apply(self, action: str):
        """Voice/chat control: open | hack_on | hack_off | 12h | 24h | color."""
        a = (action or "").lower().replace(" ", "_")
        if "hack" in a:
            self.set_hack("off" not in a and "band" not in a and "stop" not in a)
        elif "12" in a:
            self.h12 = True
            self.log("FORMAT 12H")
        elif "24" in a:
            self.h12 = False
            self.log("FORMAT 24H")
        elif "col" in a or "theme" in a or "rang" in a:
            self.ci = (self.ci + 1) % len(COLS)
            self.log("THEME SHIFT")

    # ------------------------------------------------------------ events
    def showEvent(self, e):
        self.timer.start(TIME_CORE_INTERVAL_MS)
        self.setFocus()
        super().showEvent(e)

    def hideEvent(self, e):
        self.timer.stop()          # no CPU use while another tab is open
        super().hideEvent(e)

    def resizeEvent(self, e):
        w, h = max(1, self.width()), max(1, self.height())
        self.trail = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
        self.trail.fill(BG)
        self.drops = [random.uniform(-50, 0) for _ in range(w // 16 + 2)]
        if self.mx < 0:
            self.mx, self.my = w / 2, h / 2
        self.btn.move(max(10, w // 2 - self.btn.sizeHint().width() // 2), 12)
        super().resizeEvent(e)

    def mouseMoveEvent(self, e):
        self.mx, self.my = e.position().x(), e.position().y()

    def mousePressEvent(self, e):
        self.setFocus()
        if self.time_rect.contains(e.position()):
            self.h12 = not self.h12
            self.glitch = 15
            self.log("FORMAT 12H" if self.h12 else "FORMAT 24H")
        else:
            self.ci = (self.ci + 1) % len(COLS)
            self.log("THEME SHIFT")

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_H:
            self.toggle_hack()
        else:
            super().keyPressEvent(e)

    # ------------------------------------------------------------ animation
    def _tick(self):
        self.t += 0.01 * (TIME_CORE_INTERVAL_MS / 16.0)
        self.frame += 1
        if self.glitch:
            self.glitch -= 1
        # boot sequence, then fade out
        if not self.boot_done:
            if self.frame % 21 == 0 and self.boot_i < len(BOOT):
                self.boot_i += 1
            elif self.boot_i >= len(BOOT):
                self.boot_wait += 1
                if self.boot_wait > 30:
                    self.boot_alpha -= 0.02
                    if self.boot_alpha <= 0:
                        self.boot_done = True
        # status log
        if self.frame % 66 == 0:
            self.log(random.choice(LINES))
        if self.hack and self.frame % 21 == 0:
            self.log(random.choice(LINES) + " " + "".join(random.choice("0123456789abcdef") for _ in range(6)))
        # matrix rain with persistent trails
        if self.trail is not None:
            tp = QPainter(self.trail)
            tp.fillRect(self.trail.rect(), QColor(2, 6, 12, 31 if self.hack else 64))
            tp.setFont(_font(14))
            c = self.col()
            c.setAlphaF(0.55 if self.hack else 0.22)
            tp.setPen(c)
            h = self.trail.height()
            for i, d in enumerate(self.drops):
                tp.drawText(i * 16, int(d * 16), random.choice("01"))
                if d * 16 > h and random.random() > 0.975:
                    self.drops[i] = 0
                self.drops[i] += 1 if self.hack else 0.5
            tp.end()
        self.update()

    def _ring(self, p, r, w, seg, gap, sp, a, alpha):
        draw_ring(p, self.col(), r, w, seg, gap, sp, a, alpha, self.t)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        W, H = self.width(), self.height()
        if self.trail is not None:
            p.drawImage(0, 0, self.trail)
        else:
            p.fillRect(self.rect(), BG)
        c = self.col()

        # ----- time + date
        now = datetime.now()
        h = now.hour
        suffix = ""
        if self.h12:
            suffix = " PM" if h >= 12 else " AM"
            h = h % 12 or 12
        text = f"{h:02d}:{now.minute:02d}:{now.second:02d}{suffix}"
        px = max(34, min(110, W * 0.10))
        spacing = px * 0.06
        tf = _font(px, True, spacing)
        fm = QFontMetrics(tf)
        tw = fm.horizontalAdvance(text) + spacing * len(text)
        tx, ty = (W - tw) / 2, H / 2 + px * 0.30
        self.time_rect = QRectF(tx, ty - px * 0.85, tw, px * 1.1)
        off = [(-4, 2), (4, -2)] if self.glitch and self.glitch % 4 < 2 else [(0, 0)]
        path = QPainterPath()
        path.addText(tx, ty, tf, text)
        for dx, dy in off:
            p.save()
            p.translate(dx, dy)
            for width, al in ((16, 0.07), (9, 0.14), (4, 0.28)):
                gc = QColor(c)
                gc.setAlphaF(al)
                p.strokePath(path, QPen(gc, width))
            p.fillPath(path, c)
            p.restore()
        if self.glitch:
            rc = QColor(255, 60, 60, 140)
            p.save()
            p.translate(-5, 0)
            p.fillPath(path, rc)
            p.restore()
        dpx = max(11, min(18, W * 0.024))
        p.setFont(_font(dpx, False, dpx * 0.4))
        dc = QColor(c)
        dc.setAlphaF(0.8)
        p.setPen(dc)
        date = f"{DAYS[(now.weekday() + 1) % 7]} {now.day:02d} {MONS[now.month - 1]} {now.year}"
        dfm = QFontMetrics(p.font())
        dw = dfm.horizontalAdvance(date) + dpx * 0.4 * len(date)
        p.drawText(int((W - dw) / 2), int(ty + 10 + dpx + 6), date)

        # ----- rotating rings following the mouse
        s = min(W, H)
        cx = W / 2 + (self.mx - W / 2) * 0.03
        cy = H / 2 + (self.my - H / 2) * 0.03
        p.save()
        p.translate(cx, cy)
        p.setBrush(Qt.BrushStyle.NoBrush)
        self._ring(p, s * .40, 3, 3, .35, .9, 0, .9)
        self._ring(p, s * .35, 2, 24, .5, -1.4, 0, .6)
        self._ring(p, s * .30, 1.5, 2, .2, 2.2, 1, .8)
        self._ring(p, s * .46, 1, 60, .6, .3, 0, .35)
        dc2 = QColor(c)
        dc2.setAlphaF(.5)
        dash = QPen(dc2, 1)
        dash.setDashPattern([4, 8])
        p.setPen(dash)
        p.drawEllipse(QPointF(0, 0), s * .25, s * .25)
        a = math.atan2(self.my - cy, self.mx - cx)
        pc = QColor(c)
        pc.setAlphaF(.7)
        p.setPen(QPen(pc, 2))
        p.drawLine(QPointF(math.cos(a) * s * .26, math.sin(a) * s * .26),
                   QPointF(math.cos(a) * s * .5, math.sin(a) * s * .5))
        p.drawEllipse(QPointF(math.cos(a) * s * .5, math.sin(a) * s * .5), 5, 5)
        p.restore()

        # ----- corner brackets + readouts
        bc = QColor(c)
        bc.setAlphaF(.7)
        p.setPen(QPen(bc, 1.5))
        m, L = 14, 40
        for px_, py_, dx, dy in ((m, m, 1, 1), (W - m, m, -1, 1), (m, H - m, 1, -1), (W - m, H - m, -1, -1)):
            p.drawLine(px_ + dx * L, py_, px_, py_)
            p.drawLine(px_, py_, px_, py_ + dy * L)
        rc2 = QColor(c)
        rc2.setAlphaF(.5)
        p.setPen(rc2)
        p.setFont(_font(10))
        p.drawText(m + 8, m + 28, f"LAT {self.my / max(1, H) * 90:.3f}  LON {self.mx / max(1, W) * 180:.3f}")
        sys_txt = "VIDHYUT " + ("BREACH" if self.hack else "ONLINE")
        p.drawText(W - m - 8 - QFontMetrics(p.font()).horizontalAdvance(sys_txt), m + 28, sys_txt)

        # ----- status log (bottom-left) and tips (bottom-right)
        sc = QColor(c)
        sc.setAlphaF(.85)
        p.setPen(sc)
        p.setFont(_font(11))
        y = H - 14 - 4
        for line in reversed(self.buf):
            p.drawText(m + 2, y, line)
            y -= 19
        tc = QColor(c)
        tc.setAlphaF(.6)
        p.setPen(tc)
        p.setFont(_font(10))
        y = H - 14 - 4
        for line in reversed(TIP):
            p.drawText(W - m - 2 - QFontMetrics(p.font()).horizontalAdvance(line), y, line)
            y -= 17

        # ----- boot overlay
        if not self.boot_done:
            p.fillRect(self.rect(), QColor(2, 6, 12, int(255 * max(0.0, self.boot_alpha))))
            p.setFont(_font(13))
            bcl = QColor(c)
            bcl.setAlphaF(max(0.0, self.boot_alpha))
            p.setPen(bcl)
            block_w = max(QFontMetrics(p.font()).horizontalAdvance(s_) for s_ in BOOT)
            by = H / 2 - len(BOOT) * 10
            for i, line in enumerate(BOOT[:self.boot_i]):
                p.drawText(int((W - block_w) / 2), int(by + i * 22), line)
        p.end()


class MiniTimeCore(QWidget):
    """Small TIME CORE panel for the top-left corner of the CONSOLE page.

    Shows the same VIDHYUT clock (rotating rings, glow, date, SYS status). It copies colour, 12H/24H and
    HACK MODE from the big TimeCore (`source`), so voice commands change both. Click it to open the TIME CORE tab.
    """
    clicked = pyqtSignal()

    def __init__(self, source=None, parent=None):
        super().__init__(parent)
        self.source = source
        self.t, self.frame, self._hover = 0.0, 0, False
        self.setMinimumSize(200, 84)
        self.setMaximumWidth(232)
        self.setFixedHeight(84)
        self.setMouseTracking(True)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setToolTip("VIDHYUT TIME CORE - click to open the full clock")
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)

    def showEvent(self, e):
        self.timer.start(MINI_CLOCK_INTERVAL_MS)
        super().showEvent(e)

    def hideEvent(self, e):
        self.timer.stop()
        super().hideEvent(e)

    def enterEvent(self, e):
        self._hover = True
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._hover = False
        super().leaveEvent(e)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()

    def _tick(self):
        self.t += 0.016 * (MINI_CLOCK_INTERVAL_MS / 40.0)
        self.frame += 1
        self.update()

    def paintEvent(self, _):
        src = self.source
        ci = getattr(src, "ci", 0)
        hack = bool(getattr(src, "hack", False))
        h12 = bool(getattr(src, "h12", False))
        c = QColor(COLS[ci % len(COLS)])
        W, H = self.width(), self.height()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        # panel
        p.setBrush(QColor(2, 15, 22, 225))
        border = QColor(c)
        border.setAlphaF(0.75 if self._hover else 0.38)
        p.setPen(QPen(border, 1))
        p.drawRoundedRect(QRectF(0.5, 0.5, W - 1, H - 1), 5, 5)
        # corner brackets
        bc = QColor(c)
        bc.setAlphaF(0.85)
        p.setPen(QPen(bc, 1.5))
        L, m = 9, 4
        for px_, py_, dx, dy in ((m, m, 1, 1), (W - m, m, -1, 1), (m, H - m, 1, -1), (W - m, H - m, -1, -1)):
            p.drawLine(px_ + dx * L, py_, px_, py_)
            p.drawLine(px_, py_, px_, py_ + dy * L)

        # rotating rings (left)
        R = H * 0.36
        p.save()
        p.translate(8 + R + 4, H / 2)
        p.setBrush(Qt.BrushStyle.NoBrush)
        t = self.t * (2.2 if hack else 1.0)
        draw_ring(p, c, R, 2.4, 3, .35, .9, 0, .9, t)
        draw_ring(p, c, R * .80, 1.6, 12, .5, -1.4, 0, .6, t)
        draw_ring(p, c, R * .58, 1.2, 2, .2, 2.2, 1, .8, t)
        dot = QColor(c)
        dot.setAlphaF(.9)
        p.setBrush(dot)
        p.setPen(Qt.PenStyle.NoPen)
        a = t * 1.3
        p.drawEllipse(QPointF(math.cos(a) * R * 1.1, math.sin(a) * R * 1.1), 2, 2)
        p.restore()

        # time + date + status (right)
        now = datetime.now()
        hh = now.hour
        suffix = ""
        if h12:
            suffix = " PM" if hh >= 12 else " AM"
            hh = hh % 12 or 12
        text = f"{hh:02d}:{now.minute:02d}:{now.second:02d}{suffix}"
        tx = int(8 + 2 * R + 16)
        avail = W - tx - 8
        px = 24
        while px > 11:
            fm = QFontMetrics(_font(px, True, px * 0.04))
            if fm.horizontalAdvance(text) + px * 0.04 * len(text) <= avail:
                break
            px -= 1
        tf = _font(px, True, px * 0.04)
        path = QPainterPath()
        path.addText(tx, H / 2 + px * 0.30 - 4, tf, text)
        for width, al in ((10, 0.07), (5, 0.16)):
            gc = QColor(c)
            gc.setAlphaF(al)
            p.strokePath(path, QPen(gc, width))
        p.fillPath(path, c)

        p.setFont(_font(9, False, 1.2))
        dc = QColor(c)
        dc.setAlphaF(0.8)
        p.setPen(dc)
        date = f"{DAYS[(now.weekday() + 1) % 7]} {now.day:02d} {MONS[now.month - 1]} {now.year}"
        p.drawText(tx, int(H / 2 + px * 0.30 + 12), date)

        p.setFont(_font(8, False, 0.8))
        lc = QColor(c)
        lc.setAlphaF(0.55)
        p.setPen(lc)
        p.drawText(tx, 17, "VIDHYUT")
        on = (self.frame // 12) % 2 == 0
        sc = QColor(255, 80, 80) if hack else QColor(c)
        sc.setAlphaF(0.95 if on else 0.35)
        p.setPen(sc)
        p.drawText(W - 8 - QFontMetrics(p.font()).horizontalAdvance("● " + ("BREACH" if hack else "ONLINE")) - 8, 17,
                   "● " + ("BREACH" if hack else "ONLINE"))
        p.end()
