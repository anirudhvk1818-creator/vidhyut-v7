"""TERMINAL tab - a CMD-style shell inside VIDHYUT.

* Runs ordinary Windows CMD commands (dir, cd, python, pip, git, ping, ...) - on other systems /bin/sh.
* Typed by YOU only. It is deliberately NOT exposed to Gemini / chat tools, so the AI can never run shell
  commands through it.
* Non-blocking (QProcess): the window never freezes. A running program can receive input (type + Enter)
  and is stopped with the STOP button / Ctrl+C.
* Built-ins: cd, cls/clear, set (session environment variables), env, help, history.
* The environment is kept for the whole session:  set NAME=value  /  set NAME=  (removes)  /  env
  Values of variables that look like secrets (KEY, TOKEN, SECRET, PASSWORD...) are masked when listed.
"""
import codecs
import os
import re
import subprocess
from pathlib import Path

from PyQt6.QtCore import QProcess, QProcessEnvironment, Qt, QEvent
from PyQt6.QtGui import QColor, QFont, QTextCharFormat, QTextCursor
from PyQt6.QtWidgets import (QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget)

IS_WIN = os.name == "nt"
_ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07]*(?:\x07|\x1b\\)")
_SECRET = re.compile(r"(KEY|TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL)", re.I)
_DRIVE = re.compile(r"^[A-Za-z]:$")
MAX_LINES = 6000
MAX_HISTORY = 200

HELP = """VIDHYUT TERMINAL  -  CMD style shell
  <any command>      runs like in CMD   (dir, python script.py, pip install x, git status, ping google.com ...)
  cd <folder>        change folder      (cd .. | cd /d D:\\projects | D: )
  set                list environment variables (secrets are masked)
  set NAME=value     set a variable for this terminal session   (set NAME=  removes it)
  env                same as plain 'set'
  cls / clear        clear the screen
  history            last commands (Up / Down arrows also work)
  STOP button        stops the running program (like Ctrl+C)
  While a program is running, what you type is sent to it (for input() prompts etc.)."""


class _Colors:
    OUT = "#cdeff6"
    ERR = "#ff8a65"
    CMD = "#ffb800"
    SYS = "#5f95b0"
    OK = "#19e68c"


class TerminalTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.cwd = Path.home()
        self.env = QProcessEnvironment.systemEnvironment()
        self.env.insert("PYTHONUNBUFFERED", "1")
        self.env.insert("PYTHONIOENCODING", "utf-8")
        self.proc = None
        self.history, self.hist_i = [], 0
        self._dec = {"out": codecs.getincrementaldecoder("utf-8")("replace"),
                     "err": codecs.getincrementaldecoder("utf-8")("replace")}

        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(6)

        top = QHBoxLayout()
        self.cwd_label = QLabel()
        self.cwd_label.setStyleSheet("color:#3ce1f5;font-weight:700;")
        self.state_label = QLabel("● READY")
        self.state_label.setStyleSheet("color:#19e68c;letter-spacing:2px;")
        self.stop_btn = QPushButton("■ STOP")
        self.stop_btn.setObjectName("chip")
        self.stop_btn.setToolTip("Stop the running program (Ctrl+C)")
        self.stop_btn.clicked.connect(self.stop)
        self.stop_btn.setEnabled(False)
        self.env_btn = QPushButton("ENV")
        self.env_btn.setObjectName("chip")
        self.env_btn.setToolTip("Show environment variables (secrets masked)")
        self.env_btn.clicked.connect(lambda: self._run_line("env"))
        self.clear_btn = QPushButton("CLEAR")
        self.clear_btn.setObjectName("chip")
        self.clear_btn.clicked.connect(self.clear)
        top.addWidget(self.cwd_label, 1)
        top.addWidget(self.state_label)
        top.addSpacing(10)
        for b in (self.env_btn, self.clear_btn, self.stop_btn):
            top.addWidget(b)
        root.addLayout(top)

        self.out = QPlainTextEdit()
        self.out.setReadOnly(True)
        self.out.setMaximumBlockCount(MAX_LINES)
        self.out.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        f = QFont("Consolas")
        f.setStyleHint(QFont.StyleHint.Monospace)
        f.setPointSize(10)
        self.out.setFont(f)
        self.out.setStyleSheet("QPlainTextEdit{background:rgba(1,6,10,225);}")
        root.addWidget(self.out, 1)

        row = QHBoxLayout()
        self.prompt = QLabel()
        self.prompt.setStyleSheet("color:#ffb800;font-weight:700;")
        self.input = QLineEdit()
        self.input.setFont(f)
        self.input.setPlaceholderText("Type a command and press Enter  ·  help for commands  ·  ↑ ↓ history")
        self.input.returnPressed.connect(self._submit)
        self.input.installEventFilter(self)
        row.addWidget(self.prompt)
        row.addWidget(self.input, 1)
        root.addLayout(row)

        self._sys("VIDHYUT TERMINAL ready. Type  help  for the built-in commands.")
        self._refresh_labels()

    # ------------------------------------------------------------------ output helpers
    def _write(self, text, color=_Colors.OUT, newline=True):
        text = _ANSI.sub("", text).replace("\r\n", "\n").replace("\r", "\n")
        fmt = QTextCharFormat()
        fmt.setForeground(QColor(color))
        cur = self.out.textCursor()
        cur.movePosition(QTextCursor.MoveOperation.End)
        cur.insertText(text + ("\n" if newline else ""), fmt)
        self.out.setTextCursor(cur)
        self.out.verticalScrollBar().setValue(self.out.verticalScrollBar().maximum())

    def _sys(self, text):
        self._write(text, _Colors.SYS)

    def clear(self):
        self.out.clear()

    def _refresh_labels(self):
        self.cwd_label.setText(str(self.cwd))
        self.prompt.setText(">" if self.running() else f"{self.cwd}>" if len(str(self.cwd)) < 40 else "…>")

    def _set_running(self, on):
        self.stop_btn.setEnabled(on)
        self.state_label.setText("● RUNNING" if on else "● READY")
        self.state_label.setStyleSheet(f"color:{'#ffb800' if on else '#19e68c'};letter-spacing:2px;")
        self._refresh_labels()

    # ------------------------------------------------------------------ input
    def eventFilter(self, obj, ev):
        if obj is self.input and ev.type() == QEvent.Type.KeyPress:
            k, mod = ev.key(), ev.modifiers()
            if k == Qt.Key.Key_Up and self.history:
                self.hist_i = max(0, self.hist_i - 1)
                self.input.setText(self.history[self.hist_i])
                return True
            if k == Qt.Key.Key_Down and self.history:
                self.hist_i = min(len(self.history), self.hist_i + 1)
                self.input.setText(self.history[self.hist_i] if self.hist_i < len(self.history) else "")
                return True
            if k == Qt.Key.Key_C and mod & Qt.KeyboardModifier.ControlModifier and not self.input.hasSelectedText():
                self.stop()
                return True
            if k == Qt.Key.Key_L and mod & Qt.KeyboardModifier.ControlModifier:
                self.clear()
                return True
        return super().eventFilter(obj, ev)

    def focus_input(self):
        self.input.setFocus()

    def _submit(self):
        line = self.input.text()
        self.input.clear()
        if self.running():                              # a program is waiting for input
            self._write(line, _Colors.CMD)
            self.proc.write((line + "\n").encode("utf-8"))
            return
        line = line.strip()
        if not line:
            return
        if not self.history or self.history[-1] != line:
            self.history.append(line)
            del self.history[:-MAX_HISTORY]
        self.hist_i = len(self.history)
        self._run_line(line)

    def running(self):
        return self.proc is not None and self.proc.state() != QProcess.ProcessState.NotRunning

    # ------------------------------------------------------------------ commands
    def _run_line(self, line):
        if self.running():
            self._sys("A program is still running. Press STOP first.")
            return
        self._write(f"{self.cwd}> {line}", _Colors.CMD)
        low = line.lower()
        if low in ("cls", "clear"):
            return self.clear()
        if low == "help":
            return self._write(HELP, _Colors.SYS)
        if low == "history":
            return self._write("\n".join(f"{i + 1:3d}  {c}" for i, c in enumerate(self.history[-30:])) or "(empty)")
        if low in ("env", "set"):
            return self._show_env()
        if low.startswith("set ") and "=" in line:
            return self._set_var(line[4:])
        if low == "cd" or low.startswith("cd ") or low.startswith("cd\\") or low.startswith("cd.."):
            return self._cd(line[2:].strip())
        if _DRIVE.match(line):
            return self._cd(line + "\\")
        self._start(line)

    def _show_env(self):
        rows = []
        for item in sorted(self.env.toStringList(), key=str.lower):
            name, _, val = item.partition("=")
            if not name:
                continue
            rows.append(f"{name}={'********' if _SECRET.search(name) else val}")
        self._write("\n".join(rows))

    def _set_var(self, expr):
        name, _, val = expr.partition("=")
        name = name.strip().strip('"')
        val = val.strip().strip('"')
        if not name or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_()\-]*", name):
            return self._write("Invalid variable name.", _Colors.ERR)
        if val:
            self.env.insert(name, val)
            self._write(f"{name} set for this terminal session.", _Colors.OK)
        else:
            self.env.remove(name)
            self._write(f"{name} removed.", _Colors.OK)

    def _cd(self, arg):
        arg = arg.strip()
        if arg.lower().startswith("/d"):
            arg = arg[2:].strip()
        arg = arg.strip('"')
        if not arg:
            return self._write(str(self.cwd))
        target = Path(os.path.expandvars(arg)).expanduser()
        if not target.is_absolute():
            target = self.cwd / target
        try:
            target = target.resolve()
        except OSError as exc:
            return self._write(f"Cannot resolve path: {exc}", _Colors.ERR)
        if not target.is_dir():
            return self._write("The system cannot find the path specified.", _Colors.ERR)
        self.cwd = target
        self._refresh_labels()

    # ------------------------------------------------------------------ process
    def _start(self, line):
        p = QProcess(self)
        p.setWorkingDirectory(str(self.cwd))
        p.setProcessEnvironment(self.env)
        if IS_WIN:
            p.setProgram(os.environ.get("COMSPEC", "cmd.exe"))
            # chcp 65001 -> UTF-8 output, so Hindi / symbols are not garbled
            p.setNativeArguments(f'/d /s /c "chcp 65001>nul & {line}"')
        else:
            p.setProgram("/bin/sh")
            p.setArguments(["-c", line])
        p.readyReadStandardOutput.connect(lambda: self._read(p, "out"))
        p.readyReadStandardError.connect(lambda: self._read(p, "err"))
        p.errorOccurred.connect(lambda e: self._on_error(p, e))
        p.finished.connect(lambda code, st: self._on_finished(p, code, st))
        self.proc = p
        for d in self._dec.values():
            d.reset()
        self._set_running(True)
        p.start()

    def _read(self, p, which):
        data = bytes(p.readAllStandardOutput() if which == "out" else p.readAllStandardError())
        text = self._dec[which].decode(data)
        if text:
            self._write(text, _Colors.OUT if which == "out" else _Colors.ERR, newline=False)

    def _on_error(self, p, err):
        if err == QProcess.ProcessError.FailedToStart:
            self._write("Could not start the command shell.", _Colors.ERR)
            self.proc = None
            self._set_running(False)

    def _on_finished(self, p, code, status):
        self._read(p, "out")
        self._read(p, "err")
        if self.out.toPlainText() and not self.out.toPlainText().endswith("\n"):
            self._write("", newline=True)
        crashed = status == QProcess.ExitStatus.CrashExit
        if crashed:
            self._write("[stopped]", _Colors.SYS)
        elif code:
            self._write(f"[exit code {code}]", _Colors.ERR)
        if self.proc is p:
            self.proc = None
        p.deleteLater()
        self._set_running(False)
        self.input.setFocus()

    def stop(self):
        if not self.running():
            return
        pid = int(self.proc.processId() or 0)
        if IS_WIN and pid:                               # kill the whole tree (cmd + the program it started)
            try:
                subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, timeout=10,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            except Exception:
                self.proc.kill()
        else:
            self.proc.kill()
        self._sys("^C")

    def shutdown(self):
        """Called when the window closes: never leave a child process behind."""
        if self.running():
            self.stop()
            self.proc.waitForFinished(1500)
