"""Multi-line command box: Enter = send, Shift+Enter = new line. Shows 4 lines (scrolls beyond that)."""
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont, QFontMetrics
from PyQt6.QtWidgets import QPlainTextEdit


class CommandBox(QPlainTextEdit):
    submitted = pyqtSignal()

    def __init__(self, lines=4, parent=None):
        super().__init__(parent)
        self.setTabChangesFocus(True)
        self.setStyleSheet("QPlainTextEdit{font-size:13px;}")
        f = QFont("Consolas")
        f.setPixelSize(13)
        self.setFixedHeight(int(QFontMetrics(f).lineSpacing() * lines + 34))
        self.setPlaceholderText("Type or press 🎤 and speak…   e.g. “mere work Gmail ke unread mails padho”\n"
                                "Enter = send  ·  Shift+Enter = new line  ·  Ctrl+M = mic")

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not (e.modifiers() & Qt.KeyboardModifier.ShiftModifier):
            self.submitted.emit()
            return
        super().keyPressEvent(e)

    # QLineEdit-compatible helpers so the rest of the app stays unchanged
    def text(self):
        return self.toPlainText()

    def setText(self, t):
        self.setPlainText(t)
        c = self.textCursor()
        c.movePosition(c.MoveOperation.End)
        self.setTextCursor(c)
