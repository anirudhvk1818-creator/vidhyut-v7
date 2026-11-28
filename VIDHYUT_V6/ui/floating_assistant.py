"""Always-on-top dock shown while Vidhyut is minimized.

A screenshot is captured and sent to Gemini only after the user explicitly presses
Analyze Screen. There is no background capture or keystroke monitoring.
"""
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QLineEdit, QFrame, QApplication


class FloatingAssistant(QWidget):
    ask_requested = pyqtSignal(str)
    open_requested = pyqtSignal()

    def __init__(self):
        super().__init__(None)
        self.setWindowTitle("VIDHYUT Quick Ask")
        self.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                            Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setFixedSize(54, 54)
        self._dock = QPushButton("V", self)
        self._dock.setGeometry(0, 0, 54, 54)
        self._dock.setToolTip("VIDHYUT — click to ask about your screen")
        self._dock.setStyleSheet("QPushButton{border-radius:27px;background:#06313d;border:2px solid #38ddeb;color:#b9fbff;font-size:22px;font-weight:800;} QPushButton:hover{background:#0a5262;}")
        self._dock.clicked.connect(self.show_panel)

        self.panel = QFrame(self)
        self.panel.setObjectName("panel")
        self.panel.setStyleSheet("QFrame#panel{border:1px solid #26c6da;border-radius:12px;background:#07151e;} QLabel{color:#d9f8ff;} QLabel#brand{color:#45e6f5;font-weight:700;font-size:14px;} QLabel#hint{color:#9bbbc4;font-size:10px;} QLabel#response{color:#e0f7fa;background:#0b202b;border:1px solid #173b49;border-radius:7px;padding:7px;font-size:11px;} QLineEdit{background:#0b202b;border:1px solid #276071;border-radius:6px;padding:7px;color:#e8fbff;} QPushButton{background:#103543;border:1px solid #2c7182;border-radius:7px;padding:7px 9px;color:#c8f8ff;font-weight:600;} QPushButton#analyze{background:#075c68;border-color:#39d5e4;color:white;}")
        layout=QVBoxLayout(self.panel); layout.setContentsMargins(10,9,10,9); layout.setSpacing(7)
        top=QHBoxLayout(); brand=QLabel("◈ VIDHYUT QUICK ASK"); brand.setObjectName("brand"); top.addWidget(brand,1)
        collapse=QPushButton("—"); collapse.setFixedWidth(30); collapse.clicked.connect(self.show_dock); top.addWidget(collapse); layout.addLayout(top)
        hint=QLabel("Your primary screen is sent to Gemini only when you press Analyze."); hint.setObjectName("hint"); hint.setWordWrap(True); layout.addWidget(hint)
        self.prompt=QLineEdit(); self.prompt.setPlaceholderText("Ask about this screen…"); self.prompt.returnPressed.connect(self._analyze); layout.addWidget(self.prompt)
        actions=QHBoxLayout(); analyze=QPushButton("▣ ANALYZE SCREEN"); analyze.setObjectName("analyze"); analyze.clicked.connect(self._analyze); actions.addWidget(analyze,1)
        open_app=QPushButton("OPEN APP"); open_app.clicked.connect(self.open_requested.emit); actions.addWidget(open_app); layout.addLayout(actions)
        self.response=QLabel("Ready. Open an app, then ask Vidhyut about it."); self.response.setObjectName("response"); self.response.setWordWrap(True); self.response.setMaximumHeight(92); layout.addWidget(self.response)
        self.panel.hide()
        self.resize(54,54)

    def _place(self,w,h):
        screen=QApplication.primaryScreen()
        if screen is None: return
        area=screen.availableGeometry()
        self.setGeometry(area.right()-w-18, area.bottom()-h-28, w, h)

    def show_dock(self):
        self.panel.hide(); self._dock.show(); self.setFixedSize(54,54); self._place(54,54); self.show(); self.raise_()

    def show_panel(self):
        self._dock.hide(); self.panel.setGeometry(0,0,310,226); self.panel.show(); self.setFixedSize(310,226); self._place(310,226); self.show(); self.raise_(); self.prompt.setFocus()

    def hide_all(self):
        self.hide()

    def _analyze(self):
        self.ask_requested.emit(self.prompt.text().strip())

    def set_status(self,text):
        self.response.setText(str(text)[:450]); self.show_dock()

    def set_response(self,text,is_error=False):
        self.response.setText(("Error: " if is_error else "VIDHYUT: ")+str(text).strip()[:400])
