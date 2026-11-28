import html
import os
import re
import socket
import threading
import time
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QFont, QKeySequence, QShortcut, QTextCursor
from PyQt6.QtWidgets import (QButtonGroup, QHBoxLayout, QLabel, QMainWindow, QMenu, QMessageBox,
                             QPushButton, QStackedWidget, QTextBrowser, QVBoxLayout, QWidget, QFileDialog)

from core import config, lock, memory, quick_commands
from core import custom_tabs as ctabs
from core.events import bus
from core.gemini_engine import engine
from core.worker import Worker
from core.performance import ANIMATION_INTERVAL_MS, LOW_POWER_MODE
from ui.accounts_tab import AccountsTab
from ui.approval_dialog import ApprovalDialog
from ui.attractor import AttractorWidget
from ui.core_widget import CoreWidget
from ui.cosmos import CosmosBackground
from ui.hud import HudCard, RadarWidget, SpectrumBars, StatBar
from ui.memory_tab import MemoryTab
from ui.live_hub import LiveHub, ConsoleDashboard
from ui.time_core import TimeCore, MiniTimeCore
from ui.command_box import CommandBox
from ui.voice_input import VoiceInput
from ui.wifi_radar import WifiRadar
from ui.lock_dialog import PasswordDialog
from ui.settings_tab import SettingsTab
from ui.sports_tab import SportsTab
from ui.image_studio import ImageStudio
from ui.custom_tab import CustomTab, NewTabDialog
from ui.dev_tab import DevTab
from ui.terminal_tab import TerminalTab
from ui.v6_dashboard import V6Dashboard
from ui.tts import Speaker
from ui.floating_assistant import FloatingAssistant

try:
    import psutil
except Exception:  # noqa
    psutil = None

BOOT = ["Initialising neural core …", "Calibrating singularity drive …", "Locking onto pulsar PSR B1919+21 …",
        "Mapping spiral arms …", "Aurora Australis uplink: ONLINE"]
LOCKED_TABS = {3: "ACCOUNTS", 4: "MEMORY", 5: "SETTINGS"}      # tabs behind the password
SPORTS_IDX = 6                                                  # fixed SPORTS tab (stack index)
IMAGE_STUDIO_IDX = 7                                             # Cloudflare Workers AI image workspace
DEV_IDX = 8                                                      # Dev Agent (code scan / fix / backups / tests)
V6_IDX = 9                                                       # V6 control center
TERMINAL_IDX = 10                                                # built-in CMD-style terminal
MORE_ID = 100                                                   # nav id of the MORE ▾ dropdown (user-made tabs live there)
NAV = (("CONSOLE", 0), ("LIVE HUB", 1), ("SPORTS", SPORTS_IDX), ("TIME CORE", 2), ("ACCOUNTS", 3), ("MEMORY", 4),
       ("SETTINGS", 5), ("IMAGE STUDIO", IMAGE_STUDIO_IDX), ("DEV AGENT", DEV_IDX), ("V6 CONTROL", V6_IDX), ("TERMINAL", TERMINAL_IDX))
PILL = {"idle": "●  AWAITING COMMAND …", "thinking": "●  PROCESSING …", "speaking": "●  TRANSMITTING …"}
CHIPS = [("📧 Mail check", "Mere unread emails check karo"), ("🔎 Web search", "Internet par search karo: "),
         ("🎨 Image banao", "Ek image banao: "), ("⬇ Video download", "Is link ka video download karo: "),
         ("📅 Schedule", "Aaj ka calendar schedule batao")]


def to_html(text: str) -> str:
    t = html.escape(text)
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"(https?://[^\s<]+)", r'<a style="color:#3ce1f5" href="\1">\1</a>', t)
    return t.replace("\n", "<br>")


