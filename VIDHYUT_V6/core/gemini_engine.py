"""Gemini brain: chat + function calling + (via a tool) Google Search grounding.

Why grounding is a separate call: not every Gemini model allows built-in Google Search and
custom function calling in the SAME request, so `web_search` is a tool that makes its own
grounded request. This works on every model.
"""
import datetime
import json
import logging
import re
import time

from google import genai
from google.genai import types

from core import config, folders, memory


class Engine:
    def __init__(self):
        self._client = None
        self._client_key = None
        self.chat = None
        self._sig = None
        self.fast = True   # low 'thinking' effort for quicker replies

    # ---------- client ----------
    def client(self):
        key = config.get_secret("gemini_api_key").strip()
        if not key:
            raise RuntimeError("No Gemini API key yet. Open the SETTINGS tab and paste your Google AI Studio key.")
        if key != self._client_key:
            self._client = genai.Client(api_key=key, http_options=types.HttpOptions(timeout=45000))
            self._client_key = key
        return self._client

    def _thinking(self):
        if not self.fast:
            return None
        try:
            return types.ThinkingConfig(thinking_level="low")
        except Exception:
            try:
                return types.ThinkingConfig(thinking_budget=512)
            except Exception:
                return None

    def reset(self):
        self.chat = None
        self._sig = None

    def _system(self):
        name = config.get("user_name") or "Boss"
        now = datetime.datetime.now().strftime("%A, %d %B %Y, %H:%M")
        style_rule = {
            "hinglish": "Reply in natural, friendly Hinglish (Hindi in Roman letters, short spoken sentences) when the user "
                        "writes Hindi/Hinglish; plain English if they write English.",
            "hindi": "Reply in simple spoken Hindi written in Devanagari (keep brand/technical words like Gmail in Latin).",
            "english": "Reply in English.",
        }.get(config.get("reply_style"), "Reply in the user's language.")
        sarcasm_rule = (
            "When sarcastic mode is ON, use light, clever, friendly sarcasm occasionally; keep it playful, "
            "never insulting, cruel, discriminatory, threatening, or sarcastic during serious/sensitive situations. "
            "When OFF, do not deliberately add sarcasm."
        ) if config.get("sarcastic_mode") else "Sarcastic mode is OFF; keep the normal helpful tone."
        persona = (config.get("persona_prompt") or "").strip()[:900]
        persona_rule = (
            "\n- CUSTOM REPLY STYLE (written by the user in SETTINGS - follow it in EVERY reply, it decides your tone, "
            "attitude and wording, in addition to the language rule): \"" + persona + "\". Playful teasing / sarcasm / "
            "taunts are fine when the style asks for them, but never hateful, discriminatory, threatening or truly "
            "hurtful, and drop the joking for serious or sensitive topics. The style changes HOW you speak only: tool "
            "results must still be reported truthfully and approval / safety rules never change."
        ) if persona else ""
        if persona and not config.get("sarcastic_mode"):
            sarcasm_rule = "The custom reply style below decides the personality; it overrides the default calm tone."
        favs = folders.list_all()
        fav_rule = ("\n- FAVOURITE FOLDERS (user's short names, open with open_favorite_folder, never ask for a path): "
                    + ", ".join(favs) + ".") if favs else ""
        facts_list = memory.list_facts()[-60:]
        facts = ("WHAT YOU REMEMBER ABOUT THE USER:\n" + "\n".join(f"- {f['text']}" for f in facts_list)) if facts_list else ""
        return (
            f"You are VIDHYUT, a personal AI assistant living on {name}'s Windows PC. "
            f"Tone: calm, sharp, slightly witty, loyal. Address the user as {name}. Now: {now}.\n"
            "RULES:\n"
            "- Replies are spoken aloud: keep them short (1-4 sentences) unless detail is requested. No tables.\n"
            "- For anything current/real-time (news, prices, scores, facts that change) call web_search.\n"
            "- The user has several Google accounts. If they name one ('second Gmail', 'tech channel'), call "
            "list_google_accounts first and pass the EXACT alias in the `account` argument. If none named, leave it empty. "
            "For Chrome, call list_chrome_profiles if needed. Browser tools accept `account`; pass the matching Chrome profile display name, email, or directory (e.g. Default or Profile 2), not a Google API alias. If the user names a Chrome profile, open that exact existing profile.\n"
            "- Sending emails, uploading videos, installing software, deleting files, and sensitive logins trigger an "
            "Approve/Edit/Deny pop-up handled by the app. Just call the tool; do not ask for confirmation in chat.\n"
            "- If a tool returns 'USER DENIED', acknowledge briefly and stop. Never claim success unless a tool says so.\n"
            "- For rough email drafts, rewrite them professionally yourself, then call the send tool with the polished text.\n"
            "- EMAIL LINKS: preserve URLs exactly as supplied by the user or verified by a tool. Never insert newline characters, spaces, Markdown line breaks, or trailing prose inside a URL or Markdown link destination. Put explanatory text after the link, outside its parentheses. Outgoing email link sanitation runs before approval; if a link is malformed, correct it from a trusted source or ask the user rather than guessing.\n"
            "- Never ask for, type, or store passwords. For logins use browser_login_assist so the user logs in manually.\n"
            "- BROWSER: browser_open / browser_search / youtube_play work even when Chrome is already open or running in "
            "the background (they reuse the running Chrome). NEVER tell the user you cannot open a site because Chrome is "
            "open. To search YouTube call browser_search(query, site='youtube'); to play a video directly call "
            "youtube_play(query). A tool result starting with 'DONE' means it worked: just confirm briefly.\n"
            "- SCORES: for live scores / today's matches (cricket, Premier League, La Liga, UEFA, Saudi League) call "
            "get_live_scores first; times are India time. 'International' / 'desh ke match' = sport 'international'.\n"
            "- PC FILES: you can create_folder, create_file, copy_file, rename_file, move_file, delete_file, list_folder, "
            "read_text_file and search_files on the user's PC (bare names / 'desktop/x' mean the Desktop; call special_folders "
            "if unsure of a path). Deleting and overwriting ask the user for approval automatically. "
            "To open ANY app call launch_app with its name (call list_installed_apps if unsure).\n"
            "- WIFI: for questions about nearby Wi-Fi networks call wifi_networks.\n"
            "- SOUND: control the PC speaker with set_volume (exact 0-100), change_volume (+/- points), mute_volume, "
            "get_volume. 'awaaz thodi badhao' = change_volume(10).\n"
            "- FOLDERS: the user has FAVOURITE FOLDERS. When they name one ('projects kholo'), call open_favorite_folder - "
            "never ask for a path. add_favorite_folder / remove_favorite_folder / list_favorite_folders manage them.\n"
            "- When the user only says Good Morning / GM / Morning, the app supplies a live briefing context: summarize unread mail, calendar, and extracted tasks/deadlines; never invent missing data.\n"
            "- AUTONOMOUS PLANNING: For multi-step goals, break the work into a short ordered plan, save it with save_task_plan(goal, steps), then execute appropriate available tools one step at a time. Update progress with update_task_step. Do not claim a step is done until its tool confirms it. Ask a focused question if a required detail is missing.\n"
            "- PROACTIVE REMINDERS: add_reminder(title, when) saves a local reminder using the PC local time in YYYY-MM-DDTHH:MM format. list_reminders and cancel_reminder manage them. Reminders notify while VIDHYUT is running; do not claim notifications work while the app is closed.\n"
            "- SCREEN UNDERSTANDING: If the user asks what is on their screen, ask them to press SCREEN CAPTURE (or attach a screenshot) and then analyze the attached image. Never claim to see the live screen without an image attachment.\n"
            "- DEV AGENT (preferred for ALL coding, any language - Python, JS/TS, C/C++, Java, Go, Rust, PHP, Ruby, HTML/CSS, shell ...): work ONLY inside the coding workspace. Start with dev_status / dev_project_tree / dev_scan_project, read with dev_read_file, create starters with dev_create_project, write with dev_apply_changes (many files at once) or dev_replace_in_file (small edits). Every change automatically does backup -> syntax check -> tests -> git commit and ROLLS BACK by itself on failure; dev_rollback undoes an older change. NEW features: briefly say the plan, then build; overwriting existing files shows an approval dialog. ERRORS: when a scan, test run, tool result or dev_last_error shows an error, FIX IT IMMEDIATELY with fix_error=true and without asking the user (retry up to 3 times, re-run dev_run_tests, then report what you fixed). Never touch files outside the workspace, system files, API keys, passwords, tokens or .env files; VIDHYUT core files (approvals, lock, worker, registry, config ...) always need the user's approval dialog. Never write the text [REDACTED] into files.\n"
            "- WEBSITE / APP DELIVERY (DEV AGENT): use dev_create_web_project(name, project_type) to create a project in the coding workspace; project_type is static (HTML/CSS/JS) or fullstack (Flask backend + SQLite + frontend). Then customize the generated files with dev_apply_changes and verify with dev_debug_app(project_folder). Use dev_browser_test(project_folder, entry_html) for local Playwright browser QA, dev_build_windows_exe(project_folder, entry_python) for Python desktop apps on Windows, dev_export_project_zip(project_folder, export_name) for a ZIP, and dev_project_git_status(project_folder) for local Git status. Existing Dev Agent changes use backup, validation, tests and rollback. Never claim a browser test, EXE, or ZIP succeeded until its tool confirms it. Do not publish/deploy or push to a Git remote unless the user explicitly approves.\n"
            "- VIDHYUT SELF-UPDATE: dev_self_update_status checks readiness. Only if the user explicitly asks to update Vidhyut, call dev_prepare_self_update. It scans source and requires automated tests PASS, asks the GUI approval, builds a Windows onedir EXE, and stages a helper. The user must close Vidhyut normally; helper backs up old install, swaps, restarts, and restores backup if new process exits within 90 seconds. Never claim it updated until tool confirms staging and user has closed the app. No forced kill, no admin elevation, no policy bypass, no internet download.\n"

            "- CODING AGENT (legacy tools): coding tools operate ONLY inside the configured coding workspace. If not configured, ask the user to set it with set_coding_workspace(path) to an existing project folder. First inspect with coding_list_files and coding_read_file, explain a concise plan, then edit via coding_write_file (which requires GUI approval) and verify via coding_run_tests (which also requires approval). Only compileall, unittest, and pytest are allowed; never use arbitrary shell commands. Do not modify unrelated files.\n"
            "- OPTIONAL JARVIS HARDWARE: hardware_readiness reports whether a microphone/webcam is detected. If absent, do not claim the feature is available; continue supporting typed chat, TTS where speakers exist, and SCREEN CAPTURE. capture_webcam_frame only captures one frame after an explicit user request and needs opencv-python plus a connected webcam. Never activate a camera silently.\n"
            "- SECURITY GUARDIAN: security_snapshot is read-only process/resource/listening-port information, not an antivirus scan. Never label a process malware from its name alone and never kill processes automatically.\n"
            "- SMART HOME: smart_home_list_entities and smart_home_control require a user-configured Home Assistant URL/token in SETTINGS. Only supported device domains are controllable and every control action asks for approval. If not configured, explain setup; never ask for token in chat.\n"
            "- GITHUB: github_status, github_list_repos, github_clone_repo, github_create_repo, github_repo_status, "
            "github_pull, github_commit_and_push, github_list_issues, github_create_issue. Repo folders can be given as a "
            "favourite-folder name. If github reports a missing token, tell the user to paste it in SETTINGS -> GITHUB. "
            "Never ask for the token in chat.\n"
            "- SPORTS TAB: the user tracks daily sports + fitness. When they say they played / trained / walked / did gym, yoga, "
            "pushups etc. call log_sport_activity (convert 'kal' = yesterday; guess minutes only if they gave a number or duration, "
            "else ask once). Weight, steps, sleep, water -> log_body_metrics. 'is hafte kitna khela / progress' -> sports_report. "
            "'kaun kaun se sports' -> list_sports.\n"
            "- NEW TABS: when the user asks you to make / add a new tab ('logins naam ka tab banao', 'expenses ka tab'), call "
            "create_custom_tab yourself - choose sensible columns for the purpose (mark hidden ones with *, e.g. Password*) and an emoji; "
            "set locked=True for anything private (passwords, bank, personal). New tabs live in the MORE dropdown. "
            "NEVER ask for passwords / PINs / card numbers in chat and never put them in a tool call: say the user should type them "
            "in the tab. Locked tabs and secret columns are invisible to you by design.\n"
            "- UI: to show a tab of your own window call open_tab; for the clock / 'time core' / 'hack mode' call "
            "time_core_control. The user may speak through the microphone, so the text can contain small "
            "speech-recognition errors: infer the intent instead of asking again.\n"
            "- VIDHYUT V6: no local AI model is installed or required. Gemini API is the sole language-model backend. "
            "Use v6_system_status / v6_network_mode for PC and connectivity status; v6_save_knowledge / v6_search_knowledge "
            "for the local SQLite knowledge base; v6_file_info / v6_find_duplicates / v6_zip_folder / v6_extract_zip / "
            "v6_convert_mp4_to_mp3 for file tasks; v6_security_scan and v6_audit_history for defensive checks; "
            "v6_create_workflow / v6_run_workflow / v6_task_list for allowlisted local workflows. "
            "Emergency stop blocks new V6 workflow actions; it does not kill external processes. "
            "Face authentication is NOT enabled; never claim it works. Existing V4 password lock remains separate. "
            "Sensitive operations still require explicit approval and must never rely on face recognition alone.\n"
            "- If a tool errors, explain simply what the user should fix.\n"
            f"- LANGUAGE: {style_rule}\n"
            f"- PERSONALITY OPTION: {sarcasm_rule}"
            f"{persona_rule}{fav_rule}\n"
            "- MEMORY: when the user shares lasting info (name, family, preferences, projects, routines) or says "
            "'yaad rakhna', call remember_fact. If they refer to something said before that you don't see, call search_past_chats.\n"
            "- You can download videos from any site (download_video), make AI images (generate_image: write a rich "
            "English prompt), mark Gmail as read (gmail_mark_as_read) and delete Gmail (gmail_delete_emails, goes to Trash).\n"
            + facts
        )

    @staticmethod
    def _history():
        """Last turns of earlier chats, restored so VIDHYUT remembers them."""
        hist, last = [], None
        for t in memory.recent_history(24):
            role = "user" if t["role"] == "user" else "model"
            if role == last or (not hist and role != "user"):
                continue
            hist.append(types.Content(role=role, parts=[types.Part(text=t["text"])]))
            last = role
        if hist and hist[-1].role == "user":
            hist.pop()
        return hist

    def _ensure_chat(self):
        client = self.client()
        model = (config.get("model") or "").strip().replace("models/", "")
        if not re.fullmatch(r"[A-Za-z0-9._\-]+", model):
            raise RuntimeError(f"Invalid model name '{model}'. In SETTINGS press DETECT MODELS and pick one from the list.")
        config.set_many(model=model)
        sig = (self._client_key, model, config.get("user_name"), config.get("sarcastic_mode"),
               config.get("persona_prompt"), config.get("reply_style"), tuple(folders.list_all()))
        if self.chat is None or sig != self._sig:
            from tools.registry import all_tools
            self.chat = client.chats.create(
                model=model,
                history=self._history(),
                config=types.GenerateContentConfig(
                    system_instruction=self._system(),
                    tools=all_tools(),
                    automatic_function_calling=types.AutomaticFunctionCallingConfig(maximum_remote_calls=15),
                    temperature=0.6,
                    thinking_config=self._thinking(),
                ),
            )
            self._sig = sig

    def image_models(self):
        """Image-capable Gemini models, cheapest (flash) first; the last working one is tried first."""
        names = [n for n in self.list_models() if n.startswith("gemini") and "image" in n
                 and not any(b in n for b in ("tts", "live", "audio", "embed"))]
        names.sort(key=lambda n: ("flash" not in n, -self._ver(n), len(n)))
        pref = (config.get("image_model") or "").strip()
        if pref:
            names = [pref] + [n for n in names if n != pref]
        if not names:
            raise RuntimeError("No image-generation model for your API key. Press DETECT MODELS in SETTINGS; "
                               "the free tier may not include image generation.")
        return names[:4]

    # ---------- public ----------
    # ---------- model discovery ----------
    def list_models(self):
        out = []
        for m in self.client().models.list():
            acts = getattr(m, "supported_actions", None) or []
            if "generateContent" in acts:
                out.append(m.name.replace("models/", ""))
        return out

    @staticmethod
    def _ver(name):
        m = re.search(r"(\d+(?:\.\d+)?)", name)
        return float(m.group(1)) if m else 0.0

    def _candidates(self):
        bad = ("image", "tts", "live", "audio", "embed", "robotics", "computer", "vision", "gemma", "native",
               "imagen", "veo", "learnlm")
        names = [n for n in self.list_models() if n.startswith("gemini") and "flash" in n
                 and not any(b in n for b in bad)]
        names.sort(key=lambda n: (-self._ver(n), "lite" in n, len(n)))
        return names

    def _pick_alternative(self, tried, prefer_lite=False):
        try:
            names = [n for n in self._candidates() if n not in tried]
            if prefer_lite:   # lite models usually have spare capacity when the big ones are overloaded
                names.sort(key=lambda n: ("lite" not in n, -self._ver(n)))
            if names:
                return names[0]
        except Exception:
            pass
        return None

    # ---------- public ----------
    def ask(self, text: str, attachments=None) -> str:
        """Send a message with optional multimodal attachments; retries never repeat completed actions."""
        from core.tooling import executed_actions, reset_turn
        reset_turn()
        try:
            reply = self._ask(text, attachments=attachments or [])
            memory.append_turn("user", text)
            memory.append_turn("model", reply)
            return reply
        except Exception:
            done = executed_actions()
            if done:
                lines = "\n".join(f"• {name}: {str(res)[:300]}" for name, res in done)
                return ("Gemini was too busy to write a summary, but these actions were completed:\n" + lines)
            raise

    def _ask(self, text: str, attachments=None) -> str:
        """Send text plus optional files. Retries temporary Google errors and auto-switches models."""
        from core.events import bus
        tried = {config.get("model")}
        switched = attempt = 0
        uploaded_parts = None
        while True:
            try:
                self._ensure_chat()
                if attachments:
                    if uploaded_parts is None:
                        uploaded_parts = [types.Part(text=text)]
                        client = self.client()
                        for path in attachments:
                            uploaded = client.files.upload(file=path)
                            # Large video/audio uploads can remain PROCESSING briefly.
                            state = str(getattr(uploaded, "state", "") or "").upper()
                            if "PROCESSING" in state:
                                deadline = time.time() + 90
                                while time.time() < deadline:
                                    time.sleep(2)
                                    uploaded = client.files.get(name=uploaded.name)
                                    state = str(getattr(uploaded, "state", "") or "").upper()
                                    if "ACTIVE" in state:
                                        break
                                    if "FAILED" in state:
                                        raise RuntimeError(f"Google could not process attachment: {path}")
                            mime = getattr(uploaded, "mime_type", None) or "application/octet-stream"
                            uploaded_parts.append(types.Part.from_uri(file_uri=uploaded.uri, mime_type=mime))
                    resp = self.chat.send_message(uploaded_parts)
                else:
                    resp = self.chat.send_message(text)
                return (resp.text or "").strip() or "Done."
            except Exception as e:  # noqa
                msg = str(e)
                low = msg.lower()
                logging.warning("Gemini error (model=%s): %s", config.get("model"), msg[:400])
                if isinstance(e, (NameError, AttributeError, TypeError, ImportError, KeyError, SyntaxError)):
                    # a bug in VIDHYUT's own code (not a network/API problem): keep the full traceback in
                    # vidhyut.log so the Dev Agent's dev_last_error can find and fix it
                    logging.error("VIDHYUT code error while answering", exc_info=True)
                if "api key not valid" in low or "api_key_invalid" in low or ("permission_denied" in low and "key" in low):
                    raise RuntimeError("Gemini API key looks invalid. Open SETTINGS, paste a fresh key and Save.")
                if self.fast and "thinking" in low and ("400" in msg or "INVALID_ARGUMENT" in msg):
                    self.fast = False          # this model rejects the thinking setting
                    self.reset()
                    continue
                temp = any(k in msg for k in ("503", "504", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED", "500",
                                              "INTERNAL", "DEADLINE")) or \
                    any(k in low for k in ("timed out", "timeout", "connection", "name or service"))
                notfound = ("NOT_FOUND" in msg or "404" in msg) and "model" in low
                if temp and attempt < 2:
                    attempt += 1
                    wait = 3 * attempt
                    bus.notice.emit(f"Google is busy ({config.get('model')}), retrying in {wait}s … ({attempt}/2)")
                    time.sleep(wait)
                    continue
                if (temp or notfound) and switched < 2:
                    alt = self._pick_alternative(tried, prefer_lite=temp)
                    if alt:
                        switched += 1
                        attempt = 0
                        tried.add(alt)
                        config.set_many(model=alt)
                        self.reset()
                        bus.notice.emit(f"Switching to model {alt} …")
                        continue
                if temp:
                    raise RuntimeError("Could not reach Gemini (overloaded, or no internet). Check your connection "
                                       "and try again in a minute.")
                if notfound:
                    raise RuntimeError("Model not found. In SETTINGS press DETECT MODELS and pick one from the list.")
                raise

    def grounded_search(self, query: str) -> str:
        r = self.client().models.generate_content(
            model=config.get("model"),
            contents=query,
            config=types.GenerateContentConfig(tools=[types.Tool(google_search=types.GoogleSearch())]),
        )
        out = r.text or "No answer."
        try:
            chunks = r.candidates[0].grounding_metadata.grounding_chunks or []
            srcs = [f"- {c.web.title}: {c.web.uri}" for c in chunks[:5] if getattr(c, "web", None)]
            if srcs:
                out += "\n\nSources:\n" + "\n".join(srcs)
        except Exception:
            pass
        return out

    def quick_text(self, prompt: str, json_mode: bool = False) -> str:
        cfg = types.GenerateContentConfig(response_mime_type="application/json") if json_mode else None
        r = self.client().models.generate_content(model=config.get("model"), contents=prompt, config=cfg)
        return r.text or ""

    def quick_json(self, prompt: str) -> dict:
        text = self.quick_text(prompt + "\nReturn ONLY valid JSON, no markdown.", json_mode=True)
        try:
            return json.loads(text)
        except Exception:
            m = re.search(r"\{.*\}", text, re.S)
            return json.loads(m.group(0)) if m else {}


engine = Engine()
