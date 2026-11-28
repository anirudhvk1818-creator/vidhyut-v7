"""Procedural deep-space scene painted behind the whole UI (no image files needed):
nebula, stars, spiral galaxies, pulsar, black hole with accretion disk + infalling matter,
and an Antarctic foreground: aurora australis, Southern Cross, ice ridges and penguins."""
import math
import random

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import (QColor, QFont, QImage, QLinearGradient, QPainter, QPen, QPixmap, QPolygonF,
                         QRadialGradient)
from PyQt6.QtWidgets import QWidget
from core.performance import (ANIMATION_INTERVAL_MS, GALAXY_POINT_COUNT, STAR_COUNT,
                              BLACK_HOLE_PARTICLE_COUNT, LOW_POWER_MODE)

CM = QPainter.CompositionMode
RH = QPainter.RenderHint
NOPEN = Qt.PenStyle.NoPen
NOBRUSH = Qt.BrushStyle.NoBrush


def A(x):
    return max(0, min(255, int(x)))


class CosmosBackground(QWidget):
    BANNER_H = 134
    FOOTER_H = 34
    BH_R = 22

    def __init__(self, parent=None):
        super().__init__(parent)
        rng = random.Random(7)
        self.t = 0.0
        self.energy = 0.15
        self.target = 0.15
        self.stars = [(rng.random(), rng.random(), rng.uniform(0.6, 2.1), rng.uniform(0, 6.28),
                       rng.uniform(0.6, 2.6), rng.random()) for _ in range(STAR_COUNT)]
        self.galaxy = self._make_galaxy()
        self.aurora = [self._aurora_pix(False), self._aurora_pix(True)]
        self.bh_parts = [[rng.uniform(0, 6.28), rng.uniform(1.6, 6.5), rng.uniform(0.7, 1.3)] for _ in range(BLACK_HOLE_PARTICLE_COUNT)]
        self.rng = rng
        self.meteor = None
        self.next_meteor = 3.0
        self.obj_y = 90
        self.animated = []      # widgets with advance(dt), driven by this single master timer
        self.layers = {}
        self._size = None
        self._frame = 0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(ANIMATION_INTERVAL_MS)

    def register(self, *widgets):
        self.animated.extend(widgets)

    def bh_center(self):
        return self.width() * 0.865, self.obj_y

    # ---------------- state ----------------
    def set_state(self, s: str):
        self.target = {"idle": 0.15, "thinking": 0.65, "speaking": 1.0}.get(s, 0.15)

    def _tick(self):
        dt = ANIMATION_INTERVAL_MS / 1000.0
        self.t += dt
        self._frame += 1
        self.energy += (self.target - self.energy) * 0.06
        for pt in self.bh_parts:
            omega = 1.1 / pt[1] ** 1.5 * (0.6 + self.energy) * pt[2]
            pt[0] += omega * dt * 3
            pt[1] -= (0.10 + 0.08 * self.energy) / pt[1] * dt * 3
            if pt[1] < 1.12:
                pt[0], pt[1] = self.rng.uniform(0, 6.28), self.rng.uniform(4.5, 6.8)
        for wdg in self.animated:
            # Hidden tabs do not need animation work; this is a major CPU saving.
            if wdg.isVisible():
                wdg.advance(dt)
        self.next_meteor -= dt
        if self.meteor is None and self.next_meteor <= 0:
            self.meteor = [self.rng.uniform(0.2, 0.9), self.rng.uniform(0.02, 0.25), 0.0]
            self.next_meteor = self.rng.uniform(6, 13)
        if self.meteor:
            self.meteor[2] += dt
            if self.meteor[2] > 0.9:
                self.meteor = None
        self.update()

    # ---------------- pre-rendered layers ----------------
    def _make_galaxy(self):
        size = 360
        img = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(0)
        p = QPainter(img)
        p.setRenderHint(RH.Antialiasing)
        p.setCompositionMode(CM.CompositionMode_Plus)
        c = size / 2
        g = QRadialGradient(c, c, 64)
        g.setColorAt(0, QColor(255, 244, 210, 255))
        g.setColorAt(0.3, QColor(255, 200, 120, 150))
        g.setColorAt(1, QColor(255, 150, 80, 0))
        p.setPen(NOPEN)
        p.setBrush(g)
        p.drawEllipse(QPointF(c, c), 64, 64)
        rng = random.Random(3)
        arms = 4
        for i in range(GALAXY_POINT_COUNT):
            r = (rng.random() ** 0.72) * size * 0.46
            theta = math.log(r / 8 + 1) * 3.1 + (i % arms) * 2 * math.pi / arms
            ang = theta + rng.gauss(0, 0.10 + r / size * 0.30)
            x, y = c + r * math.cos(ang), c + r * math.sin(ang)
            t = r / (size * 0.46)
            if t < 0.3:
                col = QColor(255, 226, 175)
            else:
                col = QColor(165, 200, 255) if rng.random() < 0.72 else QColor(255, 150, 205)
            col.setAlpha(rng.randint(40, 150))
            pen = QPen(col, rng.choice((1, 1, 1.4, 2)))
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.drawPoint(QPointF(x, y))
        p.end()
        return QPixmap.fromImage(img)

    @staticmethod
    def _aurora_pix(red):
        pm = QPixmap(4, 256)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        g = QLinearGradient(0, 0, 0, 256)
        g.setColorAt(0.0, QColor(170, 90, 255, 0))
        g.setColorAt(0.35, QColor(150, 90, 255, 38))
        g.setColorAt(0.68, QColor(40, 220, 230, 95))
        if red:
            g.setColorAt(0.92, QColor(255, 70, 140, 210))
        else:
            g.setColorAt(0.92, QColor(70, 255, 160, 215))
        g.setColorAt(1.0, QColor(70, 255, 160, 0))
        p.fillRect(0, 0, 4, 256, g)
        p.end()
        return pm

    def _build_layers(self, w, h):
        self._size = (w, h)
        L = {}
        # nebula
        sw, sh = max(8, w // 3), max(8, h // 3)
        img = QImage(sw, sh, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(QColor(2, 4, 10))
        p = QPainter(img)
        p.setRenderHint(RH.Antialiasing)
        p.setCompositionMode(CM.CompositionMode_Plus)
        p.setPen(NOPEN)
        rng = random.Random(11)
        palette = [(120, 40, 210), (210, 40, 150), (35, 80, 220), (20, 170, 180), (90, 30, 160)]
        for _ in range(8):
            cx, cy, col = rng.random() * sw, rng.random() * sh * 0.9, rng.choice(palette)
            for _ in range(16):
                x, y = cx + rng.gauss(0, sw * 0.10), cy + rng.gauss(0, sh * 0.10)
                r = rng.uniform(sw * 0.04, sw * 0.14)
                g = QRadialGradient(x, y, r)
                g.setColorAt(0, QColor(col[0], col[1], col[2], rng.randint(12, 26)))
                g.setColorAt(1, QColor(col[0], col[1], col[2], 0))
                p.setBrush(g)
                p.drawEllipse(QPointF(x, y), r, r)
        p.end()
        neb = QPixmap.fromImage(img).scaled(w + 40, h + 40, Qt.AspectRatioMode.IgnoreAspectRatio,
                                            Qt.TransformationMode.SmoothTransformation)
        bp = QPainter(neb)
        bp.setRenderHint(RH.Antialiasing)
        bp.setPen(NOPEN)
        for sx, sy, size, ph, sp, depth in self.stars:          # dim far stars: static, baked in
            if depth < 0.65:
                bp.setBrush(QColor(205, 228, 255, int(70 + 90 * depth)))
                bp.drawEllipse(QPointF(20 + sx * w, 20 + sy * h * 0.88), size * 0.55, size * 0.55)
        vg = QRadialGradient(w / 2 + 20, h / 2 + 20, max(w, h) * 0.78)  # vignette
        vg.setColorAt(0, QColor(0, 0, 0, 0))
        vg.setColorAt(0.6, QColor(0, 0, 0, 0))
        vg.setColorAt(1, QColor(0, 0, 0, 185))
        bp.setBrush(vg)
        bp.drawRect(0, 0, w + 40, h + 40)
        bp.end()
        L["nebula"] = neb
        L["aurora"] = QPixmap(w, 330)
        # antarctic ridge + ice shelf
        H = 120
        rp = QPixmap(w, H)
        rp.fill(Qt.GlobalColor.transparent)
        p = QPainter(rp)
        p.setRenderHint(RH.Antialiasing)

        def ridge(seed, amp, base, fa, fb):
            r = random.Random(seed)
            pts = [QPointF(-10, H)]
            for i in range(w // 12 + 3):
                hh = amp * (0.55 * abs(math.sin(i * fa + seed)) + 0.35 * abs(math.sin(i * fb + seed * 2))
                            + 0.12 * r.random())
                pts.append(QPointF(i * 12, base - hh))
            pts.append(QPointF(w + 12, H))
            return pts

        far, near = ridge(3, 64, H - 26, 0.09, 0.23), ridge(9, 38, H - 18, 0.15, 0.41)
        for pts, c1, c2, rim in ((far, QColor(46, 90, 135, 235), QColor(8, 18, 32, 255), QColor(200, 235, 255, 170)),
                                 (near, QColor(16, 34, 54, 255), QColor(3, 8, 16, 255), QColor(150, 210, 245, 110))):
            g = QLinearGradient(0, H - 95, 0, H)
            g.setColorAt(0, c1)
            g.setColorAt(1, c2)
            p.setPen(NOPEN)
            p.setBrush(g)
            p.drawPolygon(QPolygonF(pts))
            p.setPen(QPen(rim, 1.2))
            p.setBrush(NOBRUSH)
            p.drawPolyline(QPolygonF(pts[1:-1]))
        g = QLinearGradient(0, H - 18, 0, H)
        g.setColorAt(0, QColor(24, 58, 84, 255))
        g.setColorAt(1, QColor(3, 8, 14, 255))
        p.fillRect(0, H - 18, w, 18, g)
        p.setPen(QPen(QColor(150, 220, 255, 50), 1))
        gr = random.Random(5)
        for _ in range(26):
            x = gr.random() * w
            p.drawLine(QPointF(x, H - gr.uniform(4, 15)), QPointF(x + gr.uniform(20, 70), H - gr.uniform(4, 15)))
        p.end()
        L["ridge"] = rp
        self.layers = L

    def resizeEvent(self, e):
        self._build_layers(max(2, self.width()), max(2, self.height()))
        super().resizeEvent(e)

    # ---------------- painting ----------------
    def paintEvent(self, _):
        w, h = self.width(), self.height()
        if self._size != (w, h):
            self._build_layers(w, h)
        p = QPainter(self)
        p.setRenderHint(RH.Antialiasing)
        p.setRenderHint(RH.SmoothPixmapTransform)
        t, e = self.t, self.energy
        by = self.obj_y

        p.drawPixmap(int(-20 + math.sin(t * 0.05) * 10), int(-20 + math.cos(t * 0.04) * 6), self.layers["nebula"])

        # stars
        p.setPen(NOPEN)
        for sx, sy, size, ph, sp, depth in self.stars:
            if depth < 0.65:
                continue
            x = (sx * w + t * (1.5 + 7 * depth)) % w
            y = sy * h * 0.88
            a = A(255 * (0.55 + 0.45 * math.sin(t * sp + ph)) * (0.3 + 0.7 * depth))
            p.setBrush(QColor(205, 228, 255, a) if size < 1.5 else QColor(255, 235, 200, a))
            p.drawEllipse(QPointF(x, y), size * 0.6, size * 0.6)

        # galaxies
        p.setCompositionMode(CM.CompositionMode_Plus)
        self._galaxy(p, w * 0.45, by, 0.44, 0.42, -18, t * 7, 1.0)
        self._galaxy(p, w * 0.94, h * 0.50, 0.42, 0.55, 35, -t * 5, 0.45)
        self._galaxy(p, w * 0.06, h * 0.44, 0.30, 0.30, -35, t * 4, 0.40)
        self._galaxy(p, w * 0.55, h * 0.78, 0.26, 0.38, 12, t * 3, 0.30)

        self._pulsar(p, w * 0.66, by)
        self._blackhole(p, w * 0.865, by, self.BH_R)
        self._crux(p, w * 0.30, by - 36)
        self._labels(p, w, by)

        # aurora (cached, re-rendered at ~8 fps - it moves slowly)
        if self._frame % 3 == 0 or "aur_ok" not in self.layers:
            self._render_aurora(w, h)
            self.layers["aur_ok"] = True
        p.setCompositionMode(CM.CompositionMode_Plus)
        p.drawPixmap(0, h - 112 - 230, self.layers["aurora"])
        glow = QLinearGradient(0, h - 170, 0, h - 20)
        glow.setColorAt(0, QColor(60, 255, 170, 0))
        glow.setColorAt(1, QColor(60, 255, 170, A(40 + 40 * e)))
        p.fillRect(0, int(h - 170), w, 150, glow)

        # ridge / ice
        p.setCompositionMode(CM.CompositionMode_SourceOver)
        p.drawPixmap(0, h - 120, self.layers["ridge"])
        self._penguins(p, w, h)
        p.setPen(QColor(150, 215, 240, 210))
        f = QFont("Consolas", 8)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 3)
        p.setFont(f)
        p.drawText(QRectF(0, h - 24, w - 22, 18), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                   "ANTARCTICA  ·  90°S  ·  AURORA AUSTRALIS")

        # meteor
        if self.meteor:
            mx, my, mt = self.meteor
            x0, y0 = mx * w - mt * 380, my * h + mt * 170
            g = QLinearGradient(x0, y0, x0 + 110, y0 - 50)
            g.setColorAt(0, QColor(255, 255, 255, A(230 * (1 - mt / 0.9))))
            g.setColorAt(1, QColor(255, 255, 255, 0))
            p.setPen(QPen(g, 1.8))
            p.drawLine(QPointF(x0, y0), QPointF(x0 + 110, y0 - 50))


    def _render_aurora(self, w, h):
        pm = self.layers["aurora"]
        if pm.width() != w:
            pm = self.layers["aurora"] = QPixmap(w, 330)
        pm.fill(Qt.GlobalColor.transparent)
        q = QPainter(pm)
        q.setRenderHint(RH.SmoothPixmapTransform)
        q.setCompositionMode(CM.CompositionMode_Plus)
        t, k = self.t, 0.55 + 0.45 * self.energy
        base = 230                                   # local y of the aurora baseline inside the cache
        for r in range(3):
            pix = self.aurora[1 if r == 2 else 0]
            for x in range(0, w, 14):
                edge = base + r * 30 + 38 * math.sin(x * 0.006 + t * 0.35 * (1 + r * 0.3) + r * 2) \
                    + 20 * math.sin(x * 0.013 - t * 0.2 + r)
                ht = 150 + 75 * math.sin(x * 0.009 + t * 0.4 + r * 1.7)
                br = 0.35 + 0.35 * math.sin(x * 0.004 + t * 0.6 + r)
                q.setOpacity(max(0.04, min(1.0, br * k * 0.85)))
                q.drawPixmap(QRectF(x, edge - ht, 16, ht), pix, QRectF(0, 0, 4, 256))
        q.end()

    # ---------------- objects ----------------
    def _galaxy(self, p, cx, cy, s, squash, tilt, spin, op):
        p.save()
        p.setOpacity(op)
        p.translate(cx, cy)
        p.rotate(tilt)
        p.scale(s, s * squash)
        p.rotate(spin)
        p.drawPixmap(-180, -180, self.galaxy)
        p.restore()

    def _pulsar(self, p, cx, cy):
        e = self.energy
        ang = self.t * (1.8 + 1.6 * e)
        flash = max(0.0, math.cos(ang * 2)) ** 6
        p.setCompositionMode(CM.CompositionMode_Plus)
        p.setPen(NOPEN)
        for k in (0, 1):
            a = ang + k * math.pi
            dx, dy = math.cos(a), math.sin(a)
            nx, ny = -dy, dx
            L, wd = 520, 11 + 6 * flash
            tip = QPointF(cx + dx * L, cy + dy * L)
            g = QLinearGradient(QPointF(cx, cy), tip)
            g.setColorAt(0, QColor(170, 245, 255, A(190 + 60 * flash)))
            g.setColorAt(0.25, QColor(60, 170, 255, A(60 + 40 * e)))
            g.setColorAt(1, QColor(40, 100, 255, 0))
            p.setBrush(g)
            p.drawPolygon(QPolygonF([QPointF(cx + nx * 2, cy + ny * 2), QPointF(cx - nx * 2, cy - ny * 2),
                                     QPointF(tip.x() - nx * wd, tip.y() - ny * wd),
                                     QPointF(tip.x() + nx * wd, tip.y() + ny * wd)]))
        for j in range(3):
            rr = (self.t * 45 + j * 30) % 90
            p.setPen(QPen(QColor(120, 220, 255, A(95 * (1 - rr / 90))), 1))
            p.setBrush(NOBRUSH)
            p.drawEllipse(QPointF(cx, cy), rr, rr)
        R = 22 + 11 * flash
        g = QRadialGradient(cx, cy, R)
        g.setColorAt(0, QColor(255, 255, 255, 255))
        g.setColorAt(0.2, QColor(140, 230, 255, 220))
        g.setColorAt(1, QColor(0, 120, 255, 0))
        p.setPen(NOPEN)
        p.setBrush(g)
        p.drawEllipse(QPointF(cx, cy), R, R)

    def _disk(self, p, R, squash, back):
        e = self.energy
        rot = self.t * (1.2 + 1.8 * e)
        rings = 7
        for i in range(rings):
            tt = i / (rings - 1)
            rr = R * (1.35 + i * 0.44)
            col = (255, int(240 - 175 * tt), int(205 - 195 * tt))
            rect = QRectF(-rr, -rr * squash, 2 * rr, 2 * rr * squash)
            for k in range(20):
                a0 = k * 360 / 20
                mid = math.radians(a0 + 6.4)
                if (math.sin(mid) < 0) != back:
                    continue
                phase = mid - rot / (1.0 + i * 0.35) ** 1.4
                dop = 0.5 + 0.5 * math.cos(mid + math.pi)       # approaching (left) side is brighter
                br = (0.35 + 0.65 * (0.5 + 0.5 * math.cos(phase * 2))) * (0.35 + 0.65 * dop)
                alpha = A(255 * br * (1 - 0.62 * tt) * (0.8 + 0.2 * e))
                pen = QPen(QColor(col[0], col[1], col[2], alpha), 3.2 - 1.4 * tt)
                p.setPen(pen)
                p.drawArc(rect, int(a0 * 16), int(19 * 16))

    def _blackhole(self, p, cx, cy, R):
        e = self.energy
        p.setCompositionMode(CM.CompositionMode_Plus)
        p.setPen(NOPEN)
        g = QRadialGradient(cx, cy, R * 5.2)
        g.setColorAt(0, QColor(255, 140, 40, A(70 + 60 * e)))
        g.setColorAt(0.4, QColor(190, 60, 20, 30))
        g.setColorAt(1, QColor(0, 0, 0, 0))
        p.setBrush(g)
        p.drawEllipse(QPointF(cx, cy), R * 5.2, R * 5.2)
        sq = 0.26
        p.save()
        p.translate(cx, cy)
        p.rotate(-16)
        self._disk(p, R, sq, True)
        for ang, r, _ in self.bh_parts:                       # infalling matter
            x, y = r * R * math.cos(ang), r * R * math.sin(ang) * sq
            p.setBrush(QColor(255, A(170 - 20 * r), 70, A(230 - 25 * r)))
            p.drawEllipse(QPointF(x, y), 1.6, 1.6)
        # gravitational lensing: the far side of the disk bends over the top and under the bottom
        p.setBrush(NOBRUSH)
        p.setPen(QPen(QColor(255, 190, 110, A(150 + 60 * e)), 4.5))
        p.drawArc(QRectF(-R * 1.6, -R * 1.6, R * 3.2, R * 3.2), 25 * 16, 130 * 16)
        p.setPen(QPen(QColor(255, 150, 80, 85), 2.5))
        p.drawArc(QRectF(-R * 1.5, -R * 1.5, R * 3.0, R * 3.0), 205 * 16, 130 * 16)
        p.setCompositionMode(CM.CompositionMode_SourceOver)
        p.setBrush(QColor(0, 0, 0))
        p.setPen(QPen(QColor(255, 225, 175, 230), 1.7))
        p.drawEllipse(QPointF(0, 0), R, R)                     # event horizon
        p.setCompositionMode(CM.CompositionMode_Plus)
        self._disk(p, R, sq, False)
        p.restore()

    def _crux(self, p, x0, y0):
        p.setCompositionMode(CM.CompositionMode_Plus)
        for dx, dy, s in ((0, 0, 3.4), (0, 40, 4.2), (-15, 18, 2.8), (15, 22, 2.4), (6, 29, 1.6)):
            x, y = x0 + dx, y0 + dy
            g = QRadialGradient(x, y, s * 4)
            g.setColorAt(0, QColor(255, 255, 255, 255))
            g.setColorAt(0.3, QColor(170, 215, 255, 150))
            g.setColorAt(1, QColor(100, 160, 255, 0))
            p.setPen(NOPEN)
            p.setBrush(g)
            p.drawEllipse(QPointF(x, y), s * 4, s * 4)
            p.setPen(QPen(QColor(210, 235, 255, 150), 1))
            p.drawLine(QPointF(x - s * 3.2, y), QPointF(x + s * 3.2, y))
            p.drawLine(QPointF(x, y - s * 3.2), QPointF(x, y + s * 3.2))

    def _labels(self, p, w, by):
        p.setCompositionMode(CM.CompositionMode_SourceOver)
        f = QFont("Consolas", 7)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 2)
        p.setFont(f)
        p.setPen(QColor(110, 175, 205, 150))
        y = by + 38
        for x, txt in ((w * 0.45, "SPIRAL GALAXY"), (w * 0.66, "PULSAR PSR B1919+21"),
                       (w * 0.865, "SINGULARITY"), (w * 0.30, "CRUX")):
            yy = y if "CRUX" not in txt else by + 12
            p.drawText(QRectF(x - 90, yy, 180, 12), Qt.AlignmentFlag.AlignCenter, txt)

    def _penguins(self, p, w, h):
        p.setCompositionMode(CM.CompositionMode_SourceOver)
        for i, fx in enumerate((0.585, 0.600, 0.775)):
            x = w * fx
            y = h - 17 + math.sin(self.t * 3 + i * 1.7) * 1.1
            s = 1.15 if i < 2 else 0.9
            p.save()
            p.translate(x, y)
            p.scale(s, s)
            p.rotate(math.sin(self.t * 3 + i * 1.7) * 3)
            p.setPen(NOPEN)
            p.setBrush(QColor(4, 8, 14))
            p.drawEllipse(QPointF(0, -8), 5, 9)
            p.drawEllipse(QPointF(0, -18), 3.6, 3.6)
            p.setBrush(QColor(225, 238, 250, 215))
            p.drawEllipse(QPointF(0.5, -7), 3, 6.6)
            p.setBrush(QColor(255, 170, 40))
            p.drawEllipse(QPointF(3.2, -17.6), 1.5, 0.8)
            p.restore()
