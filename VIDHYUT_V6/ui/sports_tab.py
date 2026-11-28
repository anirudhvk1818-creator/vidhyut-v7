"""SPORTS tab: log every day's sports + fitness, see totals, streak, 14-day chart, history and the full activity list."""
from datetime import date, timedelta

from PyQt6.QtCore import QDate, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import (QAbstractItemView, QComboBox, QDateEdit, QDoubleSpinBox, QGridLayout, QHBoxLayout,
                             QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton,
                             QSpinBox, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget)

from core import sports_store as sp
from core.events import bus

CYAN, GOLD, GREEN = QColor(60, 225, 245), QColor(255, 184, 0), "#19e68c"
SUBTABS_QSS = ("QTabWidget::pane{border:1px solid rgba(60,225,245,110);background:rgba(2,9,14,190);}"
               "QTabBar::tab{background:#06131b;color:#6f9ba5;padding:8px 10px;border:1px solid #17404a;letter-spacing:1px;font-size:10px;}"
               "QTabBar::tab:selected{color:#3ce1f5;border-bottom:2px solid #3ce1f5;background:#0b2630;}")
DAY_FMT = "%a %d %b %Y"


class BarChart(QWidget):
    """Tiny bar chart: [(label, value)] - the last bar (today) is gold."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.data = []
        self.setMinimumHeight(120)

    def set_data(self, data):
        self.data = data
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        if not self.data:
            return
        top, bottom = 16, 16
        mx = max([v for _, v in self.data] + [1])
        n = len(self.data)
        slot = w / n
        bw = max(4.0, slot * 0.6)
        f = QFont("Consolas", 7)
        p.setFont(f)
        p.setPen(QPen(QColor(60, 225, 245, 40), 1))
        p.drawLine(0, int(h - bottom), w, int(h - bottom))
        for i, (label, v) in enumerate(self.data):
            x = i * slot + (slot - bw) / 2
            bh = (h - top - bottom) * (v / mx)
            col = GOLD if i == n - 1 else CYAN
            c = QColor(col)
            c.setAlpha(210 if v else 50)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(c)
            p.drawRect(QRectF(x, h - bottom - max(bh, 2), bw, max(bh, 2)))
            p.setPen(QColor(150, 190, 200))
            if v:
                p.drawText(QRectF(i * slot, h - bottom - bh - 14, slot, 12), Qt.AlignmentFlag.AlignCenter, str(int(v)))
            p.setPen(QColor(100, 140, 150))
            p.drawText(QRectF(i * slot, h - bottom + 1, slot, 13), Qt.AlignmentFlag.AlignCenter, label)


class HBars(QWidget):
    """Horizontal bars with a text label on each: [(text, value)]."""
    ROW = 24

    def __init__(self, parent=None):
        super().__init__(parent)
        self.rows = []

    def set_rows(self, rows):
        self.rows = rows
        self.setFixedHeight(max(self.ROW, self.ROW * len(rows)))
        self.update()

    def paintEvent(self, _):
        if not self.rows:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        mx = max(v for _, v in self.rows) or 1
        p.setFont(QFont("Consolas", 9))
        for i, (text, v) in enumerate(self.rows):
            y = i * self.ROW
            r = QRectF(0, y + 2, self.width(), self.ROW - 4)
            bg = QColor(60, 225, 245, 22)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(bg)
            p.drawRect(r)
            fill = QColor(60, 225, 245, 120 if i else 170)
            p.setBrush(fill)
            p.drawRect(QRectF(0, y + 2, max(4.0, self.width() * v / mx), self.ROW - 4))
            p.setPen(QColor(230, 250, 255))
            p.drawText(r.adjusted(8, 0, -6, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)


class StatBox(QWidget):
    def __init__(self, key, parent=None):
        super().__init__(parent)
        self.setStyleSheet("QWidget#sb{border:1px solid rgba(60,225,245,70);background:rgba(3,14,20,140);}")
        self.setObjectName("sb")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 6, 10, 6)
        lay.setSpacing(0)
        k = QLabel(key)
        k.setStyleSheet("color:#5f8f9b;font-size:8px;letter-spacing:2px;border:none;")
        self.v = QLabel("—")
        self.v.setStyleSheet("color:#ffffff;font-size:20px;font-weight:700;border:none;")
        self.sub = QLabel("")
        self.sub.setStyleSheet("color:#3ce1f5;font-size:9px;border:none;")
        for w in (k, self.v, self.sub):
            lay.addWidget(w)

    def set(self, value, sub=""):
        self.v.setText(str(value))
        self.sub.setText(sub)


class SportsTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.day = date.today()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.tabs = QTabWidget()
        self.tabs.setStyleSheet(SUBTABS_QSS)
        self.tabs.tabBar().setExpanding(False)
        lay.addWidget(self.tabs)
        self.tabs.addTab(self._log_page(), "📝 LOG")
        self.tabs.addTab(self._stats_page(), "📊 STATS")
        self.tabs.addTab(self._history_page(), "🗓 HISTORY")
        self.tabs.addTab(self._library_page(), "📚 ALL SPORTS")
        self.tabs.currentChanged.connect(lambda _: self.refresh())
        bus.sports_changed.connect(self.refresh)
        self._load_day()

    # ================================================================== LOG page
    def _log_page(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(8)

        bar = QHBoxLayout()
        prev, nxt, today = QPushButton("◀"), QPushButton("▶"), QPushButton("TODAY")
        prev.setFixedWidth(40)
        nxt.setFixedWidth(40)
        prev.clicked.connect(lambda: self.set_day(self.day - timedelta(days=1)))
        nxt.clicked.connect(lambda: self.set_day(self.day + timedelta(days=1)))
        today.clicked.connect(lambda: self.set_day(date.today()))
        self.date_edit = QDateEdit()
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat("dddd, dd MMM yyyy")
        self.date_edit.setMaximumDate(QDate.currentDate().addDays(1))
        self.date_edit.dateChanged.connect(lambda q: self.set_day(date(q.year(), q.month(), q.day()), from_edit=True))
        bar.addWidget(prev)
        bar.addWidget(self.date_edit, 1)
        bar.addWidget(nxt)
        bar.addWidget(today)
        lay.addLayout(bar)

        self.totals = QLabel("")
        self.totals.setStyleSheet(f"color:{GREEN};font-size:12px;")
        self.totals.setWordWrap(True)
        lay.addWidget(self.totals)

        # --- add-activity form (two compact rows so it also fits the small window)
        r1 = QHBoxLayout()
        self.cat = QComboBox()
        self.cat.addItems(["🏅 SPORT", "💪 FITNESS"])
        self.cat.currentIndexChanged.connect(self._fill_activities)
        self.act = QComboBox()
        self.act.setEditable(True)
        self.act.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.act.setToolTip("Pick one or type your own activity name")
        self.act.setMaxVisibleItems(18)
        r1.addWidget(self.cat)
        r1.addWidget(self.act, 1)
        lay.addLayout(r1)
        r2 = QHBoxLayout()
        self.mins = QSpinBox()
        self.mins.setRange(1, 1440)
        self.mins.setValue(30)
        self.mins.setSuffix(" min")
        self.mins.setSingleStep(5)
        self.level = QComboBox()
        self.level.addItems(list(sp.INTENSITY))
        self.level.setCurrentText("Moderate")
        self.note = QLineEdit()
        self.note.setPlaceholderText("note: score, distance, reps … (optional)")
        self.note.returnPressed.connect(self.add_session)
        add = QPushButton("＋ ADD")
        add.setObjectName("gold")
        add.clicked.connect(self.add_session)
        for w, st in ((self.mins, 0), (self.level, 0), (self.note, 1), (add, 0)):
            r2.addWidget(w, st)
        lay.addLayout(r2)
        self._fill_activities()

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["ACTIVITY", "TYPE", "MIN", "LEVEL", "~KCAL", "NOTE"])
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        h.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        for c in (1, 2, 3, 4):
            h.setSectionResizeMode(c, QHeaderView.ResizeMode.ResizeToContents)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        lay.addWidget(self.table, 1)
        rm = QPushButton("DELETE SELECTED")
        rm.setObjectName("deny")
        rm.clicked.connect(self.delete_session)
        lay.addWidget(rm)

        # --- body metrics
        mh = QLabel("BODY & DAILY FITNESS")
        mh.setStyleSheet("color:#ffb800;letter-spacing:2px;font-weight:600;")
        lay.addWidget(mh)
        mg = QGridLayout()
        mg.setHorizontalSpacing(8)
        mg.setVerticalSpacing(6)
        self.weight = QDoubleSpinBox()
        self.weight.setRange(0, 300)
        self.weight.setDecimals(1)
        self.weight.setSingleStep(0.1)
        self.weight.setSpecialValueText("—")
        self.steps = QSpinBox()
        self.steps.setRange(0, 200000)
        self.steps.setSingleStep(500)
        self.steps.setSpecialValueText("—")
        self.sleep = QDoubleSpinBox()
        self.sleep.setRange(0, 24)
        self.sleep.setSingleStep(0.5)
        self.sleep.setDecimals(1)
        self.sleep.setSpecialValueText("—")
        self.water = QSpinBox()
        self.water.setRange(0, 40)
        self.water.setSpecialValueText("—")
        for r, c, text, w in ((0, 0, "WEIGHT kg", self.weight), (0, 2, "STEPS", self.steps),
                              (1, 0, "SLEEP hours", self.sleep), (1, 2, "WATER glasses", self.water)):
            lab = QLabel(text)
            lab.setStyleSheet("color:#6f98a3;font-size:9px;letter-spacing:1px;")
            mg.addWidget(lab, r, c)
            mg.addWidget(w, r, c + 1)
        save = QPushButton("SAVE")
        save.setObjectName("approve")
        save.clicked.connect(self.save_metrics)
        mg.addWidget(save, 0, 4, 2, 1)
        mg.setColumnStretch(1, 1)
        mg.setColumnStretch(3, 1)
        lay.addLayout(mg)
        return page

    def _fill_activities(self):
        cat = "SPORT" if self.cat.currentIndex() == 0 else "FITNESS"
        cur = self.act.currentText()
        self.act.clear()
        self.act.addItems(sp.activities(cat))
        self.act.setCurrentText(cur if cur and sp.find_activity(cur)[1] == cat else sp.activities(cat)[0])

    def pick_activity(self, name):
        """Used by the ALL SPORTS list: put an activity into the form and jump to LOG."""
        n, cat, _ = sp.find_activity(name)
        self.cat.setCurrentIndex(0 if cat == "SPORT" else 1)
        self.act.setCurrentText(n)
        self.tabs.setCurrentIndex(0)
        self.mins.setFocus()

    # ================================================================== STATS page
    def _stats_page(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(8)
        grid = QGridLayout()
        grid.setSpacing(8)
        self.s_today, self.s_week = StatBox("TODAY"), StatBox("LAST 7 DAYS")
        self.s_days, self.s_streak = StatBox("ACTIVE DAYS (7D)"), StatBox("STREAK")
        self.s_kcal, self.s_weight = StatBox("~KCAL (7D)"), StatBox("WEIGHT")
        for i, b in enumerate((self.s_today, self.s_week, self.s_days, self.s_streak, self.s_kcal, self.s_weight)):
            grid.addWidget(b, i // 3, i % 3)
        lay.addLayout(grid)
        h = QLabel("MINUTES PER DAY — LAST 14 DAYS")
        h.setStyleSheet("color:#ffb800;letter-spacing:2px;font-weight:600;")
        lay.addWidget(h)
        self.chart = BarChart()
        self.chart.setFixedHeight(150)
        lay.addWidget(self.chart)
        h2 = QLabel("MOST PLAYED / DONE — LAST 30 DAYS")
        h2.setStyleSheet("color:#ffb800;letter-spacing:2px;font-weight:600;")
        lay.addWidget(h2)
        self.top = HBars()
        lay.addWidget(self.top)
        self.top_empty = QLabel("No data yet — log your first activity in LOG.")
        self.top_empty.setStyleSheet("color:#648f9b;")
        lay.addWidget(self.top_empty)
        lay.addStretch(1)
        return page

    # ================================================================== HISTORY page
    def _history_page(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(10, 10, 10, 10)
        tip = QLabel("Double-click a day to open it in LOG.")
        tip.setStyleSheet("color:#7fa3b8;")
        lay.addWidget(tip)
        self.hist = QTableWidget(0, 5)
        self.hist.setHorizontalHeaderLabels(["DATE", "MIN", "~KCAL", "ACTIVITIES", "BODY"])
        hh = self.hist.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        for c in (0, 1, 2):
            hh.setSectionResizeMode(c, QHeaderView.ResizeMode.ResizeToContents)
        self.hist.verticalHeader().setVisible(False)
        self.hist.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.hist.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.hist.cellDoubleClicked.connect(self._open_hist_day)
        lay.addWidget(self.hist, 1)
        return page

    def _open_hist_day(self, row, _col):
        it = self.hist.item(row, 0)
        if it:
            self.set_day(date.fromisoformat(it.data(Qt.ItemDataRole.UserRole)))
            self.tabs.setCurrentIndex(0)

    # ================================================================== LIBRARY page
    def _library_page(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(10, 10, 10, 10)
        tip = QLabel(f"{len(sp.SPORTS)} sports  ·  {len(sp.FITNESS)} fitness activities.  "
                     "Double-click one to log it. You can also type any new name in LOG.")
        tip.setWordWrap(True)
        tip.setStyleSheet("color:#7fa3b8;")
        lay.addWidget(tip)
        self.search = QLineEdit()
        self.search.setPlaceholderText("🔎 search sport / exercise …")
        self.search.textChanged.connect(self._filter_library)
        lay.addWidget(self.search)
        self.lib = QListWidget()
        for head, items in (("🏅  SPORTS", sp.SPORTS), ("💪  FITNESS", sp.FITNESS)):
            hi = QListWidgetItem(head)
            hi.setFlags(Qt.ItemFlag.NoItemFlags)
            hi.setForeground(QColor(255, 184, 0))
            self.lib.addItem(hi)
            for name, met in items:
                it = QListWidgetItem("      " + name)
                it.setData(Qt.ItemDataRole.UserRole, name)
                self.lib.addItem(it)
        self.lib.itemDoubleClicked.connect(lambda it: it.data(Qt.ItemDataRole.UserRole) and self.pick_activity(
            it.data(Qt.ItemDataRole.UserRole)))
        lay.addWidget(self.lib, 1)
        return page

    def _filter_library(self, text):
        t = text.strip().lower()
        for i in range(self.lib.count()):
            it = self.lib.item(i)
            name = it.data(Qt.ItemDataRole.UserRole)
            it.setHidden(bool(t) and (name is None or t not in name.lower()))

    # ================================================================== behaviour
    @property
    def iso(self):
        return self.day.isoformat()

    def set_day(self, d, from_edit=False):
        if d > date.today() + timedelta(days=1):
            d = date.today()
        self.day = d
        if not from_edit:
            self.date_edit.blockSignals(True)
            self.date_edit.setDate(QDate(d.year, d.month, d.day))
            self.date_edit.blockSignals(False)
        self._load_day()

    def _load_day(self):
        self.date_edit.blockSignals(True)
        self.date_edit.setDate(QDate(self.day.year, self.day.month, self.day.day))
        self.date_edit.blockSignals(False)
        self._load_metrics()
        self.refresh()

    def _load_metrics(self):
        m = sp.get_day(self.iso)["metrics"]
        self.weight.setValue(float(m.get("weight", 0)))
        self.steps.setValue(int(m.get("steps", 0)))
        self.sleep.setValue(float(m.get("sleep", 0)))
        self.water.setValue(int(m.get("water", 0)))

    def refresh(self):
        """Redraw whatever page is visible (called on every data change; cheap)."""
        i = self.tabs.currentIndex()
        if i == 0:
            self._refresh_log()
        elif i == 1:
            self._refresh_stats()
        elif i == 2:
            self._refresh_history()

    def _refresh_log(self):
        if not any(w.hasFocus() for w in (self.weight, self.steps, self.sleep, self.water)):
            self._load_metrics()                      # e.g. the chat assistant logged today's weight
        d = sp.get_day(self.iso)
        w = sp.latest_weight(self.iso)
        self.table.setRowCount(len(d["sessions"]))
        for r, s in enumerate(d["sessions"]):
            vals = [s["activity"], "SPORT" if s["category"] == "SPORT" else "FITNESS", str(s["minutes"]), s["intensity"],
                    str(sp.calories(s["activity"], s["minutes"], s["intensity"], w)), s.get("note", "")]
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v)
                it.setData(Qt.ItemDataRole.UserRole, s["id"])
                if c == 1:
                    it.setForeground(QColor(255, 184, 0) if v == "SPORT" else QColor(25, 230, 140))
                self.table.setItem(r, c, it)
        t = sp.day_totals(self.iso)
        label = "TODAY" if self.day == date.today() else self.day.strftime(DAY_FMT).upper()
        if t["sessions"]:
            self.totals.setText(f"{label}:  {t['minutes']} min  ·  {t['sessions']} session(s)  ·  ~{t['kcal']} kcal"
                                f"   (sport {t['sport_min']} · fitness {t['fit_min']})")
        else:
            self.totals.setText(f"{label}:  nothing logged yet — add your first activity below")

    def _refresh_stats(self):
        days = sp.last_days(7)
        today_t = sp.day_totals(date.today().isoformat())
        self.s_today.set(f"{today_t['minutes']} min", f"{today_t['sessions']} session(s)")
        self.s_week.set(f"{sum(m for _, m in days)} min", f"avg {sum(m for _, m in days) // 7} / day")
        active = sum(1 for _, m in days if m)
        self.s_days.set(f"{active} / 7")
        st = sp.streak()
        self.s_streak.set(f"{st} day{'s' if st != 1 else ''}", "🔥 keep going" if st >= 3 else "")
        self.s_kcal.set(sum(sp.day_totals(d)["kcal"] for d, _ in days))
        wc = sp.weight_change(30)
        if wc:
            self.s_weight.set(f"{wc[0]} kg", f"{wc[1]:+} kg in 30 days")
        else:
            self.s_weight.set("—", "log it in LOG")
        d14 = sp.last_days(14)
        self.chart.set_data([(date.fromisoformat(d).strftime("%d"), m) for d, m in d14])
        top = sp.top_activities(30, 6)
        self.top.set_rows([(f"{a}  —  {m} min  ({c}×)", m) for a, m, c in top])
        self.top.setVisible(bool(top))
        self.top_empty.setVisible(not top)

    def _refresh_history(self):
        data = sp.all_days()
        days = sorted(data, reverse=True)[:60]
        self.hist.setRowCount(len(days))
        for r, day in enumerate(days):
            t = sp.day_totals(day, data)
            d = data[day]
            m = d.get("metrics") or {}
            body = "  ".join(f"{k}:{v}" for k, v in m.items())
            what = ", ".join(f"{s['activity']} {s['minutes']}m" for s in d.get("sessions", []))
            for c, v in enumerate([date.fromisoformat(day).strftime(DAY_FMT), str(t["minutes"]), str(t["kcal"]), what, body]):
                it = QTableWidgetItem(v)
                it.setData(Qt.ItemDataRole.UserRole, day)
                self.hist.setItem(r, c, it)

    def add_session(self):
        name = self.act.currentText().strip()
        if not name:
            return
        sp.add_session(self.iso, name, self.mins.value(), self.level.currentText(), self.note.text(),
                       "SPORT" if self.cat.currentIndex() == 0 else "FITNESS")
        self.note.clear()

    def delete_session(self):
        r = self.table.currentRow()
        it = self.table.item(r, 0) if r >= 0 else None
        if it:
            sp.delete_session(self.iso, it.data(Qt.ItemDataRole.UserRole))

    def save_metrics(self):
        sp.set_metrics(self.iso, weight=self.weight.value(), steps=self.steps.value(), sleep=self.sleep.value(),
                       water=self.water.value())
