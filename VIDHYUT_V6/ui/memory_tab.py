from PyQt6.QtWidgets import (QHBoxLayout, QInputDialog, QLabel, QListWidget, QMessageBox, QPushButton, QVBoxLayout,
                             QWidget)

from core import memory
from core.events import bus


class MemoryTab(QWidget):
    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        info = QLabel("VIDHYUT yaad rakhta hai: (1) aapke baare mein facts, (2) purani chats. "
                      "Bolo: “yaad rakhna ki meri behen ka naam Riya hai”.")
        info.setWordWrap(True)
        info.setStyleSheet("color:#7fa8b4;")
        lay.addWidget(info)
        self.list = QListWidget()
        lay.addWidget(self.list, 1)
        self.count = QLabel()
        self.count.setStyleSheet("color:#5f8f9b;")
        lay.addWidget(self.count)
        row = QHBoxLayout()
        for text, fn, name in [("＋ ADD MEMORY", self.add, "gold"), ("DELETE SELECTED", self.delete, ""),
                               ("CLEAR FACTS", self.clear_facts, "deny"), ("FORGET CHAT HISTORY", self.clear_hist, "deny")]:
            b = QPushButton(text)
            if name:
                b.setObjectName(name)
            b.clicked.connect(fn)
            row.addWidget(b)
        lay.addLayout(row)
        bus.memory_changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        self.list.clear()
        for f in memory.list_facts():
            self.list.addItem(f"{f['text']}    ({f['ts']})")
        self.count.setText(f"{len(memory.list_facts())} facts · {len(memory.recent_history(10 ** 6))} saved chat messages")

    def add(self):
        t, ok = QInputDialog.getText(self, "Add memory", "Kya yaad rakhna hai?")
        if ok and t.strip():
            memory.add_fact(t)

    def delete(self):
        r = self.list.currentRow()
        if r >= 0:
            memory.delete_fact(r)

    def clear_facts(self):
        if QMessageBox.question(self, "VIDHYUT", "Saare facts delete karu?") == QMessageBox.StandardButton.Yes:
            memory.clear_facts()

    def clear_hist(self):
        if QMessageBox.question(self, "VIDHYUT", "Purani chat history delete karu?") == QMessageBox.StandardButton.Yes:
            memory.clear_history()
