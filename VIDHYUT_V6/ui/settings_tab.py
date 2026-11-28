import shutil
import threading

import os

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtGui import QColor, QFont
from PyQt6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QFileDialog, QFontComboBox, QFormLayout, QHBoxLayout,
                             QInputDialog, QLabel, QLineEdit, QListWidget, QMessageBox, QPlainTextEdit, QPushButton,
                             QScrollArea, QSpinBox, QVBoxLayout, QWidget)

from core import config, folders
from core.gemini_engine import engine
from services import chrome_profiles
from ui.lock_dialog import LockSection

EN_VOICES = ["en-IN-PrabhatNeural", "en-IN-NeerjaNeural", "en-GB-RyanNeural", "en-US-GuyNeural", "en-US-AriaNeural"]
HI_VOICES = ["hi-IN-MadhurNeural", "hi-IN-SwaraNeural"]
PERSONAS = [
    ("Normal (default)", ""),
    ("😎 Sarcastic + taunts", "Bahut sarcastic aur taunts (halke-phulke tane) se bhara reply do. Meri thodi khinchai karo, "
                              "lekin pyaar se, aur kaam hamesha sahi karo."),
    ("🤣 Desi funny", "Ekdum desi, mazedaar andaaz me jawab do - jokes, filmi dialogues aur thoda masala, lekin kaam ki baat saaf rakho."),
    ("🎩 Professional", "Formal, polite aur professional tone me jawab do. Seedha point par aao, koi slang nahi."),
    ("💪 Motivational", "Har jawab motivational coach ki tarah do - josh, positive energy, aur chhota sa push."),
    ("🧑‍🏫 Teacher", "Ek patient teacher ki tarah samjhao: simple words, chhote examples, aur end me ek quick tip."),
    ("✍ Custom (type below)", None),
]
SECTION = "color:#ffb800; font-weight:700; letter-spacing:3px; font-size:11px; padding-top:10px;"


