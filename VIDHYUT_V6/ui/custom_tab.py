"""UI for user-made tabs (see core/custom_tabs.py): a searchable table + add/edit dialogs + lock switch."""
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QFormLayout, QHBoxLayout, QHeaderView,
                             QInputDialog, QLabel, QLineEdit, QMessageBox, QPushButton, QTableWidget,
                             QTableWidgetItem, QVBoxLayout, QWidget)

from core import custom_tabs as store
from core.events import bus

MASK = "••••••••"


class RowDialog(QDialog):
    """Add / edit one entry. Secret columns (Password ...) are hidden while typing."""

    def __init__(self, tab, values=None, parent=None):
        super().__init__(parent)
        self.tab = tab
        self.setWindowTitle(("EDIT ENTRY — " if values else "NEW ENTRY — ") + tab["name"])
        self.setModal(True)
        self.setMinimumWidth(460)
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.edits = {}
        for c in tab["columns"]:
            e = QLineEdit((values or {}).get(c["name"], ""))
            if c["secret"]:
                e.setEchoMode(QLineEdit.EchoMode.Password)
            self.edits[c["name"]] = e
            form.addRow(QLabel(c["name"] + (" 🔑" if c["secret"] else "") + ":"), e)
        lay.addLayout(form)
        if any(c["secret"] for c in tab["columns"]):
            show = QCheckBox("Show hidden fields while typing")
            show.toggled.connect(lambda on: [e.setEchoMode(QLineEdit.EchoMode.Normal if on else QLineEdit.EchoMode.Password)
                                             for c in tab["columns"] if c["secret"] for e in (self.edits[c["name"]],)])
            lay.addWidget(show)
        row = QHBoxLayout()
        row.addStretch()
        cancel, ok = QPushButton("CANCEL"), QPushButton("SAVE")
        cancel.setObjectName("deny")
        ok.setObjectName("approve")
        ok.setDefault(True)
        cancel.clicked.connect(self.reject)
        ok.clicked.connect(self.accept)
        row.addWidget(cancel)
        row.addWidget(ok)
        lay.addLayout(row)
        next(iter(self.edits.values())).setFocus()
        for e in self.edits.values():
            e.returnPressed.connect(self.accept)

    def values(self):
        return {k: e.text() for k, e in self.edits.items()}


