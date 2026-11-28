"""Password pop-up (unlock / first-time setup) and the SECURITY block shown inside SETTINGS."""
import time

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton,
                             QSpinBox, QVBoxLayout, QWidget)

from core import lock


def _pw_edit(placeholder):
    e = QLineEdit()
    e.setEchoMode(QLineEdit.EchoMode.Password)
    e.setPlaceholderText(placeholder)
    return e


class PasswordDialog(QDialog):
    """mode 'unlock' = ask the password;  'setup' = choose a new password (twice);
    'change' = old + new password."""
    _fails = 0
    _blocked_until = 0.0

    def __init__(self, mode="unlock", tab_name="", parent=None):
        super().__init__(parent)
        self.mode = mode
        self.setWindowTitle("VIDHYUT — Security")
        self.setModal(True)
        self.setMinimumWidth(440)
        lay = QVBoxLayout(self)
        title = QLabel("🔒  RESTRICTED AREA" if mode == "unlock" else "🔐  SET PASSWORD" if mode == "setup"
                       else "🔐  CHANGE PASSWORD")
        title.setObjectName("approvalTitle")
        lay.addWidget(title)
        if mode == "unlock":
            info = f"{tab_name} is locked. Enter your VIDHYUT password."
        elif mode == "setup":
            info = (f"Choose a password to protect ACCOUNTS, MEMORY, SETTINGS and your locked tabs"
                    f"{' (needed to open ' + tab_name + ')' if tab_name else ''}. Minimum {lock.MIN_LEN} characters.")
        else:
            info = "Enter the current password, then the new one."
        note = QLabel(info)
        note.setWordWrap(True)
        note.setStyleSheet("color:#9fb8c8;")
        lay.addWidget(note)
        form = QFormLayout()
        self.old = _pw_edit("Current password") if mode == "change" else None
        self.pw = _pw_edit("Password" if mode == "unlock" else "New password")
        self.pw2 = _pw_edit("Repeat new password") if mode in ("setup", "change") else None
        for label, w in (("Current", self.old), ("Password" if mode == "unlock" else "New", self.pw),
                         ("Repeat", self.pw2)):
            if w is not None:
                form.addRow(QLabel(label + ":"), w)
        lay.addLayout(form)
        self.msg = QLabel("")
        self.msg.setStyleSheet("color:#ff4d5e;")
        self.msg.setWordWrap(True)
        lay.addWidget(self.msg)
        row = QHBoxLayout()
        row.addStretch()
        cancel = QPushButton("CANCEL")
        cancel.setObjectName("deny")
        cancel.clicked.connect(self.reject)
        self.ok = QPushButton("UNLOCK" if mode == "unlock" else "SAVE PASSWORD")
        self.ok.setObjectName("approve")
        self.ok.setDefault(True)
        self.ok.clicked.connect(self._submit)
        row.addWidget(cancel)
        row.addWidget(self.ok)
        lay.addLayout(row)
        for w in (self.old, self.pw, self.pw2):
            if w is not None:
                w.returnPressed.connect(self._submit)
        (self.old or self.pw).setFocus()
        self._cool = QTimer(self)
        self._cool.timeout.connect(self._cooldown)
        self._cooldown()

    # after 3 wrong tries the dialog makes you wait (5 s, 10 s, 15 s ...)
    def _cooldown(self):
        left = int(PasswordDialog._blocked_until - time.monotonic())
        if self.mode in ("unlock", "change") and left > 0:
            self.ok.setEnabled(False)
            self.msg.setText(f"Too many wrong attempts. Wait {left} s …")
            self._cool.start(500)
        else:
            self._cool.stop()
            self.ok.setEnabled(True)
            if self.msg.text().startswith("Too many"):
                self.msg.setText("")

    def _wrong(self):
        PasswordDialog._fails += 1
        if PasswordDialog._fails % 3 == 0:
            PasswordDialog._blocked_until = time.monotonic() + 5 * (PasswordDialog._fails // 3)
            self._cooldown()
        else:
            self.msg.setText("Wrong password.")
        self.pw.clear()
        (self.old or self.pw).setFocus()

    def _submit(self):
        if not self.ok.isEnabled():
            return
        if self.mode == "unlock":
            if lock.verify(self.pw.text()):
                PasswordDialog._fails = 0
                self.accept()
            else:
                self._wrong()
            return
        if self.mode == "change" and not lock.verify(self.old.text()):
            self.old.clear()
            return self._wrong()
        a, b = self.pw.text(), self.pw2.text()
        if len(a) < lock.MIN_LEN:
            self.msg.setText(f"Password must be at least {lock.MIN_LEN} characters.")
        elif a != b:
            self.msg.setText("The two passwords do not match.")
        else:
            lock.set_password(a)
            PasswordDialog._fails = 0
            self.accept()


class LockSection(QWidget):
    """SECURITY block for the SETTINGS tab: set / change / remove the password, auto-lock time, lock now."""

    def __init__(self, on_lock_now=None, parent=None):
        super().__init__(parent)
        self.on_lock_now = on_lock_now
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 8, 0, 0)
        head = QLabel("🔒  SECURITY — PASSWORD FOR ACCOUNTS · MEMORY · SETTINGS · LOCKED TABS")
        head.setStyleSheet("color:#3ce1f5;font-size:11px;font-weight:700;letter-spacing:2px;")
        head.setWordWrap(True)
        lay.addWidget(head)
        self.state = QLabel()
        self.state.setWordWrap(True)
        lay.addWidget(self.state)
        row = QHBoxLayout()
        self.b_set = QPushButton("SET PASSWORD")
        self.b_set.setObjectName("gold")
        self.b_set.clicked.connect(self._set)
        self.b_change = QPushButton("CHANGE PASSWORD")
        self.b_change.clicked.connect(self._change)
        self.b_remove = QPushButton("REMOVE PASSWORD")
        self.b_remove.setObjectName("deny")
        self.b_remove.clicked.connect(self._remove)
        self.b_now = QPushButton("🔒 LOCK NOW")
        self.b_now.clicked.connect(self._lock_now)
        for b in (self.b_set, self.b_change, self.b_remove, self.b_now):
            b.setStyleSheet("padding:8px 6px; letter-spacing:1px;")
            row.addWidget(b)
        lay.addLayout(row)
        mrow = QHBoxLayout()
        mrow.addWidget(QLabel("Auto-lock after"))
        self.mins = QSpinBox()
        self.mins.setRange(1, 240)
        self.mins.setSuffix(" min")
        self.mins.setValue(lock.minutes())
        self.mins.valueChanged.connect(lock.set_minutes)
        mrow.addWidget(self.mins)
        mrow.addStretch()
        lay.addLayout(mrow)
        self.refresh()

    def refresh(self):
        on = lock.is_set()
        self.state.setText("✔ Password is ON — these tabs (and any tab you lock in MORE ▾) ask for it." if on
                           else "✖ No password yet — you will be asked to create one when you open a protected tab.")
        self.state.setStyleSheet("color:#19e68c;" if on else "color:#ffb800;")
        self.b_set.setVisible(not on)
        for b in (self.b_change, self.b_remove, self.b_now):
            b.setVisible(on)

    def _set(self):
        if PasswordDialog("setup", parent=self).exec():
            self.refresh()

    def _change(self):
        if PasswordDialog("change", parent=self).exec():
            QMessageBox.information(self, "VIDHYUT", "Password changed.")
            self.refresh()

    def _remove(self):
        d = PasswordDialog("unlock", "removing the password", parent=self)
        d.ok.setText("REMOVE")
        if d.exec():
            lock.remove_password()
            self.refresh()

    def _lock_now(self):
        lock.lock_now()
        if self.on_lock_now:
            self.on_lock_now()
