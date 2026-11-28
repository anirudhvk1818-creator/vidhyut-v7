"""Cloudflare Workers AI image studio. Credentials are stored in the OS keyring when available."""
import base64
import json
import re
import threading
import time
from pathlib import Path
from urllib.parse import quote

import requests
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import (QComboBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit,
                             QMessageBox, QPushButton, QPlainTextEdit, QVBoxLayout, QWidget)

from core import config


DEFAULT_MODEL = "@cf/black-forest-labs/flux-1-schnell"
API_ROOT = "https://api.cloudflare.com/client/v4/accounts"


class ImageStudio(QWidget):
    finished = pyqtSignal(str, str)
    connection_finished = pyqtSignal(bool, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.current_path = ""
        self.finished.connect(self._done)
        self.connection_finished.connect(self._connection_done)
        lay = QVBoxLayout(self)
        lay.setSpacing(9)
        intro = QLabel("CLOUDFLARE WORKERS AI  ·  Generate images with FLUX.1 Schnell. Images are saved in Pictures/VIDHYUT.")
        intro.setWordWrap(True)
        intro.setStyleSheet("color:#7fa3b8; font-size:11px;")
        lay.addWidget(intro)

        accountrow = QHBoxLayout()
        self.account_id = QLineEdit(config.get_secret("cloudflare_account_id"))
        self.account_id.setPlaceholderText("Cloudflare Account ID")
        accountrow.addWidget(self.account_id, 1)
        lay.addLayout(accountrow)

        keyrow = QHBoxLayout()
        self.key = QLineEdit(config.get_secret("cloudflare_api_token"))
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.key.setPlaceholderText("Cloudflare Workers AI API Token")
        savekey = QPushButton("SAVE CREDENTIALS")
        savekey.clicked.connect(self.save_credentials)
        self.test_btn = QPushButton("TEST CONNECTION")
        self.test_btn.clicked.connect(self.test_connection)
        keyrow.addWidget(self.key, 1)
        keyrow.addWidget(savekey)
        keyrow.addWidget(self.test_btn)
        lay.addLayout(keyrow)

        modelrow = QHBoxLayout()
        modelrow.addWidget(QLabel("MODEL"))
        self.model = QComboBox()
        self.model.setEditable(True)
        self.model.addItems([DEFAULT_MODEL, "@cf/black-forest-labs/flux-2-klein-4b"])
        self.model.setCurrentText(config.get("cloudflare_image_model") or DEFAULT_MODEL)
        modelrow.addWidget(self.model, 1)
        lay.addLayout(modelrow)

        self.prompt = QPlainTextEdit()
        self.prompt.setPlaceholderText("Describe your image in detail… e.g. cinematic futuristic city at sunset, ultra detailed, 16:9")
        self.prompt.setMaximumHeight(110)
        lay.addWidget(self.prompt)

        actions = QHBoxLayout()
        self.generate_btn = QPushButton("✦ GENERATE IMAGE")
        self.generate_btn.setObjectName("gold")
        self.generate_btn.clicked.connect(self.generate)
        self.regen_btn = QPushButton("↻ REGENERATE")
        self.regen_btn.clicked.connect(self.generate)
        self.download_btn = QPushButton("⬇ SAVE AS…")
        self.download_btn.clicked.connect(self.save_as)
        self.download_btn.setEnabled(False)
        actions.addWidget(self.generate_btn)
        actions.addWidget(self.regen_btn)
        actions.addWidget(self.download_btn)
        lay.addLayout(actions)

        self.status = QLabel("Ready. Enter your Cloudflare Account ID and Workers AI API Token, then save credentials.")
        self.status.setWordWrap(True)
        self.status.setStyleSheet("color:#7fa3b8;")
        lay.addWidget(self.status)
        self.preview = QLabel("IMAGE PREVIEW")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumHeight(260)
        self.preview.setStyleSheet("border:1px solid rgba(60,225,245,70); color:#5f8f9b; background:rgba(2,9,14,100);")
        lay.addWidget(self.preview, 1)

    def _credentials(self):
        account = self.account_id.text().strip() or config.get_secret("cloudflare_account_id")
        token = self.key.text().strip() or config.get_secret("cloudflare_api_token")
        return account, token

    def save_credentials(self):
        account, token = self._credentials()
        if not account or not token:
            QMessageBox.warning(self, "Cloudflare", "Cloudflare Account ID aur Workers AI API Token dono enter karo.")
            return
        config.set_secret("cloudflare_account_id", account)
        config.set_secret("cloudflare_api_token", token)
        self.account_id.setText(account)
        self.key.setText(token)
        self.status.setText("Cloudflare credentials saved securely (OS keyring where available). Ab TEST CONNECTION dabao.")

    def test_connection(self):
        account, token = self._credentials()
        if not account or not token:
            QMessageBox.warning(self, "Cloudflare", "Pehle Account ID aur API Token enter karke SAVE CREDENTIALS dabao.")
            return
        self.test_btn.setEnabled(False)
        self.status.setText("Checking Cloudflare Workers AI credentials…")
        threading.Thread(target=self._test_worker, args=(account, token), daemon=True).start()

    def _test_worker(self, account, token):
        try:
            url = f"{API_ROOT}/{quote(account, safe='')}/ai/models"
            r = requests.get(url, headers={"Authorization": f"Bearer {token}"}, timeout=(15, 35))
            if r.status_code >= 400:
                try:
                    body = r.json()
                    detail = "; ".join(x.get("message", str(x)) for x in body.get("errors", [])) or r.text[:300]
                except Exception:
                    detail = r.text[:300]
                raise RuntimeError(f"Cloudflare HTTP {r.status_code}: {detail}")
            data = r.json()
            if data.get("success") is False:
                raise RuntimeError(str(data.get("errors") or "Cloudflare rejected the credentials")[:300])
            self.connection_finished.emit(True, "Cloudflare Workers AI connection successful. Credentials verified!")
        except Exception as exc:
            self.connection_finished.emit(False, str(exc))

    def _connection_done(self, ok, message):
        self.test_btn.setEnabled(True)
        self.status.setText(("✓ " if ok else "Connection failed: ") + message)

    def generate(self):
        prompt = self.prompt.toPlainText().strip()
        account, token = self._credentials()
        if not prompt:
            QMessageBox.information(self, "Cloudflare", "Pehle image ka prompt likho.")
            return
        if not account or not token:
            QMessageBox.warning(self, "Cloudflare", "Cloudflare Account ID aur Workers AI API Token save karo.")
            return
        if len(prompt) > 2048:
            QMessageBox.warning(self, "Cloudflare", "FLUX.1 Schnell prompt maximum 2048 characters ka ho sakta hai.")
            return
        model = self.model.currentText().strip() or DEFAULT_MODEL
        config.set_many(cloudflare_image_model=model)
        config.set_secret("cloudflare_account_id", account)
        config.set_secret("cloudflare_api_token", token)
        self.generate_btn.setEnabled(False)
        self.regen_btn.setEnabled(False)
        self.download_btn.setEnabled(False)
        self.status.setText("Generating with Cloudflare Workers AI…")
        threading.Thread(target=self._generate_worker, args=(prompt, model, account, token), daemon=True).start()

    def _generate_worker(self, prompt, model, account, token):
        try:
            url = f"{API_ROOT}/{quote(account, safe='')}/ai/run/{quote(model, safe='@/') }"
            response = requests.post(url, headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json", "Accept": "application/json, image/*"},
                                     json={"prompt": prompt, "steps": 4}, timeout=(20, 240))
            if response.status_code >= 400:
                try:
                    body = response.json()
                    detail = "; ".join(x.get("message", str(x)) for x in body.get("errors", [])) or str(body)[:350]
                except Exception:
                    detail = response.text[:350] if response.text else response.reason
                raise RuntimeError(f"Cloudflare HTTP {response.status_code}: {detail}")
            ctype = response.headers.get("content-type", "").lower()
            if ctype.startswith("image/"):
                image_bytes = response.content
                ext = ".png" if "png" in ctype else ".jpg"
            else:
                try:
                    payload = response.json()
                except Exception as exc:
                    raise RuntimeError("Cloudflare returned an unexpected response instead of an image.") from exc
                if payload.get("success") is False:
                    errors = payload.get("errors") or []
                    detail = "; ".join(x.get("message", str(x)) for x in errors) or "Image generation failed"
                    raise RuntimeError(detail)
                result = payload.get("result") or {}
                encoded = result.get("image") if isinstance(result, dict) else None
                if not encoded:
                    raise RuntimeError("Cloudflare response did not contain a generated image.")
                image_bytes = base64.b64decode(encoded)
                ext = ".jpg"
            if not image_bytes:
                raise RuntimeError("Cloudflare returned an empty image.")
            out = Path.home() / "Pictures" / "VIDHYUT"
            out.mkdir(parents=True, exist_ok=True)
            base = re.sub(r"[^\w-]+", "_", prompt[:36]).strip("_") or "image"
            path = out / f"{base}_{time.strftime('%Y%m%d_%H%M%S')}{ext}"
            path.write_bytes(image_bytes)
            self.finished.emit(str(path), "")
        except Exception as exc:
            self.finished.emit("", str(exc))

    def _done(self, path, error):
        self.generate_btn.setEnabled(True)
        self.regen_btn.setEnabled(True)
        if error:
            self.status.setText("Generation failed: " + error)
            return
        self.current_path = path
        pix = QPixmap(path)
        self.preview.setPixmap(pix.scaled(self.preview.size(), Qt.AspectRatioMode.KeepAspectRatio,
                                          Qt.TransformationMode.SmoothTransformation))
        self.download_btn.setEnabled(True)
        self.status.setText("Image generated with Cloudflare and saved: " + path)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.current_path:
            pix = QPixmap(self.current_path)
            self.preview.setPixmap(pix.scaled(self.preview.size(), Qt.AspectRatioMode.KeepAspectRatio,
                                              Qt.TransformationMode.SmoothTransformation))

    def save_as(self):
        if not self.current_path:
            return
        target, _ = QFileDialog.getSaveFileName(self, "Save generated image", Path(self.current_path).name,
                                                "Images (*.png *.jpg *.jpeg *.webp)")
        if target:
            try:
                import shutil
                shutil.copy2(self.current_path, target)
                self.status.setText("Saved copy: " + target)
            except Exception as exc:
                QMessageBox.warning(self, "VIDHYUT", str(exc))
