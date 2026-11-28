"""DEV AGENT tab: workspace, scan / auto-fix / tests, tree diagram, backups + rollback, starter projects.

Every button runs the same code as the chat tools (core/dev_agent), in a background thread so the HUD never freezes.
"""
import threading
import traceback
from pathlib import Path

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                             QMessageBox, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget)

from core import config
from core.dev_agent import backup, engine, git_integration, languages, runner, safety, scaffold, scanner, tree, app_builder


def _approver(action, fields, note=""):
    from core.approvals import request_approval
    return request_approval(action, fields, note=note) is not None


class DevTab(QWidget):
    output = pyqtSignal(str)
    backups_ready = pyqtSignal(list)

    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        info = QLabel("Dev Agent: kisi bhi language mein code likhta, scan karta, errors khud fix karta hai. Har change se pehle "
                      "backup, baad mein tests, fail hone par automatic rollback. Sirf neeche wale workspace folder mein kaam karta hai.")
        info.setWordWrap(True)
        info.setStyleSheet("color:#7fa8b4;")
        lay.addWidget(info)

        ws = QHBoxLayout()
        ws.addWidget(QLabel("WORKSPACE"))
        self.ws_label = QLabel()
        self.ws_label.setStyleSheet("color:#3ce1f5;")
        ws.addWidget(self.ws_label, 1)
        b = QPushButton("CHANGE …")
        b.clicked.connect(self.choose_workspace)
        ws.addWidget(b)
        lay.addLayout(ws)

        opts = QHBoxLayout()
        self.chk = {}
        for key, text in (("dev_auto_fix", "Errors bina pooche fix karo"), ("dev_auto_tests", "Change ke baad tests chalao"),
                          ("dev_git", "Git history (local commits)")):
            c = QCheckBox(text)
            c.setChecked(bool(config.get(key)))
            c.toggled.connect(lambda v, k=key: config.set_many(**{k: bool(v)}))
            self.chk[key] = c
            opts.addWidget(c)
        opts.addStretch()
        lay.addLayout(opts)

        row = QHBoxLayout()
        for text, fn in (("SCAN", self.do_scan), ("TREE", self.do_tree), ("RUN TESTS", self.do_tests),
                         ("AUTO-FIX", self.do_autofix), ("GIT LOG", self.do_gitlog), ("LANGUAGES", self.do_langs),
                         ("SELF-UPDATE STATUS", self.do_self_update_status), ("BUILD SELF-UPDATE", self.do_self_update)):
            btn = QPushButton(text)
            btn.clicked.connect(fn)
            row.addWidget(btn)
        lay.addLayout(row)

        new = QHBoxLayout()
        new.addWidget(QLabel("NEW PROJECT"))
        self.lang = QComboBox()
        self.lang.addItems(scaffold.languages_available())
        self.pname = QLineEdit()
        self.pname.setPlaceholderText("project name")
        go = QPushButton("CREATE")
        go.clicked.connect(self.do_create)
        new.addWidget(self.lang)
        new.addWidget(self.pname, 1)
        new.addWidget(go)
        lay.addLayout(new)

        webrow = QHBoxLayout()
        webrow.addWidget(QLabel("WEBSITE / APP BUILDER"))
        self.web_kind = QComboBox()
        self.web_kind.addItem("Full-stack (Flask + SQLite + HTML/CSS/JS)", "fullstack")
        self.web_kind.addItem("Static website (HTML/CSS/JS)", "static")
        self.web_name = QLineEdit()
        self.web_name.setPlaceholderText("website / app project name")
        webcreate = QPushButton("GENERATE")
        webcreate.clicked.connect(self.do_web_create)
        webrow.addWidget(self.web_kind)
        webrow.addWidget(self.web_name, 1)
        webrow.addWidget(webcreate)
        lay.addLayout(webrow)

        approw = QHBoxLayout()
        approw.addWidget(QLabel("PROJECT FOLDER"))
        self.app_folder = QLineEdit()
        self.app_folder.setPlaceholderText("e.g. my-website")
        approw.addWidget(self.app_folder, 1)
        for label, fn in (("DEBUG + TEST", self.do_app_debug), ("BROWSER TEST", self.do_browser_test),
                          ("BUILD EXE", self.do_build_exe), ("EXPORT ZIP", self.do_export_zip),
                          ("GIT STATUS", self.do_git_status)):
            btn = QPushButton(label)
            btn.clicked.connect(fn)
            approw.addWidget(btn)
        lay.addLayout(approw)

        self.out = QPlainTextEdit()
        self.out.setReadOnly(True)
        self.out.setPlaceholderText("Results appear here …")
        lay.addWidget(self.out, 3)

        lay.addWidget(QLabel("BACKUPS  (har change se pehle auto-save)"))
        self.blist = QListWidget()
        lay.addWidget(self.blist, 1)
        brow = QHBoxLayout()
        for text, fn, name in (("REFRESH", self.refresh_backups, ""), ("ROLLBACK SELECTED", self.do_rollback, "deny")):
            btn = QPushButton(text)
            if name:
                btn.setObjectName(name)
            btn.clicked.connect(fn)
            brow.addWidget(btn)
        lay.addLayout(brow)

        self.output.connect(self._append)
        self.backups_ready.connect(self._fill_backups)
        self.refresh_ws()
        self.refresh_backups()

    # ---------------------------------------------------------------- helpers
    def _append(self, text):
        self.out.appendPlainText(text + "\n" + "─" * 60)

    def _bg(self, fn):
        def run():
            try:
                self.output.emit(str(fn()))
            except safety.SafetyError as exc:
                self.output.emit(f"BLOCKED by safety rules: {exc}")
            except Exception:                                   # noqa
                self.output.emit("ERROR:\n" + traceback.format_exc()[-1500:])
            self.refresh_backups()
        threading.Thread(target=run, daemon=True, name="dev-tab").start()

    def refresh_ws(self):
        try:
            self.ws_label.setText(str(engine.workspace()))
        except safety.SafetyError as exc:
            self.ws_label.setText(f"⚠ {exc}")

    def choose_workspace(self):
        folder = QFileDialog.getExistingDirectory(self, "Choose Dev Agent workspace",
                                                  self.ws_label.text() if Path(self.ws_label.text()).is_dir() else str(Path.home()))
        if not folder:
            return
        problem = safety.workspace_problem(Path(folder).resolve())
        if problem:
            QMessageBox.warning(self, "VIDHYUT", problem)
            return
        config.set_many(coding_workspace=folder)
        self.refresh_ws()
        self.refresh_backups()

    # ---------------------------------------------------------------- actions
    def do_scan(self):
        def job():
            root = engine.workspace()
            rep = scanner.scan_project(root)
            out = rep.text(80)
            for e in rep.errors[:5]:
                out += f"\n\n{e.file}:{e.line}\n{scanner.context(root, e.file, e.line)}"
            return out
        self._bg(job)

    def do_tree(self):
        self._bg(lambda: tree.render(engine.workspace(), depth=5))

    def do_tests(self):
        self._bg(lambda: runner.run(engine.workspace()).text())

    def do_autofix(self):
        self._bg(lambda: engine.auto_fix(engine.workspace(), _approver))

    def do_gitlog(self):
        self._bg(lambda: git_integration.log(engine.workspace(), 15))

    def do_langs(self):
        self._bg(languages.supported_text)

    def do_self_update_status(self):
        from core.dev_agent import self_updater
        self._bg(lambda: self_updater.status(engine.workspace()))

    def do_self_update(self):
        from core.dev_agent import self_updater
        self._bg(lambda: self_updater.build_and_schedule(engine.workspace(), _approver))

    def do_create(self):
        name = self.pname.text().strip()
        if not name:
            QMessageBox.information(self, "VIDHYUT", "Project ka naam likho.")
            return

        def job():
            files, info = scaffold.files_for(self.lang.currentText(), name)
            if files is None:
                return info
            return engine.apply_changes(engine.workspace(), files, f"create {self.lang.currentText()} project {name}", _approver)
        self._bg(job)

    def _selected_project(self):
        value = self.app_folder.text().strip()
        if not value:
            QMessageBox.information(self, "VIDHYUT", "Project folder ka naam likho, jaise my-website.")
            return None
        return value

    def do_web_create(self):
        name = self.web_name.text().strip()
        if not name:
            QMessageBox.information(self, "VIDHYUT", "Website/app ka naam likho.")
            return
        kind = self.web_kind.currentData()
        def job():
            files = app_builder.create_web_project(engine.workspace(), name, kind=kind)
            result = engine.apply_changes(engine.workspace(), files, f"create {kind} website project {name}", _approver)
            return str(result)
        self._bg(job)

    def do_app_debug(self):
        folder = self._selected_project()
        if folder: self._bg(lambda: app_builder.debug_project(engine.workspace(), folder, _approver))

    def do_browser_test(self):
        folder = self._selected_project()
        if folder: self._bg(lambda: app_builder.browser_test(engine.workspace(), folder))

    def do_build_exe(self):
        folder = self._selected_project()
        if folder: self._bg(lambda: app_builder.package_exe(engine.workspace(), folder, "app.py", _approver))

    def do_export_zip(self):
        folder = self._selected_project()
        if folder: self._bg(lambda: app_builder.export_zip(engine.workspace(), folder, approver=_approver))

    def do_git_status(self):
        folder = self._selected_project()
        if folder: self._bg(lambda: app_builder.git_status(engine.workspace(), folder))

    def refresh_backups(self):
        try:
            self.backups_ready.emit(backup.list_backups(engine.workspace(), 30))
        except Exception:                                       # noqa
            self.backups_ready.emit([])

    def _fill_backups(self, rows):
        self.blist.clear()
        for m in rows:
            self.blist.addItem(f"{m['id']}   {m['time']}   {len(m['files'])} file(s)   {'(restored) ' if m.get('restored') else ''}{m.get('label', '')}")

    def do_rollback(self):
        item = self.blist.currentItem()
        if not item:
            QMessageBox.information(self, "VIDHYUT", "Pehle list se ek backup chuno.")
            return
        bid = item.text().split()[0]
        if QMessageBox.question(self, "Rollback", f"Backup {bid} restore karein? Us change ki files wapas purani ho jayengi.") \
                != QMessageBox.StandardButton.Yes:
            return

        def job():
            root = engine.workspace()
            m = next((x for x in backup.list_backups(root, 100) if x["id"] == bid), None)
            if not m:
                return "Backup not found."
            backup.snapshot(root, [f["rel"] for f in m["files"]], f"before rollback of {bid}")
            return backup.restore(bid, root)[1]
        self._bg(job)
