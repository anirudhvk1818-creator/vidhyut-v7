import threading
from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QGridLayout,QFrame,QMessageBox,QInputDialog
from core.v6 import system, runtime, database, offline, auth, registry

class V6Dashboard(QWidget):
    _data=pyqtSignal(object)            # (snapshot dict, connectivity text) computed off the GUI thread
    def __init__(self,parent=None):
        super().__init__(parent)
        self.setObjectName("v6Dashboard")
        root=QVBoxLayout(self); root.setContentsMargins(12,12,12,12); root.setSpacing(10)
        header=QHBoxLayout()
        title=QLabel("VIDHYUT V6  /  CONTROL CENTER")
        title.setStyleSheet("font-size:20px;font-weight:700;color:#39d9f5;letter-spacing:2px;")
        self.mode=QLabel("CONNECTIVITY: CHECKING")
        self.mode.setStyleSheet("color:#8ccbd8;")
        header.addWidget(title); header.addStretch(); header.addWidget(self.mode); root.addLayout(header)
        self.metrics=QGridLayout(); self.metrics.setSpacing(8); root.addLayout(self.metrics)
        self.values={}
        for i,(key,label) in enumerate([("cpu_percent","CPU"),("ram_percent","RAM"),("disk_free_gb","DISK FREE (GB)"),("processes","PROCESSES"),("battery_percent","BATTERY")]):
            card=QFrame(); card.setStyleSheet("QFrame{background:#0b1a27;border:1px solid #14516a;border-radius:8px;padding:8px;}")
            lay=QVBoxLayout(card); l=QLabel(label); l.setStyleSheet("color:#6fa6b8;font-size:10px;")
            v=QLabel("--"); v.setStyleSheet("color:#e1fbff;font-size:21px;font-weight:700;")
            lay.addWidget(l); lay.addWidget(v); self.values[key]=v; self.metrics.addWidget(card,0,i)
        self.modules=QLabel("MODULE REGISTRY\n"+registry.text_report())
        self.modules.setWordWrap(True)
        self.modules.setStyleSheet("background:#081521;color:#b8eaf4;border:1px solid #16465b;border-radius:8px;padding:12px;font-family:Consolas;font-size:12px;")
        root.addWidget(self.modules,1)
        bottom=QHBoxLayout()
        self.task_label=QLabel("Emergency stop: READY")
        self.task_label.setStyleSheet("color:#a5dce7;")
        stop=QPushButton("■ EMERGENCY STOP"); stop.setStyleSheet("QPushButton{background:#8e2635;color:white;padding:10px;border-radius:6px;font-weight:bold;}")
        stop.clicked.connect(self.stop)
        resume=QPushButton("RESUME"); resume.clicked.connect(self.resume)
        refresh=QPushButton("REFRESH"); refresh.clicked.connect(self.refresh)
        bottom.addWidget(self.task_label); bottom.addStretch(); bottom.addWidget(refresh); bottom.addWidget(resume); bottom.addWidget(stop)
        root.addLayout(bottom)
        self.setStyleSheet("#v6Dashboard{background:rgba(3,12,22,235);}")
        self._data.connect(self._apply)
        self.timer=QTimer(self); self.timer.timeout.connect(self.refresh); self.timer.start(5000)
        self.refresh()
    def refresh(self):
        """Collect status in a background thread (CPU sampling + network probe can take seconds) and only while visible."""
        if getattr(self,"_busy",False) or not self.isVisible() and getattr(self,"_seen",False):
            return
        self._seen=True; self._busy=True
        def job():
            try:
                self._data.emit((system.snapshot(),offline.status().split(":")[0],None))
            except Exception as e: self._data.emit((None,None,str(e)[:100]))
        threading.Thread(target=job,daemon=True,name="v6-dashboard").start()
    def _apply(self,payload):
        self._busy=False
        d,mode,err=payload
        if err:
            self.task_label.setText("Status unavailable: "+err); return
        for k,w in self.values.items():
            v=d.get(k)
            w.setText("--" if v is None else f"{v}%" if "percent" in k else str(v))
        self.mode.setText("CONNECTIVITY: "+mode)
        self.task_label.setText("Emergency stop: ACTIVE" if runtime.stopped() else "Emergency stop: READY")
    def stop(self):
        runtime.emergency_stop(); self.task_label.setText("Emergency stop: ACTIVE"); self.refresh()
        QMessageBox.information(self,"Vidhyut V6","New V6 automation is now blocked. Already-running external processes are not force-killed.")
    def resume(self):
        if QMessageBox.question(self,"Resume automation","Resume V6 automation tasks?") == QMessageBox.StandardButton.Yes:
            runtime.resume(); self.refresh()