class SettingsTab(QWidget):
    _models = pyqtSignal(list, str)
    _gh_result = pyqtSignal(str, str)

    def __init__(self, on_saved, on_test_voice, on_lock_now=None):
        super().__init__()
        self.on_saved, self.on_test_voice = on_saved, on_test_voice
        self.on_lock_now = on_lock_now
        self._models.connect(self._models_done)
        self._gh_result.connect(self._gh_done)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setStyleSheet("background: transparent;")
        outer.addWidget(scroll)
        page = QWidget()
        page.setStyleSheet("background: transparent;")
        scroll.setWidget(page)
        lay = QVBoxLayout(page)
        form = QFormLayout()

        self.key = QLineEdit(config.get_secret("gemini_api_key"))
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.key.setPlaceholderText("Google AI Studio API key (aistudio.google.com/apikey)")
        self.model = QComboBox()
        self.model.setEditable(True)
        self.model.addItem(config.get("model"))
        self.model.setCurrentText(config.get("model"))
        self.image_model = QLineEdit(config.get("image_model"))
        self.image_model.setPlaceholderText("auto (DETECT MODELS)")
        self.style = QComboBox()
        for label, key in (("Hinglish (Hindi in Roman letters)", "hinglish"), ("Hindi (देवनागरी)", "hindi"), ("English", "english")):
            self.style.addItem(label, key)
        self.style.setCurrentIndex(max(0, self.style.findData(config.get("reply_style"))))
        self.sarcastic = QCheckBox("Enable sarcastic / witty replies")
        self.sarcastic.setChecked(bool(config.get("sarcastic_mode")))
        self.chrome_profile = QComboBox()
        self.refresh_chrome_profiles()
        self.voice = QComboBox()
        self.voice.setEditable(True)
        self.voice.addItems(EN_VOICES)
        self.voice.setCurrentText(config.get("voice"))
        self.hvoice = QComboBox()
        self.hvoice.setEditable(True)
        self.hvoice.addItems(HI_VOICES)
        self.hvoice.setCurrentText(config.get("hindi_voice"))
        self.name = QLineEdit(config.get("user_name"))
        self.tz = QLineEdit(config.get("timezone"))
        self.ol_id = QLineEdit(config.get("outlook_client_id"))
        self.ol_id.setPlaceholderText("Azure app (client) ID")
        self.ig_id = QLineEdit(config.get("ig_user_id"))
        self.ig_tok = QLineEdit(config.get_secret("ig_access_token"))
        self.ig_tok.setEchoMode(QLineEdit.EchoMode.Password)
        self.ha_url = QLineEdit(config.get("home_assistant_url") or "")
        self.ha_url.setPlaceholderText("http://homeassistant.local:8123")
        self.ha_token = QLineEdit(config.get_secret("home_assistant_token"))
        self.ha_token.setEchoMode(QLineEdit.EchoMode.Password)
        self.ha_token.setPlaceholderText("Home Assistant long-lived access token")
        default_workspace = os.path.join(os.path.expanduser("~"), "Documents", "VIDHYUT_WORKSPACE")
        self.coding_workspace = QLineEdit(config.get("coding_workspace") or default_workspace)
        self.coding_workspace.setPlaceholderText(default_workspace)

        form.addRow("Gemini API key", self.key)
        form.addRow("Gemini model", self.model)
        form.addRow("Image model", self.image_model)
        form.addRow("Reply language", self.style)
        form.addRow("Personality", self.sarcastic)
        form.addRow("Existing Chrome profile", self.chrome_profile)
        form.addRow("English voice (Indian)", self.voice)
        form.addRow("Hindi voice", self.hvoice)
        form.addRow("Your name", self.name)
        form.addRow("Timezone (calendar)", self.tz)
        form.addRow("Outlook Client ID", self.ol_id)
        form.addRow("Instagram User ID", self.ig_id)
        form.addRow("Instagram Access Token", self.ig_tok)
        form.addRow("Home Assistant URL (optional)", self.ha_url)
        form.addRow("Home Assistant Token (optional)", self.ha_token)
        ha_test = QPushButton("TEST HOME ASSISTANT")
        ha_test.clicked.connect(self.test_home_assistant)
        form.addRow("Smart Home connection", ha_test)
        ws_row = QHBoxLayout()
        ws_row.addWidget(self.coding_workspace, 1)
        ws_browse = QPushButton("BROWSE")
        ws_browse.clicked.connect(self.browse_coding_workspace)
        ws_row.addWidget(ws_browse)
        form.addRow("Coding Agent workspace", ws_row)
        lay.addLayout(form)
        self._build_github(lay)
        self._build_chat_look(lay)
        self._build_persona(lay)
        self._build_folders(lay)

        row = QHBoxLayout()
        b_profiles = QPushButton("REFRESH CHROME")
        b_profiles.clicked.connect(self.refresh_chrome_profiles)
        row.addWidget(b_profiles)
        b_models = QPushButton("DETECT MODELS")
        b_models.clicked.connect(self.detect_models)
        b_voice = QPushButton("TEST VOICE")
        b_voice.clicked.connect(self.on_test_voice)
        row.addWidget(b_models)
        row.addWidget(b_voice)
        for _b in (b_profiles, b_models, b_voice):
            _b.setStyleSheet("padding:8px 6px; letter-spacing:1px;")
        lay.addLayout(row)
        self.cred_lbl = QLabel()
        b_cred = QPushButton("IMPORT credentials.json (Google OAuth)")
        b_cred.setObjectName("gold")
        b_cred.clicked.connect(self.import_creds)
        lay.addWidget(b_cred)
        lay.addWidget(self.cred_lbl)
        b = QPushButton("SAVE SETTINGS")
        b.setObjectName("approve")
        b.clicked.connect(self.save)
        lay.addWidget(b)
        self.security = LockSection(on_lock_now)
        lay.addWidget(self.security)
        lay.addStretch()
        self._cred_status()


    # ------------------------------------------------------------ section helpers
    @staticmethod
    def _section(lay, text):
        lbl = QLabel(text)
        lbl.setStyleSheet(SECTION)
        lbl.setWordWrap(True)
        lay.addWidget(lbl)

    # ---- GITHUB
    def _build_github(self, lay):
        self._section(lay, "◈ GITHUB")
        row = QHBoxLayout()
        self.gh_token = QLineEdit(config.get_secret("github_token"))
        self.gh_token.setEchoMode(QLineEdit.EchoMode.Password)
        self.gh_token.setPlaceholderText("Personal access token (github.com → Settings → Developer settings → 'repo' access)")
        b = QPushButton("TEST")
        b.clicked.connect(self.test_github)
        row.addWidget(self.gh_token, 1)
        row.addWidget(b)
        lay.addLayout(row)
        self.gh_lbl = QLabel("Token save hone ke baad bolo: “mere github repos dikhao”, “projects ko push karo”.")
        self.gh_lbl.setWordWrap(True)
        self.gh_lbl.setStyleSheet("color:#648f9b; font-size:10px;")
        lay.addWidget(self.gh_lbl)

    def test_github(self):
        tok = self.gh_token.text().strip()
        if not tok:
            self.gh_lbl.setText("✖ Pehle token paste karo.")
            self.gh_lbl.setStyleSheet("color:#ff4d5e; font-size:10px;")
            return
        self.gh_lbl.setText("Checking …")

        def work():
            try:
                from services import github_service
                self._gh_result.emit(github_service.verify_token(tok), "")
            except Exception as e:  # noqa
                self._gh_result.emit("", str(e))
        threading.Thread(target=work, daemon=True).start()

    def _gh_done(self, login, err):
        if err:
            self.gh_lbl.setText("✖ " + err)
            self.gh_lbl.setStyleSheet("color:#ff4d5e; font-size:10px;")
        else:
            config.set_many(github_user=login)
            self.gh_lbl.setText(f"✔ Connected as {login}. SAVE SETTINGS dabana mat bhoolna.")
            self.gh_lbl.setStyleSheet("color:#19e68c; font-size:10px;")

    # ---- CHAT LOOK
    def _build_chat_look(self, lay):
        self._section(lay, "◈ CHAT LOOK  (message font · size · colour · style)")
        self.cf_family = QFontComboBox()
        self.cf_family.setCurrentFont(QFont(config.get("chat_font_family") or "Consolas"))
        self.cf_family.setMinimumWidth(120)
        self.cf_size = QSpinBox()
        self.cf_size.setRange(10, 40)
        self.cf_size.setSuffix(" px")
        self.cf_size.setValue(int(config.get("chat_font_size") or 17))
        self._chat_color = config.get("chat_text_color") or ""
        self.cf_color = QPushButton()
        self.cf_color.clicked.connect(self.pick_chat_color)
        self.cf_bold = QCheckBox("Bold")
        self.cf_bold.setChecked(bool(config.get("chat_bold")))
        self.cf_italic = QCheckBox("Italic")
        self.cf_italic.setChecked(bool(config.get("chat_italic")))
        b_reset = QPushButton("RESET")
        b_reset.clicked.connect(self.reset_chat_look)
        row1 = QHBoxLayout()
        row1.addWidget(self.cf_family, 1)
        row1.addWidget(self.cf_size)
        lay.addLayout(row1)
        row2 = QHBoxLayout()
        for w in (self.cf_color, self.cf_bold, self.cf_italic):
            row2.addWidget(w)
        row2.addStretch(1)
        row2.addWidget(b_reset)
        b_reset.setStyleSheet("padding:8px 10px; letter-spacing:1px;")
        lay.addLayout(row2)
        self.cf_preview = QLabel("Preview: VIDHYUT › Namaste Boss, sab systems theek hain! 0123")
        self.cf_preview.setWordWrap(True)
        self.cf_preview.setMinimumWidth(10)
        lay.addWidget(self.cf_preview)
        for sig in (self.cf_family.currentFontChanged, self.cf_size.valueChanged, self.cf_bold.toggled, self.cf_italic.toggled):
            sig.connect(lambda *_: self._update_preview())
        self._update_preview()

    def pick_chat_color(self):
        c = QColorDialog.getColor(QColor(self._chat_color or "#cdeff6"), self, "Message text colour")
        if c.isValid():
            self._chat_color = c.name()
            self._update_preview()

    def reset_chat_look(self):
        self.cf_family.setCurrentFont(QFont("Consolas"))
        self.cf_size.setValue(17)
        self.cf_bold.setChecked(False)
        self.cf_italic.setChecked(False)
        self._chat_color = ""
        self._update_preview()

    def _update_preview(self):
        col = self._chat_color or "#cdeff6"
        self.cf_color.setText("🎨 COLOUR")
        self.cf_color.setToolTip(self._chat_color or "default colour")
        self.cf_color.setStyleSheet(f"QPushButton{{color:{col}; border:1px solid {col}; padding:8px 10px; letter-spacing:1px;}}")
        self.cf_preview.setStyleSheet(
            f"color:{col}; font-family:'{self.cf_family.currentFont().family()}'; font-size:{self.cf_size.value()}px;"
            f"font-weight:{'700' if self.cf_bold.isChecked() else '400'};"
            f"font-style:{'italic' if self.cf_italic.isChecked() else 'normal'};"
            "border:1px dashed rgba(60,225,245,90); padding:8px;")

    # ---- CUSTOM REPLY STYLE
    def _build_persona(self, lay):
        self._section(lay, "◈ REPLY STYLE PROMPT  (VIDHYUT aise hi jawab dega)")
        self.persona_preset = QComboBox()
        for label, _txt in PERSONAS:
            self.persona_preset.addItem(label)
        self.persona = QPlainTextEdit(config.get("persona_prompt") or "")
        self.persona.setFixedHeight(84)
        self.persona.setPlaceholderText("Jaise: “sarcastic aur taunts se bhara reply do”  ·  “bilkul teacher ki tarah samjhao”  ·  "
                                        "“har jawab me ek shayari bhi do”\nKhali chhodo = normal VIDHYUT.")
        cur = (config.get("persona_prompt") or "").strip()
        idx = next((i for i, (_l, t) in enumerate(PERSONAS) if t is not None and t.strip() == cur), None)
        self.persona_preset.setCurrentIndex(idx if idx is not None else (0 if not cur else len(PERSONAS) - 1))
        self.persona_preset.activated.connect(self._persona_preset_chosen)
        lay.addWidget(self.persona_preset)
        lay.addWidget(self.persona)
        hint = QLabel("Ye sirf bolne ka andaaz badalta hai - approvals aur safety rules waise hi rehte hain. SAVE SETTINGS ke baad se lagu.")
        hint.setWordWrap(True)
        hint.setStyleSheet("color:#648f9b; font-size:10px;")
        lay.addWidget(hint)

    def _persona_preset_chosen(self, i):
        txt = PERSONAS[i][1]
        if txt is not None:
            self.persona.setPlainText(txt)
        else:
            self.persona.setFocus()

    # ---- FAVOURITE FOLDERS
    def _build_folders(self, lay):
        self._section(lay, "◈ FAVOURITE FOLDERS  (naam bolo, folder khul jayega)")
        self.fav_list = QListWidget()
        self.fav_list.setFixedHeight(120)
        self.fav_list.itemDoubleClicked.connect(lambda _i: self.fav_open())
        lay.addWidget(self.fav_list)
        row = QHBoxLayout()
        for text, fn, name in (("＋ ADD FOLDER", self.fav_add, "gold"), ("✎ RENAME", self.fav_rename, ""),
                               ("OPEN", self.fav_open, ""), ("✕ REMOVE", self.fav_remove, "deny")):
            b = QPushButton(text)
            if name:
                b.setObjectName(name)
            b.setStyleSheet("padding:8px 6px; letter-spacing:1px;")
            b.clicked.connect(fn)
            row.addWidget(b)
        lay.addLayout(row)
        hint = QLabel("Folder add karo, phir chat/voice me bas naam bolo - jaise “projects kholo”. Ye turant khulta hai (Gemini ka wait nahi). "
                      "Changes yahin turant save ho jaate hain.")
        hint.setWordWrap(True)
        hint.setStyleSheet("color:#648f9b; font-size:10px;")
        lay.addWidget(hint)
        self.fav_refresh()

    def fav_refresh(self):
        self.fav_list.clear()
        for name, path in sorted(folders.list_all().items(), key=lambda kv: kv[0].lower()):
            self.fav_list.addItem(f"{name}   →   {path}")
            self.fav_list.item(self.fav_list.count() - 1).setData(256, name)

    def _fav_selected(self):
        it = self.fav_list.currentItem()
        return it.data(256) if it else None

    def fav_add(self):
        path = QFileDialog.getExistingDirectory(self, "Choose a folder", os.path.expanduser("~"))
        if not path:
            return
        default = os.path.basename(path.rstrip("/\\")) or path
        name, ok = QInputDialog.getText(self, "VIDHYUT", "Is folder ko kis naam se bulaoge?\n(jaise: projects, study, movies)", text=default)
        if not ok or not name.strip():
            return
        try:
            folders.add(name, path)
        except ValueError as e:
            QMessageBox.warning(self, "VIDHYUT", str(e))
            return
        self.fav_refresh()
        engine.reset()                                    # so Gemini also knows the new name

    def fav_rename(self):
        old = self._fav_selected()
        if not old:
            return
        path = folders.list_all().get(old)
        name, ok = QInputDialog.getText(self, "VIDHYUT", "Naya naam:", text=old)
        if ok and name.strip() and path:
            folders.remove(old)
            try:
                folders.add(name, path)
            except ValueError as e:
                folders.add(old, path)
                QMessageBox.warning(self, "VIDHYUT", str(e))
            self.fav_refresh()
            engine.reset()

    def fav_open(self):
        name = self._fav_selected()
        hit = folders.find(name) if name else None
        if hit:
            try:
                folders.open_folder(hit[1])
            except Exception as e:  # noqa
                QMessageBox.warning(self, "VIDHYUT", f"Folder nahi khul paya: {e}")

    def fav_remove(self):
        name = self._fav_selected()
        if name and folders.remove(name):
            self.fav_refresh()
            engine.reset()

    def refresh_chrome_profiles(self):
        current = config.get("chrome_profile_directory") or "Default"
        self.chrome_profile.clear()
        profiles = chrome_profiles.list_profiles()
        if not profiles:
            self.chrome_profile.addItem("No Chrome profiles found", "Default")
            self.chrome_profile.setToolTip("Open Google Chrome once, then refresh this list.")
            return
        for profile in profiles:
            label = profile["name"]
            if profile["email"]:
                label += f" — {profile['email']}"
            label += f" ({profile['directory']})"
            self.chrome_profile.addItem(label, profile["directory"])
        index = self.chrome_profile.findData(current)
        self.chrome_profile.setCurrentIndex(max(0, index))

    def detect_models(self):
        key = self.key.text().strip()
        if key:
            config.set_secret("gemini_api_key", key)

        def work():
            try:
                self._models.emit(engine.list_models(), "")
            except Exception as e:  # noqa
                self._models.emit([], str(e))
        threading.Thread(target=work, daemon=True).start()

    def _models_done(self, names, err):
        if err or not names:
            QMessageBox.warning(self, "VIDHYUT", err or "No models returned. Check your API key.")
            return
        chat = [n for n in names if "image" not in n]
        imgs = [n for n in names if "image" in n]
        cur = self.model.currentText()
        self.model.clear()
        self.model.addItems(chat)
        self.model.setCurrentText(cur if cur in chat else (chat[0] if chat else cur))
        if imgs and not self.image_model.text().strip():
            self.image_model.setText(imgs[0])
        QMessageBox.information(self, "VIDHYUT", f"{len(chat)} chat models and {len(imgs)} image models found. "
                                                 "Pick one and press SAVE SETTINGS.")

    def _cred_status(self):
        ok = config.CREDENTIALS_FILE.exists()
        self.cred_lbl.setText("✔ credentials.json imported" if ok else "✖ credentials.json not imported yet")
        self.cred_lbl.setStyleSheet("color:#19e68c;" if ok else "color:#ff4d5e;")

    def import_creds(self):
        f, _ = QFileDialog.getOpenFileName(self, "Select credentials.json", "", "JSON (*.json)")
        if f:
            shutil.copy(f, config.CREDENTIALS_FILE)
            self._cred_status()

    def test_home_assistant(self):
        url = self.ha_url.text().strip().rstrip("/")
        token = self.ha_token.text().strip()
        if not url.startswith(("http://", "https://")) or not token:
            QMessageBox.warning(self, "Home Assistant", "Enter the Home Assistant URL and long-lived access token first.")
            return
        try:
            import requests
            response = requests.get(url + "/api/", headers={"Authorization": "Bearer " + token}, timeout=6)
            if response.ok:
                QMessageBox.information(self, "Home Assistant", "Connection successful! Save Settings to keep these credentials.")
            else:
                QMessageBox.warning(self, "Home Assistant", f"Connection failed: HTTP {response.status_code}. Check URL/token.")
        except Exception as exc:
            QMessageBox.warning(self, "Home Assistant", f"Could not connect: {exc}")

    def browse_coding_workspace(self):
        folder = QFileDialog.getExistingDirectory(self, "Choose Coding Agent project workspace",
                                                  self.coding_workspace.text().strip() or os.path.expanduser("~"))
        if folder:
            self.coding_workspace.setText(folder)

    def save(self):
        workspace_text = self.coding_workspace.text().strip()
        if not workspace_text:
            QMessageBox.warning(self, "VIDHYUT", "Choose a valid Coding Agent workspace folder before saving.")
            return
        workspace = os.path.abspath(os.path.expanduser(workspace_text))
        from core.dev_agent import safety
        problem = safety.workspace_problem(__import__('pathlib').Path(workspace))
        if problem:
            QMessageBox.warning(self, "VIDHYUT", problem)
            return
        try:
            os.makedirs(workspace, exist_ok=True)
            if not os.path.isdir(workspace):
                raise OSError("Workspace path is not a directory.")
        except OSError as exc:
            QMessageBox.warning(self, "VIDHYUT", f"Could not use the selected workspace: {exc}")
            return
        try:
            config.set_secret("gemini_api_key", self.key.text().strip())
            config.set_secret("ig_access_token", self.ig_tok.text().strip())
            config.set_secret("github_token", self.gh_token.text().strip())
            config.set_secret("home_assistant_token", self.ha_token.text().strip())
        except Exception as exc:
            QMessageBox.critical(self, "Secure storage unavailable",
                                 f"VIDHYUT could not securely save credentials. No plaintext fallback was used.\\n\\n{exc}")
            return
        config.set_many(home_assistant_url=self.ha_url.text().strip().rstrip("/"))
        config.set_many(coding_workspace=workspace)
        config.set_many(chat_font_family=self.cf_family.currentFont().family(), chat_font_size=self.cf_size.value(),
                        chat_text_color=self._chat_color, chat_bold=self.cf_bold.isChecked(),
                        chat_italic=self.cf_italic.isChecked(),
                        persona_prompt=self.persona.toPlainText().strip()[:900])
        if not self.gh_token.text().strip():
            config.set_many(github_user="")
        config.set_many(model=self.model.currentText().strip(), image_model=self.image_model.text().strip(),
                        reply_style=self.style.currentData(), sarcastic_mode=self.sarcastic.isChecked(),
                        chrome_profile_directory=self.chrome_profile.currentData() or "Default",
                        voice=self.voice.currentText().strip(),
                        hindi_voice=self.hvoice.currentText().strip(), user_name=self.name.text().strip() or "Boss",
                        timezone=self.tz.text().strip(), outlook_client_id=self.ol_id.text().strip(),
                        ig_user_id=self.ig_id.text().strip())
        engine.reset()
        self.on_saved()
        QMessageBox.information(self, "VIDHYUT", "Settings saved.")