class MainWindow(QMainWindow):
    _net = pyqtSignal(bool)

    def __init__(self):
        super().__init__()
        self.setWindowTitle("VIDHYUT V6")
        scr = self.screen().availableGeometry() if self.screen() else None
        self.resize(min(1380, scr.width() - 30), min(880, scr.height() - 50)) if scr else self.resize(1280, 800)
        self.setMinimumSize(1280, 720)           # narrower than this the top navigation bar gets clipped
        self.worker, self.speaker = Worker(), Speaker()
        self._tw, self._speaking, self._net_ok = None, False, True
        self.custom = {}                                # custom tab id -> (HudCard, CustomTab)
        self._tw_timer = QTimer(self)
        self._tw_timer.timeout.connect(self._tw_tick)

        self.bg = CosmosBackground()
        self.bg.obj_y = 96
        self.setCentralWidget(self.bg)
        root = QVBoxLayout(self.bg)
        root.setContentsMargins(16, 8, 16, 0)
        root.setSpacing(8)
        root.addWidget(self._topbar())
        strip = QWidget()
        strip.setFixedHeight(80)                       # cosmos objects (galaxy / pulsar / black hole) live here
        strip_l = QHBoxLayout(strip)
        strip_l.setContentsMargins(0, 2, 0, 2)
        self.wifi_radar = WifiRadar()                  # top-left corner: nearby Wi-Fi networks on a radar
        strip_l.addWidget(self.wifi_radar, 0, Qt.AlignmentFlag.AlignTop)
        strip_l.addStretch(1)
        root.addWidget(strip)

        body = QHBoxLayout()
        body.setSpacing(12)
        body.addLayout(self._left(), 0)
        body.addWidget(self._center(), 1)
        body.addLayout(self._right(), 0)
        root.addLayout(body, 1)
        foot = QWidget()
        foot.setFixedHeight(CosmosBackground.FOOTER_H)
        root.addWidget(foot)

        self.bg.register(self.core, self.wave_small, self.wave_big, self.wave_big2, self.radar, self.attractor, self.wifi_radar,
                         *self.cards, *self.bars)

        bus.status.connect(self._on_status)
        bus.notice.connect(lambda t: (self.say(t, "SYSTEM", "#5f95b0"), self.log(t, "#ffb800")))
        bus.reply_ready.connect(self.on_reply)
        bus.quick_reply.connect(self.on_quick_reply)
        bus.approval_requested.connect(self.on_approval)
        bus.image.connect(self.on_image)
        bus.memory_changed.connect(self._refresh_hud)
        bus.accounts_changed.connect(self._refresh_hud)
        self.speaker.speaking_changed.connect(self._on_speaking)
        bus.ui_command.connect(self._on_ui_command)
        bus.tabs_changed.connect(self._sync_custom)
        self._sync_custom()                             # tabs saved in earlier sessions
        self.voice = VoiceInput(self)
        self.floating_assistant = FloatingAssistant()
        self.floating_assistant.ask_requested.connect(self._ask_about_desktop)
        self.floating_assistant.open_requested.connect(self._restore_from_floating)
        self.voice.state_changed.connect(self._voice_state)
        self.voice.level.connect(self._voice_level)
        self.voice.heard.connect(self._voice_heard)
        self.voice.failed.connect(lambda m: (self.say(m, "SYSTEM", "#ff8a65"), self.log(m, "#ffb800")))
        QShortcut(QKeySequence("Ctrl+M"), self, activated=self.toggle_mic)
        self._net.connect(self._set_net)

        t = QTimer(self)
        t.timeout.connect(self._tick_hud)
        t.start(1000)
        self._tick_hud()
        self._lock_timer = QTimer(self)
        self._lock_timer.timeout.connect(self._lock_watch)
        self._lock_timer.start(5000)
        self._reminder_timer = QTimer(self)
        self._reminder_timer.timeout.connect(self._check_due_reminders)
        self._reminder_timer.start(15000)
        QTimer.singleShot(1200, self._check_due_reminders)
        threading.Thread(target=self._net_loop, daemon=True).start()
        self._boot_i = 0
        QTimer.singleShot(300, self._boot)

    def changeEvent(self, e):
        """Minimised window = stop the background animation (saves CPU / battery)."""
        super().changeEvent(e)
        if e.type() == e.Type.WindowStateChange:
            if self.isMinimized():
                self.bg.timer.stop()
                if hasattr(self, "floating_assistant"):
                    self.floating_assistant.show_dock()
            else:
                if not self.bg.timer.isActive():
                    self.bg.timer.start(ANIMATION_INTERVAL_MS)
                if hasattr(self, "floating_assistant"):
                    self.floating_assistant.hide_all()

    # ------------------------------------------------------------ layout
    def _topbar(self):
        w = QWidget()
        w.setFixedHeight(40)
        h = QHBoxLayout(w)
        h.setContentsMargins(4, 0, 4, 0)
        logo = QLabel("◈")
        logo.setObjectName("logo")
        tb = QVBoxLayout()
        tb.setSpacing(0)
        a, b = QLabel("VIDHYUT"), QLabel("PERSONAL AI · NEURAL INTERFACE")
        a.setObjectName("appTitle")
        b.setObjectName("appSub")
        tb.addWidget(a)
        tb.addWidget(b)
        h.addWidget(logo)
        h.addLayout(tb)
        h.addStretch(2)
        for key, attr, init in (("SYSTEM STATUS", "lbl_status", "●  OPTIMAL"), ("LOCAL TIME", "lbl_time", "--:--:--")):
            col = QVBoxLayout()
            col.setSpacing(0)
            k, v = QLabel(key), QLabel(init)
            k.setObjectName("topKey")
            v.setObjectName("topVal")
            col.addWidget(k)
            col.addWidget(v)
            setattr(self, attr, v)
            h.addLayout(col)
            h.addSpacing(16)
        h.addStretch(2)
        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        for name, i in NAV:
            btn = QPushButton(name)
            btn.setObjectName("nav")
            btn.setCheckable(True)
            btn.setChecked(i == 0)
            btn.clicked.connect(lambda _, idx=i: self._goto(idx))
            self.nav_group.addButton(btn, i)
            h.addWidget(btn)
        # MORE ▾ : every tab VIDHYUT (or you) creates later lives in this dropdown
        self.more_btn = QPushButton("MORE ▾")
        self.more_btn.setObjectName("nav")
        self.more_btn.setToolTip("Your own tabs (e.g. Logins). Ask VIDHYUT: “logins naam ka tab banao”.")
        self.more_menu = QMenu(self.more_btn)
        self.more_menu.aboutToShow.connect(self._rebuild_more_menu)
        self.more_btn.setMenu(self.more_menu)
        h.addWidget(self.more_btn)
        h.addSpacing(10)
        self.user_chip = QPushButton(f"👤 {config.get('user_name').upper()}")
        self.user_chip.setObjectName("userChip")
        self.user_chip.clicked.connect(lambda: self._goto(5))
        h.addWidget(self.user_chip)
        return w

    def _goto(self, i):
        """Switch tab. ACCOUNTS / MEMORY / SETTINGS first ask for the password (set one on first use)."""
        if i in LOCKED_TABS and not self._unlock_for(LOCKED_TABS[i]):
            self._set_nav(self._current_nav_id())
            return
        self.stack.setCurrentIndex(i)
        self._set_nav(i)
        if i == TERMINAL_IDX:
            self.terminal_tab.focus_input()

    def _unlock(self, i):
        return self._unlock_for(LOCKED_TABS[i])

    def _unlock_for(self, name):
        if lock.is_unlocked():
            lock.touch()
            return True
        mode = "unlock" if lock.is_set() else "setup"
        ok = PasswordDialog(mode, name, self).exec() == PasswordDialog.DialogCode.Accepted
        if ok:
            self.log(f"{name} unlocked", "#19e68c")
        return ok

    # ---- nav highlight (built-in buttons are an exclusive group; MORE ▾ is lit while a custom tab is open)
    def _current_nav_id(self):
        i = self.stack.currentIndex()
        return i if i <= TERMINAL_IDX else MORE_ID

    def _set_nav(self, nav_id):
        self.nav_group.setExclusive(False)
        for b in self.nav_group.buttons():
            b.setChecked(self.nav_group.id(b) == nav_id)
        self.nav_group.setExclusive(True)
        self.more_btn.setProperty("active", nav_id == MORE_ID)
        st = self.more_btn.style()
        st.unpolish(self.more_btn)
        st.polish(self.more_btn)

    # ---- protected pages: ACCOUNTS / MEMORY / SETTINGS and every custom tab whose lock is ON
    def _on_protected_page(self):
        if self.stack.currentIndex() in LOCKED_TABS:
            return True
        cur = self.stack.currentWidget()
        for tid, (card, _w) in self.custom.items():
            if card is cur:
                t = ctabs.get_tab(tid)
                return bool(t and t["locked"])
        return False

    def lock_now(self):
        """Lock immediately; if a protected tab is open, return to the console."""
        lock.lock_now()
        if self._on_protected_page():
            self._goto(0)
        self.log("Protected tabs locked", "#ffb800")

    def _lock_watch(self):
        """Every few seconds: auto-lock when the idle time is over (also kicks you out of a protected tab)."""
        if not lock.is_set():
            return
        if self._on_protected_page():
            if not lock.is_unlocked():
                self.lock_now()
                self.say("Security: protected tabs auto-locked.", "SYSTEM", "#5f95b0")
            elif self.isActiveWindow():
                lock.touch()          # you are working inside the tab -> keep it unlocked

    # ------------------------------------------------------------ custom tabs (MORE ▾)
    def _sync_custom(self):
        """Create / remove the pages of user-made tabs so they match custom_tabs.json, then rebuild the menu."""
        tabs = ctabs.list_tabs()
        ids = {t["id"] for t in tabs}
        for tid in list(self.custom):
            if tid not in ids:
                card, _w = self.custom.pop(tid)
                if self.stack.currentWidget() is card:
                    self._goto(0)
                self.stack.removeWidget(card)
                if card in self.bg.animated:
                    self.bg.animated.remove(card)
                card.deleteLater()
        for t in tabs:
            if t["id"] not in self.custom:
                card = HudCard(f"{t['icon']}  {t['name'].upper()}", "CUSTOM TAB")
                w = CustomTab(t["id"], self.set_tab_lock, self.delete_custom_tab)
                card.body.addWidget(w, 1)
                self.stack.addWidget(card)
                self.bg.register(card)
                self.custom[t["id"]] = (card, w)
        self._rebuild_more_menu()

    def _rebuild_more_menu(self):
        tabs = ctabs.list_tabs()
        m = self.more_menu
        m.clear()
        for t in tabs:
            a = m.addAction(f"{'🔒' if t['locked'] else t['icon']}   {t['name']}")
            a.triggered.connect(lambda _=False, tid=t["id"]: self._open_custom(tid))
        if tabs:
            m.addSeparator()
            sub = m.addMenu("🔒   Lock a tab (tick = locked)")
            for t in tabs:
                a = sub.addAction(f"{t['icon']}   {t['name']}")
                a.setCheckable(True)
                a.setChecked(t["locked"])
                a.triggered.connect(lambda checked, tid=t["id"]: self.set_tab_lock(tid, checked))
            m.addSeparator()
        else:
            hint = m.addAction("No custom tabs yet — ask VIDHYUT or press ＋ New tab")
            hint.setEnabled(False)
            m.addSeparator()
        m.addAction("＋   New tab …").triggered.connect(self.new_tab_dialog)
        self.more_btn.setText(f"MORE ▾  {len(tabs)}" if tabs else "MORE ▾")

    def _open_custom(self, tid):
        t = ctabs.get_tab(tid)
        entry = self.custom.get(tid)
        if not t or not entry:
            return
        if t["locked"] and not self._unlock_for(t["name"]):
            self._set_nav(self._current_nav_id())
            return
        self.stack.setCurrentWidget(entry[0])
        self._set_nav(MORE_ID)

    def set_tab_lock(self, tid, want_locked):
        """Turn the password lock of one custom tab ON / OFF (asks for the password where needed)."""
        t = ctabs.get_tab(tid)
        if not t:
            return False
        if want_locked:
            if not lock.is_set() and PasswordDialog("setup", t["name"], self).exec() != PasswordDialog.DialogCode.Accepted:
                return False
            ctabs.set_locked(tid, True)
            self.log(f"{t['name']} locked", "#ffb800")
        else:
            if lock.is_set():
                d = PasswordDialog("unlock", f"removing the lock from {t['name']}", self)
                d.ok.setText("REMOVE LOCK")
                if d.exec() != PasswordDialog.DialogCode.Accepted:
                    return False
            ctabs.set_locked(tid, False)
            self.log(f"{t['name']} unlocked (lock removed)", "#19e68c")
        return True

    def delete_custom_tab(self, tid):
        t = ctabs.get_tab(tid)
        if t and ctabs.delete_tab(tid):
            self.log(f"tab deleted: {t['name']}", "#ff8a65")

    def new_tab_dialog(self):
        d = NewTabDialog(self)
        if not d.exec():
            return
        try:
            tab = ctabs.create_tab(**d.result_args())
        except ValueError as e:
            QMessageBox.warning(self, "VIDHYUT", str(e))
            return
        self.log(f"tab created: {tab['name']}", "#19e68c")
        self._open_custom(tab["id"])

    def _left(self):
        col = QVBoxLayout()
        col.setSpacing(12)
        self.cards, self.bars = [], []
        c1 = HudCard("AI CORE", "NEURAL-LINK")
        row = QHBoxLayout()
        self.lat = QLabel("—")
        self.lat.setObjectName("bigNum")
        u = QLabel("SEC  REPLY TIME")
        u.setObjectName("bigUnit")
        row.addWidget(self.lat)
        row.addWidget(u, 0, Qt.AlignmentFlag.AlignBottom)
        row.addStretch()
        c1.body.addLayout(row)
        self.wave_small = SpectrumBars(30)
        self.wave_small.setFixedHeight(46)
        c1.body.addWidget(self.wave_small)
        mrow = QHBoxLayout()
        self.mini_model, self.mini_voice = self._mini("MODEL", "—"), self._mini("VOICE", "ON")
        mrow.addWidget(self.mini_model[0])
        mrow.addWidget(self.mini_voice[0])
        c1.body.addLayout(mrow)
        c2 = HudCard("SYSTEM RESOURCES", "MONITOR")
        self.bar_cpu, self.bar_mem, self.bar_disk = StatBar("CPU LOAD"), StatBar("MEMORY"), StatBar("STORAGE")
        for b in (self.bar_cpu, self.bar_mem, self.bar_disk):
            c2.body.addWidget(b)
        c2.body.addStretch()
        c3 = HudCard("NETWORK", "UPLINK")
        self.radar = RadarWidget()
        c3.body.addWidget(self.radar, 1)
        self.net_lbl = QLabel("ONLINE")
        self.net_lbl.setObjectName("miniVal")
        self.net_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        c3.body.addWidget(self.net_lbl)
        for c in (c1, c2, c3):
            c.setFixedWidth(292)
            col.addWidget(c, 1 if c is c3 else 0)
        self.cards += [c1, c2, c3]
        self.bars += [self.bar_cpu, self.bar_mem, self.bar_disk]
        return col

    def _mini(self, key, val):
        f = QWidget()
        f.setObjectName("miniBox")
        f.setStyleSheet("QWidget#miniBox{border:1px solid rgba(60,225,245,70);background:rgba(3,14,20,140);}")
        l = QVBoxLayout(f)
        l.setContentsMargins(8, 5, 8, 5)
        l.setSpacing(0)
        k, v = QLabel(key), QLabel(val)
        k.setObjectName("miniKey")
        v.setObjectName("miniVal")
        l.addWidget(k)
        l.addWidget(v)
        return f, v

    def _right(self):
        col = QVBoxLayout()
        col.setSpacing(12)
        c1 = HudCard("ARC REACTOR STATUS", "POWER")
        self.bar_pow, self.bar_stab = StatBar("POWER CORE"), StatBar("STABILITY")
        self.bar_pow.set(0.98, "98%")
        self.bar_stab.set(1.0, "100%")
        c1.body.addWidget(self.bar_pow)
        c1.body.addWidget(self.bar_stab)
        k = QLabel("SYSTEM CONTROLS")
        k.setObjectName("miniKey")
        c1.body.addWidget(k)
        brow = QHBoxLayout()
        self.btn_mute = self._hbtn("🔊", "Voice on / off", self.toggle_mute)
        for icon, tip, fn in (("🧹", "Clear chat view", lambda: self.chat.clear()),
                              ("⏹", "Stop speaking", self.speaker.stop), ("⏻", "Exit VIDHYUT", self.close)):
            brow.addWidget(self._hbtn(icon, tip, fn))
        brow.insertWidget(0, self.btn_mute)
        brow.insertWidget(1, self._hbtn("🔒", "Lock ACCOUNTS / MEMORY / SETTINGS and your locked tabs now", self.lock_now))
        c1.body.addLayout(brow)

        c2 = HudCard("SYSTEM LOG", "LIVE FEED")
        self.logv = QTextBrowser()
        self.logv.setObjectName("log")
        self.logv.document().setMaximumBlockCount(160)
        c2.body.addWidget(self.logv, 1)
        self.term = QLabel(">_ idle")
        self.term.setStyleSheet("border:1px solid rgba(60,225,245,90); background:rgba(2,9,14,170); padding:6px;"
                                "color:#3ce1f5; font-size:10px;")
        self.term.setWordWrap(True)
        c2.body.addWidget(self.term)

        c3 = HudCard("STRANGE ATTRACTOR", "LORENZ")
        self.attractor = AttractorWidget()
        c3.body.addWidget(self.attractor, 1)
        for c in (c1, c2, c3):
            c.setFixedWidth(292)
        col.addWidget(c1, 0)
        col.addWidget(c2, 1)
        col.addWidget(c3, 0)
        c3.setFixedHeight(150)
        self.cards += [c1, c2, c3]
        self.bars += [self.bar_pow, self.bar_stab]
        return col

    @staticmethod
    def _hbtn(icon, tip, fn):
        b = QPushButton(icon)
        b.setObjectName("hudbtn")
        b.setToolTip(tip)
        b.clicked.connect(fn)
        return b

    def _center(self):
        self.stack = QStackedWidget()
        home = QWidget()
        hl = QVBoxLayout(home)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(8)
        self.core = CoreWidget()
        self.core.setMinimumSize(170, 150)
        self.core.setMaximumWidth(224)
        # Mini TIME CORE panel in the top-left corner of the console (click -> full TIME CORE tab)
        self.mini_time = MiniTimeCore()
        self.mini_time.clicked.connect(lambda: self._goto(2))
        left_top = QWidget()
        left_top.setFixedWidth(224)
        left_top_layout = QVBoxLayout(left_top)
        left_top_layout.setContentsMargins(0, 0, 0, 0)
        left_top_layout.setSpacing(6)
        left_top_layout.addWidget(self.mini_time, 0)
        left_top_layout.addWidget(self.core, 1)
        self.console_dashboard = ConsoleDashboard()
        console_top = QWidget()
        console_top_layout = QHBoxLayout(console_top)
        console_top_layout.setContentsMargins(0, 0, 0, 0)
        console_top_layout.setSpacing(8)
        console_top_layout.addWidget(left_top, 0)
        console_top_layout.addWidget(self.console_dashboard, 1)
        hl.addWidget(console_top, 5)
        card = HudCard("CONSOLE", "VIDHYUT-LINK")
        self.chat = QTextBrowser()
        self.chat.setOpenExternalLinks(True)
        # Font / size / colour / style come from SETTINGS -> CHAT LOOK (see apply_chat_style)
        self.chat.setFont(QFont("Consolas", 12))
        self.apply_chat_style()
        # breathing room between messages (Qt CSS: margins only, no line-height)
        self.chat.document().setDefaultStyleSheet("p { margin-top: 3px; margin-bottom: 9px; }")
        card.body.addWidget(self.chat, 1)
        card.setMinimumHeight(170)
        hl.addWidget(card, 4)
        self.cards.append(card)
        crow = QHBoxLayout()
        for label, tpl in CHIPS:
            b = QPushButton(label)
            b.setObjectName("chip")
            b.clicked.connect(lambda _, t=tpl: (self.input.setText(t), self.input.setFocus()))
            crow.addWidget(b)
        crow.addStretch()
        hl.addLayout(crow)
        prow = QHBoxLayout()
        self.wave_big = SpectrumBars(40)
        self.wave_big.setFixedSize(150, 28)
        self.pill = QLabel(PILL["idle"])
        self.pill.setObjectName("pill")
        self.wave_big2 = SpectrumBars(40)
        self.wave_big2.setFixedSize(150, 28)
        prow.addStretch()
        prow.addWidget(self.wave_big)
        prow.addWidget(self.pill)
        prow.addWidget(self.wave_big2)
        prow.addStretch()
        hl.addLayout(prow)
        self.attachments = []
        arow = QHBoxLayout()
        self.attach_btn = QPushButton("＋ ATTACH")
        self.attach_btn.setObjectName("chip")
        self.attach_btn.setToolTip("Attach PDF, image, video, text or document files")
        self.attach_btn.clicked.connect(self.pick_attachments)
        self.attach_label = QLabel("NO FILES ATTACHED")
        self.attach_label.setStyleSheet("color:#648f9b;font-size:9px;letter-spacing:1px;")
        self.attach_label.setToolTip("Selected files will be sent with your message")
        self.clear_attach_btn = QPushButton("✕")
        self.clear_attach_btn.setObjectName("chip")
        self.clear_attach_btn.setToolTip("Remove all attachments")
        self.clear_attach_btn.clicked.connect(self.clear_attachments)
        arow.addWidget(self.attach_btn)
        self.screen_btn = QPushButton("▣ SCREEN CAPTURE")
        self.screen_btn.setObjectName("chip")
        self.screen_btn.setToolTip("Capture your current screen and attach it so VIDHYUT can understand it")
        self.screen_btn.clicked.connect(self.capture_screen)
        arow.addWidget(self.screen_btn)
        arow.addWidget(self.attach_label, 1)
        arow.addWidget(self.clear_attach_btn)
        hl.addLayout(arow)
        irow = QHBoxLayout()
        self.input = CommandBox(lines=4)
        self.input.submitted.connect(self.send)
        self.mic_btn = QPushButton("🎤 SPEAK")
        self.mic_btn.setToolTip("Click and speak (Hindi / Hinglish / English). Stops by itself when you go quiet. Ctrl+M")
        self.mic_btn.clicked.connect(self.toggle_mic)
        self._mic_style(False)
        self.send_btn = QPushButton("SEND ▶")
        self.send_btn.setObjectName("gold")
        self.send_btn.clicked.connect(self.send)
        bcol = QVBoxLayout()
        bcol.setSpacing(6)
        bcol.addWidget(self.mic_btn)
        bcol.addWidget(self.send_btn)
        irow.addWidget(self.input, 1)
        irow.addLayout(bcol)
        hl.addLayout(irow)
        self.stack.addWidget(home)
        live_card = HudCard("LIVE INTELLIGENCE HUB", "SPORTS · WEATHER · INDIA ODI")
        live_card.body.addWidget(LiveHub(), 1)
        self.cards.append(live_card)
        self.stack.addWidget(live_card)
        time_card = HudCard("VIDHYUT TIME CORE", "ATOMIC SYNC · HACK MODE")
        self.time_core = TimeCore()
        self.mini_time.source = self.time_core          # mini panel mirrors colour / 12H / hack mode
        time_card.body.addWidget(self.time_core, 1)
        self.cards.append(time_card)
        self.stack.addWidget(time_card)
        for title, tag, widget in (("ACCOUNTS", "GOOGLE · OUTLOOK", AccountsTab()), ("MEMORY", "LONG-TERM", MemoryTab()),
                                   ("SETTINGS", "CONFIG", SettingsTab(self._settings_saved, self.test_voice, self.lock_now))):
            c = HudCard(title, tag)
            c.body.addWidget(widget, 1)
            self.cards.append(c)
            self.stack.addWidget(c)
        sports_card = HudCard("SPORTS & FITNESS", "DAILY TRACKER")          # stack index 6 (SPORTS_IDX)
        self.sports_tab = SportsTab()
        sports_card.body.addWidget(self.sports_tab, 1)
        self.cards.append(sports_card)
        self.stack.addWidget(sports_card)
        image_card = HudCard("AI IMAGE STUDIO", "CLOUDFLARE · GENERATE")
        self.image_studio = ImageStudio()
        image_card.body.addWidget(self.image_studio, 1)
        self.cards.append(image_card)
        self.stack.addWidget(image_card)
        dev_card = HudCard("DEV AGENT", "CODE · FIX · BACKUP · ROLLBACK")      # stack index 8 (DEV_IDX)
        self.dev_tab = DevTab()
        dev_card.body.addWidget(self.dev_tab, 1)
        self.cards.append(dev_card)
        self.stack.addWidget(dev_card)
        v6_card = HudCard("VIDHYUT V6 CONTROL CENTER", "V6 · LOCAL STATUS")
        self.v6_dashboard = V6Dashboard()
        v6_card.body.addWidget(self.v6_dashboard, 1)
        self.cards.append(v6_card)
        self.stack.addWidget(v6_card)
        term_card = HudCard("TERMINAL", "CMD · ENVIRONMENT")                   # stack index 10 (TERMINAL_IDX)
        self.terminal_tab = TerminalTab()
        term_card.body.addWidget(self.terminal_tab, 1)
        self.cards.append(term_card)
        self.stack.addWidget(term_card)
        return self.stack

    # ------------------------------------------------------------ live HUD
    def _tick_hud(self):
        self.lbl_time.setText(time.strftime("%H:%M:%S"))
        if psutil:
            try:
                self.bar_cpu.set(psutil.cpu_percent() / 100, f"{psutil.cpu_percent():.0f}%")
                vm = psutil.virtual_memory()
                self.bar_mem.set(vm.percent / 100, f"{vm.used / 2**30:.1f} GB")
                du = psutil.disk_usage(Path.home().anchor or "/")
                self.bar_disk.set(du.percent / 100, f"{du.percent:.0f}%")
            except Exception:
                pass
        self._refresh_hud()

    def _refresh_hud(self):
        self.mini_model[1].setText(config.get("model").replace("gemini-", "")[:14].upper())
        self.mini_voice[1].setText("MUTED" if self.speaker.muted else "ON")
        self.btn_mute.setText("🔇" if self.speaker.muted else "🔊")

    def _net_loop(self):
        while True:
            try:
                socket.create_connection(("8.8.8.8", 53), 2).close()
                self._net.emit(True)
            except Exception:
                self._net.emit(False)
            time.sleep(12)

    def _set_net(self, ok):
        self._net_ok = ok
        self.radar.online = ok
        self.net_lbl.setText("ONLINE" if ok else "OFFLINE")
        self.lbl_status.setText("●  OPTIMAL" if ok else "●  NO INTERNET")

    def log(self, text, color="#3ce1f5"):
        self.logv.append(f'<span style="color:#4f7f8a">[{time.strftime("%H:%M:%S")}]</span> '
                         f'<span style="color:{color}">{html.escape(text.upper()[:90])}</span>')

    def _on_status(self, t):
        if t.startswith("⚙ running"):
            name = t.replace("⚙ running", "").replace("…", "").strip()
            self.term.setText(f">_ {name} --exec")
            self.log(f"tool: {name}")
        m = re.search(r"Replied in ([\d.]+) s", t)
        if m:
            self.lat.setText(m.group(1))
        if t and t != "Ready" and not t.startswith("⚙"):
            self.log(t, "#7fc4d6")

    # ------------------------------------------------------------ state
    def _state(self, s):
        for w in (self.core, self.attractor, self.bg, self.wave_small, self.wave_big, self.wave_big2):
            w.set_state(s)
        self.pill.setText(PILL[s])

    def _on_speaking(self, playing):
        self._speaking = playing
        self._state("speaking" if playing else "idle")

    # ------------------------------------------------------------ boot
    def _boot(self):
        if self._boot_i < len(BOOT):
            self.say(BOOT[self._boot_i], "SYSTEM", "#5f95b0")
            self.log(BOOT[self._boot_i])
            self._boot_i += 1
            self._state("thinking")
            QTimer.singleShot(380, self._boot)
            return
        self._state("idle")
        hist = memory.recent_history(8)
        if hist:
            self.say("— pichli baatein (memory se) —", "MEMORY", "#7b8cff", dim=True)
            for t in hist:
                self.say(t["text"][:220], "YOU" if t["role"] == "user" else "VIDHYUT",
                         "#b88a1a" if t["role"] == "user" else "#2a8fa0", dim=True)
        if config.get_secret("gemini_api_key"):
            name = config.get("user_name")
            self.say_typed(f"Vidhyut is online, {name}. Sab systems theek hain. Bataiye, kya karna hai?")
            self.log("Vidhyut is online", "#19e68c")
            self.speaker.speak(f"विद्युत ऑनलाइन है, {name}. बताइए, क्या करना है?")
        else:
            self.say("Vidhyut is online. SETTINGS mein Google AI Studio API key paste karke Save karo.")
            if lock.is_set():
                self._goto(5)
            else:                                   # first run: do not force a password before the key can be entered
                self.stack.setCurrentIndex(5)
                self._set_nav(5)

    # ------------------------------------------------------------ chat
    def apply_chat_style(self):
        """Message font / size / colour / bold / italic chosen in SETTINGS -> CHAT LOOK."""
        fam = str(config.get("chat_font_family") or "Consolas").replace("'", "").replace(";", "")
        try:
            size = max(10, min(40, int(config.get("chat_font_size") or 17)))
        except (TypeError, ValueError):
            size = 17
        col = str(config.get("chat_text_color") or "")
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", col):
            col = ""
        css = (f"QTextBrowser {{ font-family: '{fam}'; font-size: {size}px; "
               f"font-weight: {'700' if config.get('chat_bold') else '400'}; "
               f"font-style: {'italic' if config.get('chat_italic') else 'normal'};" + (f" color: {col};" if col else "") + " }")
        self.chat.setStyleSheet(css)

    def say(self, text, who="VIDHYUT", color="#3ce1f5", dim=False):
        self._finish_typing()
        body = to_html(text)
        if dim:
            body = f'<span style="color:#7f9bb0">{body}</span>'
        self.chat.append(f'<p><span style="color:{color};font-weight:700;letter-spacing:2px">{who} ›</span> {body}</p>')
        self.chat.verticalScrollBar().setValue(self.chat.verticalScrollBar().maximum())

    def say_typed(self, text, dur=None, who="VIDHYUT", color="#3ce1f5"):
        """Reply appears letter by letter."""
        self._finish_typing()
        dur = dur or max(1.4, min(3.2, len(text) * 0.018))
        self.chat.append("<p>&nbsp;</p>")
        self._tw = {"text": text, "who": who, "color": color, "n": 0, "step": max(1, int(len(text) / (dur * 30)))}
        self._erupt(dur)
        self._tw_timer.start(33)

    def _erupt(self, dur):
        self._state("speaking")
        QTimer.singleShot(int(dur * 1000) + 400, lambda: None if self._speaking else self._state("idle"))

    def _render_tw(self, n, done=False):
        tw = self._tw
        caret = "" if done else '<span style="color:#3ce1f5">▌</span>'
        frag = (f'<span style="color:{tw["color"]};font-weight:700;letter-spacing:2px">{tw["who"]} ›</span> '
                f'{to_html(tw["text"][:n])}{caret}')
        cur = QTextCursor(self.chat.document().lastBlock())
        cur.movePosition(QTextCursor.MoveOperation.StartOfBlock)
        cur.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
        cur.insertHtml(frag)
        self.chat.verticalScrollBar().setValue(self.chat.verticalScrollBar().maximum())

    def _tw_tick(self):
        tw = self._tw
        if not tw:
            self._tw_timer.stop()
            return
        tw["n"] = min(len(tw["text"]), tw["n"] + tw["step"])
        self._render_tw(tw["n"], tw["n"] >= len(tw["text"]))
        if tw["n"] >= len(tw["text"]):
            self._tw_timer.stop()
            self._tw = None

    def _finish_typing(self):
        if self._tw:
            self._tw_timer.stop()
            self._render_tw(len(self._tw["text"]), True)
            self._tw = None

    def pick_attachments(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Attach files to VIDHYUT",
            str(Path.home()),
            "Supported files (*.pdf *.png *.jpg *.jpeg *.webp *.gif *.bmp *.mp4 *.mov *.avi *.mkv *.webm *.mp3 *.wav *.m4a *.txt *.csv *.json *.py *.docx *.xlsx);;All files (*.*)")
        if not paths:
            return
        known = {os.path.normcase(p) for p in self.attachments}
        for path in paths:
            if os.path.normcase(path) not in known:
                self.attachments.append(path)
                known.add(os.path.normcase(path))
        self._update_attachment_label()

    def _restore_from_floating(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _ask_about_desktop(self, prompt):
        prompt = (prompt or "").strip() or (
            "Please inspect this screenshot and explain what is shown. If it contains an error or problem, "
            "identify the likely cause and give safe step-by-step guidance."
        )
        if not self.send_btn.isEnabled():
            self.floating_assistant.set_status("VIDHYUT is still answering the previous message. Try again in a moment.")
            return
        self.floating_assistant.hide_all()
        QTimer.singleShot(350, lambda p=prompt: self._capture_desktop_for_floating(p))

    def _capture_desktop_for_floating(self, prompt):
        try:
            from core.config import TEMP_DIR
            from PyQt6.QtWidgets import QApplication
            screen = QApplication.primaryScreen()
            if screen is None:
                raise RuntimeError("No primary display is available.")
            image = screen.grabWindow(0).toImage()
            if image.isNull():
                raise RuntimeError("The desktop screenshot was empty.")
            path = Path(TEMP_DIR) / ("floating_screen_" + time.strftime("%Y%m%d_%H%M%S") + ".png")
            if not image.save(str(path), "PNG"):
                raise RuntimeError("Could not save the desktop screenshot.")
            self.input.setText(prompt)
            self.attachments.append(str(path))
            self._update_attachment_label()
            self.floating_assistant.set_status("Analyzing your screen with Gemini…")
            self.send()
        except Exception as exc:
            self.floating_assistant.set_status("Screen capture failed: " + str(exc))

    def capture_screen(self):
        """Capture the primary screen into a temporary PNG and attach it for visual analysis."""
        try:
            from core.config import TEMP_DIR
            screen = self.screen()
            if screen is None:
                screen = self.windowHandle().screen() if self.windowHandle() else None
            if screen is None:
                raise RuntimeError("No screen is available for capture.")
            image = screen.grabWindow(0).toImage()
            if image.isNull():
                raise RuntimeError("The screen capture was empty.")
            path = Path(TEMP_DIR) / ("screen_" + time.strftime("%Y%m%d_%H%M%S") + ".png")
            if not image.save(str(path), "PNG"):
                raise RuntimeError("Could not save the screenshot.")
            if str(path) not in self.attachments:
                self.attachments.append(str(path))
            self._update_attachment_label()
            self.say("Screen captured. Ask me what is on screen, or press SEND to analyze it.", "SYSTEM", "#19e68c")
        except Exception as exc:
            QMessageBox.warning(self, "Screen capture", str(exc))

    def _check_due_reminders(self):
        try:
            from core.agent_tools import due_reminders
            for title in due_reminders():
                bus.notice.emit("⏰ REMINDER: " + title)
        except Exception:
            pass

    def clear_attachments(self):
        self.attachments.clear()
        self._update_attachment_label()

    def _update_attachment_label(self):
        names = [Path(p).name for p in self.attachments]
        self.attach_label.setText(f"{len(names)} FILE(S): " + ", ".join(names[:3]) +
                                  (f" +{len(names)-3} more" if len(names) > 3 else "") if names else "NO FILES ATTACHED")
        self.attach_label.setToolTip("\n".join(names) if names else "No attachments selected")

    # ------------------------------------------------------------ voice input
    def _mic_style(self, listening):
        col = "#ff4d5e" if listening else "#19e68c"
        self.mic_btn.setStyleSheet(f"QPushButton{{border:1px solid {col};color:{col};}}"
                                   f"QPushButton:hover{{background:{col};color:black;}}")

    def toggle_mic(self):
        if self.voice.listening:
            self.voice.stop()
        elif self.voice.state == "idle" and self.send_btn.isEnabled():
            self.speaker.stop()                     # do not hear VIDHYUT's own voice
            self.voice.start()

    def _voice_state(self, s):
        if s == "listening":
            self._mic_style(True)
            self.mic_btn.setText("⏺ LISTENING…")
            self._state("speaking")
            self.pill.setText("●  LISTENING … BOLO")
            self.log("mic: listening", "#ff4d5e")
        elif s == "transcribing":
            self._mic_style(False)
            self.mic_btn.setText("⏳ DECODING…")
            self.mic_btn.setEnabled(False)
            self._state("thinking")
            self.pill.setText("●  DECODING VOICE …")
        else:
            self._mic_style(False)
            self.mic_btn.setText("🎤 SPEAK")
            self.mic_btn.setEnabled(True)
            self._state("idle")

    def _voice_level(self, v):
        if self.voice.listening:
            n = int(v * 6)
            self.mic_btn.setText("⏺ " + "▮" * n + "▯" * (6 - n))

    def _voice_heard(self, text):
        self.input.setText(text)
        self.send()                                 # spoken command runs immediately

    def _on_ui_command(self, kind, arg):
        a = (arg or "").lower().strip()
        tabs = (("time", 2), ("clock", 2), ("ghadi", 2), ("jarvis", 2), ("vidhyut", 0), ("live", 1), ("score", 1), ("hub", 1),
                ("weather", 1), ("sport", SPORTS_IDX), ("fitness", SPORTS_IDX), ("workout", SPORTS_IDX),
                ("exercise", SPORTS_IDX), ("gym", SPORTS_IDX), ("khel", SPORTS_IDX),
                ("account", 3), ("memory", 4), ("setting", 5), ("console", 0), ("home", 0), ("chat", 0),
                ("dev agent", DEV_IDX), ("coding", DEV_IDX), ("code", DEV_IDX), ("dev", DEV_IDX), ("image", IMAGE_STUDIO_IDX), ("v6", V6_IDX), ("control center", V6_IDX),
                ("terminal", TERMINAL_IDX), ("cmd", TERMINAL_IDX), ("command prompt", TERMINAL_IDX), ("shell", TERMINAL_IDX))
        if kind == "timecore":
            self._goto(2)
            self.time_core.apply(a)
        elif kind == "tab":
            mine = ctabs.list_tabs()
            exact = next((t for t in mine if a in (t["id"], t["name"].lower())), None)
            if exact:                                           # a custom tab named exactly like that wins
                return self._open_custom(exact["id"])
            idx = next((i for k, i in tabs if k in a), None)
            if idx is not None:
                return self._goto(idx)
            t = ctabs.find(a)                                   # then 'logins tab kholo' style matches
            if t:
                self._open_custom(t["id"])

    def send(self):
        text = self.input.text().strip()
        files = list(self.attachments)
        if (not text and not files) or not self.send_btn.isEnabled():
            return
        if not text:
            text = "Please analyze the attached file(s) and summarize what you find."
        self._goto(0)
        self.input.clear()
        self.say(text + (f"  [📎 {len(files)} attachment(s)]" if files else ""), "YOU", "#ffb800")
        self.clear_attachments()
        self.send_btn.setEnabled(False)
        self._state("thinking")
        self.worker.submit(self._work, text, files)

    @staticmethod
    def _work(text, files=None):
        t0 = time.time()
        try:
            quick = None if files else quick_commands.try_handle(text)     # folder / volume: instant, no Gemini
            if quick:
                memory.append_turn("user", text)
                memory.append_turn("model", quick)
                bus.quick_reply.emit(quick)
            elif not files and re.fullmatch(r"\s*(good\s+morning|gm|morning|suprabhat|subah\s+bak\w*)(?:[, ]+(?:vidhyut|jarvis|bhai))?[!. ,]*\s*", text.lower()):
                briefing = MainWindow._collect_morning_briefing()
                prompt = ("Prepare today's concise but useful morning briefing from ONLY this connected-account data. "
                          "Cover unread email highlights, today's/upcoming meetings and calendar schedule, and extract actionable tasks, "
                          "deadlines and suggested priorities where the source text supports them. Do not invent tasks or deadlines; "
                          "say clearly when a source is not connected or returned no data. Start with today's date and use India time.\n\n"
                          + briefing)
                bus.reply_ready.emit(engine.ask(prompt), False)
            else:
                bus.reply_ready.emit(engine.ask(text, attachments=files or []), False)
        except Exception as e:  # noqa
            bus.reply_ready.emit(f"⚠ {e}", True)
        bus.status.emit(f"Replied in {time.time() - t0:.1f} s  ·  model: {config.get('model')}")

    @staticmethod
    def _collect_morning_briefing():
        from services import google_accounts as ga
        from services import gmail_service as gm, calendar_service as cal, outlook_service as ol, tasks_service as ts
        parts = ["DATE/TIME: " + time.strftime("%A, %d %B %Y, %H:%M") + " (Asia/Kolkata)"]
        if ga.list_accounts():
            try:
                parts.append("GMAIL UNREAD:\n" + gm.gmail_list_emails(query="is:unread", max_results=12))
            except Exception as exc:
                parts.append("GMAIL ERROR: " + str(exc))
            try:
                parts.append("GOOGLE CALENDAR (today and next 24h):\n" + cal.calendar_list_events(days_ahead=1, max_results=20))
            except Exception as exc:
                parts.append("GOOGLE CALENDAR ERROR: " + str(exc))
            try:
                parts.append("GOOGLE TASKS (incomplete):\n" + ts.google_list_tasks(max_results=30))
            except Exception as exc:
                parts.append("GOOGLE TASKS ERROR: " + str(exc) + " (reauthenticate Google account in ACCOUNTS if Tasks permission was just added).")
        else:
            parts.append("GOOGLE/GMAIL/CALENDAR: No Google account connected in ACCOUNTS tab.")
        try:
            if ol.signed_in_user():
                parts.append("OUTLOOK UNREAD:\n" + ol.outlook_list_emails(max_results=10, unread_only=True))
                try:
                    parts.append("OUTLOOK CALENDAR (today and next 24h):\n" + ol.outlook_list_events(days_ahead=1, max_results=20))
                except Exception as exc:
                    parts.append("OUTLOOK CALENDAR ERROR: " + str(exc) + " (re-sign in to grant Calendars.Read).")
            else:
                parts.append("OUTLOOK: Not signed in.")
        except Exception as exc:
            parts.append("OUTLOOK ERROR: " + str(exc))
        return "\n\n".join(parts)

    def on_reply(self, text, is_err):
        self.send_btn.setEnabled(True)
        self.say_typed(text)
        if hasattr(self, "floating_assistant"):
            self.floating_assistant.set_response(text, is_error=is_err)
            if self.isMinimized():
                self.floating_assistant.show_dock()
        if not is_err:
            self.speaker.speak(text)

    def on_quick_reply(self, text):
        self.send_btn.setEnabled(True)
        self._state("idle")
        self.say_typed(text, dur=0.5)

    def on_image(self, path):
        self._finish_typing()
        src = QUrl.fromLocalFile(path).toString()
        self.chat.append(f'<p><img src="{src}" width="420"><br><a style="color:#3ce1f5" href="{src}">open full image</a></p>')
        self.chat.verticalScrollBar().setValue(self.chat.verticalScrollBar().maximum())
        self.log("image generated")

    # ------------------------------------------------------------ approvals / misc
    def on_approval(self, req):
        self.raise_()
        self.activateWindow()
        dlg = ApprovalDialog(req, self)
        ok = bool(dlg.exec())
        req.result = dlg.values() if ok else None
        req.event.set()
        self.say(("✔ Approved: " if ok else "✖ Denied: ") + req.action, "SECURITY", "#19e68c" if ok else "#ff4d5e")
        self.log(("approved: " if ok else "denied: ") + req.action, "#19e68c" if ok else "#ff4d5e")

    def toggle_mute(self):
        self.speaker.set_muted(not self.speaker.muted)
        self._refresh_hud()

    def test_voice(self):
        self.speaker.speak("नमस्ते! मैं विद्युत हूँ। आपकी आवाज़ प्रणाली चालू है। बताइए, क्या करना है?", force=True)

    def _settings_saved(self):
        self.user_chip.setText(f"👤 {config.get('user_name').upper()}")
        self.apply_chat_style()
        self._refresh_hud()
        self.say("Settings updated.", "SYSTEM", "#5f95b0")

    def closeEvent(self, e):
        try:
            self.terminal_tab.shutdown()
        except Exception:
            pass
        try:
            self.floating_assistant.close()          # otherwise the little "V" dock keeps the process alive
        except Exception:
            pass
        try:
            from services import browser_service
            self.worker.run_and_wait(browser_service.shutdown, 8)
        except Exception:
            pass
        e.accept()