class NewTabDialog(QDialog):
    """Make a new tab by hand (the chat assistant can also do it: 'logins naam ka tab banao')."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("NEW TAB")
        self.setModal(True)
        self.setMinimumWidth(520)
        lay = QVBoxLayout(self)
        t = QLabel("＋  NEW TAB")
        t.setObjectName("approvalTitle")
        lay.addWidget(t)
        form = QFormLayout()
        self.preset = QComboBox()
        self.preset.addItems(list(store.PRESETS))
        self.name = QLineEdit()
        self.name.setPlaceholderText("e.g. Logins")
        self.name.setMaxLength(store.MAX_NAME)
        self.icon = QComboBox()
        self.icon.addItems(store.ICONS)
        self.cols = QLineEdit()
        self.lock = QCheckBox("Lock this tab with my VIDHYUT password")
        form.addRow("Template", self.preset)
        form.addRow("Tab name", self.name)
        form.addRow("Icon", self.icon)
        form.addRow("Columns", self.cols)
        lay.addLayout(form)
        hint = QLabel("Columns are comma-separated. Put a * after a column to hide + encrypt it (e.g. Password*).")
        hint.setWordWrap(True)
        hint.setStyleSheet("color:#7fa3b8;")
        lay.addWidget(hint)
        lay.addWidget(self.lock)
        self.msg = QLabel("")
        self.msg.setStyleSheet("color:#ff4d5e;")
        lay.addWidget(self.msg)
        row = QHBoxLayout()
        row.addStretch()
        cancel, ok = QPushButton("CANCEL"), QPushButton("CREATE TAB")
        cancel.setObjectName("deny")
        ok.setObjectName("approve")
        ok.setDefault(True)
        cancel.clicked.connect(self.reject)
        ok.clicked.connect(self._submit)
        row.addWidget(cancel)
        row.addWidget(ok)
        lay.addLayout(row)
        self.preset.currentTextChanged.connect(self._preset)
        self._preset(self.preset.currentText())
        self.name.setFocus()

    def _preset(self, key):
        icon, cols, locked = store.PRESETS[key]
        self.icon.setCurrentText(icon)
        self.cols.setText(cols)
        self.lock.setChecked(locked)
        if key.startswith("Logins") and not self.name.text().strip():
            self.name.setText("Logins")

    def _submit(self):
        if not store.clean_name(self.name.text()):
            self.msg.setText("Please give the tab a name.")
            return
        self.accept()

    def result_args(self):
        return dict(name=self.name.text(), columns=self.cols.text(), icon=self.icon.currentText(),
                    locked=self.lock.isChecked())


class CustomTab(QWidget):
    """One user-made tab. `on_set_lock(tab_id, want_locked)` and `on_delete(tab_id)` are handled by the main window
    (they need the password dialogs / tab bookkeeping)."""

    def __init__(self, tab_id, on_set_lock, on_delete, parent=None):
        super().__init__(parent)
        self.tab_id, self.on_set_lock, self.on_delete = tab_id, on_set_lock, on_delete
        self.reveal = False
        self._tab = {"columns": [], "rows": [], "locked": False}
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)

        top = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("🔎 search …")
        self.search.textChanged.connect(self._filter)
        self.count = QLabel("")
        self.count.setStyleSheet("color:#5f8f9b;")
        top.addWidget(self.search, 1)
        top.addWidget(self.count)
        lay.addLayout(top)

        self.table = QTableWidget(0, 0)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.cellDoubleClicked.connect(self._dbl)
        lay.addWidget(self.table, 1)

        self.status = QLabel("")
        self.status.setStyleSheet("color:#19e68c;font-size:10px;")
        lay.addWidget(self.status)

        r1 = QHBoxLayout()
        self.b_add = self._btn("＋ ADD ENTRY", self.add, "gold")
        self.b_edit = self._btn("EDIT", self.edit)
        self.b_del = self._btn("DELETE", self.delete, "deny")
        self.b_copy = self._btn("📋 COPY SECRET", self.copy_secret)
        self.b_show = self._btn("👁 SHOW", self.toggle_reveal)
        for b in (self.b_add, self.b_edit, self.b_del, self.b_copy, self.b_show):
            r1.addWidget(b)
        lay.addLayout(r1)
        r2 = QHBoxLayout()
        self.b_col = self._btn("＋ COLUMN", self.add_column)
        self.b_lock = self._btn("", self._lock_clicked)
        self.b_rmtab = self._btn("🗑 DELETE TAB", self._delete_tab, "deny")
        for b in (self.b_col, self.b_lock, self.b_rmtab):
            r2.addWidget(b)
        lay.addLayout(r2)

        bus.tab_rows_changed.connect(lambda tid: self.refresh() if tid == self.tab_id else None)
        self.refresh()

    @staticmethod
    def _btn(text, fn, name=""):
        b = QPushButton(text)
        if name:
            b.setObjectName(name)
        b.clicked.connect(fn)
        return b

    # ---------------------------------------------------------------- data -> table
    def refresh(self):
        tab = store.get_tab(self.tab_id)
        if not tab:
            return
        self._tab = tab
        cols = [c["name"] + (" 🔑" if c["secret"] else "") for c in tab["columns"]]
        keep = self.selected_row_id()
        self.table.setColumnCount(len(cols))
        self.table.setHorizontalHeaderLabels(cols)
        self.table.setRowCount(len(tab["rows"]))
        for i, r in enumerate(tab["rows"]):
            for j, c in enumerate(tab["columns"]):
                raw = r["values"].get(c["name"], "")
                if c["secret"]:
                    text = (store.decrypt(raw) if self.reveal else MASK) if raw else ""
                else:
                    text = raw
                it = QTableWidgetItem(text)
                it.setData(Qt.ItemDataRole.UserRole, r["id"])
                self.table.setItem(i, j, it)
            if keep == r["id"]:
                self.table.selectRow(i)
        has_secret = bool(store.secret_names(tab))
        self.b_copy.setVisible(has_secret)
        self.b_show.setVisible(has_secret)
        self.b_show.setText("🙈 HIDE" if self.reveal else "👁 SHOW")
        self.b_lock.setText("🔒 LOCKED — click to unlock" if tab["locked"] else "🔓 NOT LOCKED — click to lock")
        self.b_lock.setObjectName("approve" if tab["locked"] else "gold")
        st = self.b_lock.style()                                  # re-apply the stylesheet for the new objectName
        st.unpolish(self.b_lock)
        st.polish(self.b_lock)
        self.count.setText(f"{len(tab['rows'])} entr{'y' if len(tab['rows']) == 1 else 'ies'}")
        self._filter(self.search.text())

    def _filter(self, text):
        t = (text or "").strip().lower()
        secret_cols = {j for j, c in enumerate(self._tab["columns"]) if c["secret"]}     # never search inside secrets
        for i in range(self.table.rowCount()):
            hit = not t or any(t in (self.table.item(i, j).text().lower() if self.table.item(i, j) else "")
                               for j in range(self.table.columnCount()) if j not in secret_cols)
            self.table.setRowHidden(i, not hit)

    def selected_row_id(self):
        r = self.table.currentRow()
        it = self.table.item(r, 0) if r >= 0 else None
        return it.data(Qt.ItemDataRole.UserRole) if it else None

    def _row(self, row_id):
        return next((r for r in self._tab["rows"] if r["id"] == row_id), None)

    def _plain_values(self, row):
        sec = set(store.secret_names(self._tab))
        return {k: (store.decrypt(v) if k in sec else v) for k, v in row["values"].items()}

    def _say(self, text, ok=True):
        self.status.setStyleSheet("color:%s;font-size:10px;" % ("#19e68c" if ok else "#ffb800"))
        self.status.setText(text)
        QTimer.singleShot(5000, lambda: self.status.setText(""))

    # ---------------------------------------------------------------- actions
    def add(self):
        d = RowDialog(self._tab, parent=self)
        if d.exec():
            store.add_row(self.tab_id, d.values())

    def edit(self, *_):
        row = self._row(self.selected_row_id())
        if not row:
            return self._say("Select an entry first.", False)
        d = RowDialog(self._tab, self._plain_values(row), self)
        if d.exec():
            store.update_row(self.tab_id, row["id"], d.values())

    def delete(self):
        row = self._row(self.selected_row_id())
        if not row:
            return self._say("Select an entry first.", False)
        if QMessageBox.question(self, "VIDHYUT", "Delete this entry?") == QMessageBox.StandardButton.Yes:
            store.delete_row(self.tab_id, row["id"])

    def add_column(self):
        name, ok = QInputDialog.getText(self, "New column", "Column name (add * at the end to hide + encrypt it):")
        if ok and name.strip():
            secret = name.strip().endswith("*")
            if not store.add_column(self.tab_id, name, secret):
                self._say("Could not add that column (duplicate name or limit reached).", False)

    def toggle_reveal(self):
        self.reveal = not self.reveal
        self.refresh()

    def copy_secret(self, col_name=None):
        row = self._row(self.selected_row_id())
        if not row:
            return self._say("Select an entry first.", False)
        secrets = store.secret_names(self._tab)
        col = col_name if isinstance(col_name, str) else secrets[0]
        if len(secrets) > 1 and not isinstance(col_name, str):
            col, ok = QInputDialog.getItem(self, "Copy which?", "Secret column:", secrets, 0, False)
            if not ok:
                return
        value = store.decrypt(row["values"].get(col, ""))
        if not value:
            return self._say(f"'{col}' is empty for this entry.", False)
        cb = QGuiApplication.clipboard()
        cb.setText(value)
        QTimer.singleShot(20000, lambda v=value: cb.clear() if cb.text() == v else None)
        self._say(f"✔ {col} copied — clipboard clears itself in 20 s.")

    def _dbl(self, r, c):
        cols = self._tab["columns"]
        if 0 <= c < len(cols) and cols[c]["secret"]:
            self.copy_secret(cols[c]["name"])
        else:
            self.edit()

    def _lock_clicked(self):
        self.on_set_lock(self.tab_id, not self._tab["locked"])

    def _delete_tab(self):
        n = len(self._tab["rows"])
        if QMessageBox.question(self, "VIDHYUT", f"Delete the whole tab '{self._tab.get('name', '')}'"
                                                 f"{f' and its {n} entries' if n else ''}? This cannot be undone."
                                ) == QMessageBox.StandardButton.Yes:
            self.on_delete(self.tab_id)

    def hideEvent(self, e):
        """Leaving the tab hides secrets again."""
        if self.reveal:
            self.reveal = False
            self.refresh()
        super().hideEvent(e)
