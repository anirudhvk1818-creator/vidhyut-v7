# VIDHYUT V4 - Tree diagram + kaise perform karta hai

Diagram images: `docs/VIDHYUT_architecture.png` (poora app flow) aur `docs/VIDHYUT_dev_agent_pipeline.png` (Dev Agent ek change kaise karta hai).
Editable source: `docs/*.dot` (Graphviz).  Naye files V4 mein: `core/dev_agent/*`, `ui/dev_tab.py`, `tests/test_dev_agent.py`, `docs/*`.

## 1. Project tree

```text
VIDHYUT_v2/
├── assets/
│   └── tech_visuals/
│       ├── energy_core.jpg
│       ├── hud_cyan.jpg
│       └── hud_orbital.jpg
├── core/
│   ├── dev_agent/
│   │   ├── __init__.py
│   │   ├── backup.py
│   │   ├── engine.py
│   │   ├── git_integration.py
│   │   ├── languages.py
│   │   ├── runner.py
│   │   ├── safety.py
│   │   ├── scaffold.py
│   │   ├── scanner.py
│   │   ├── state.py
│   │   ├── tools.py
│   │   └── tree.py
│   ├── __init__.py
│   ├── agent_tools.py
│   ├── approvals.py
│   ├── config.py
│   ├── custom_tabs.py
│   ├── events.py
│   ├── folders.py
│   ├── gemini_engine.py
│   ├── lock.py
│   ├── memory.py
│   ├── paths.py
│   ├── performance.py
│   ├── quick_commands.py
│   ├── sports_store.py
│   ├── tooling.py
│   └── worker.py
├── docs/
│   ├── dev_agent_pipeline.dot
│   ├── vidhyut_architecture.dot
│   ├── VIDHYUT_architecture.png
│   ├── VIDHYUT_architecture.svg
│   ├── VIDHYUT_dev_agent_pipeline.png
│   └── VIDHYUT_dev_agent_pipeline.svg
├── services/
│   ├── __init__.py
│   ├── browser_service.py
│   ├── calendar_service.py
│   ├── chrome_profiles.py
│   ├── doc_service.py
│   ├── drive_service.py
│   ├── email_link_sanitizer.py
│   ├── github_service.py
│   ├── gmail_service.py
│   ├── google_accounts.py
│   ├── image_service.py
│   ├── instagram_service.py
│   ├── outlook_service.py
│   ├── pc_service.py
│   ├── scores_service.py
│   ├── tasks_service.py
│   ├── video_service.py
│   ├── volume_service.py
│   ├── wifi_service.py
│   └── youtube_service.py
├── tests/
│   ├── test_dev_agent.py
│   ├── test_email_link_sanitizer.py
│   └── test_performance_profile.py
├── tools/
│   ├── __init__.py
│   └── registry.py
├── ui/
│   ├── __init__.py
│   ├── accounts_tab.py
│   ├── approval_dialog.py
│   ├── attractor.py
│   ├── command_box.py
│   ├── core_widget.py
│   ├── cosmos.py
│   ├── custom_tab.py
│   ├── cyber_fx.py
│   ├── dev_tab.py
│   ├── hud.py
│   ├── image_studio.py
│   ├── live_hub.py
│   ├── lock_dialog.py
│   ├── main_window.py
│   ├── memory_tab.py
│   ├── settings_tab.py
│   ├── sports_tab.py
│   ├── theme.py
│   ├── time_core.py
│   ├── tts.py
│   ├── voice_input.py
│   └── wifi_radar.py
├── build_exe.bat
├── build_exe_debug.bat
├── main.py
├── package_release.py
├── README.md
├── requirements.txt
├── run_dev.bat
├── VIDHYUT_PERFORMANCE_NOTES.txt
└── VIDHYUT_SECURITY_CERTIFICATE.txt
```

## 2. VIDHYUT kaise perform karta hai (request flow)

```text
 YOU (type / voice)
   |
   v
 UI (PyQt6: main_window, command_box, voice_input)
   |-- instant local command? (folder kholo, volume ...) --> quick_commands --> reply
   v
 worker thread  (GUI freeze nahi hota)
   v
 gemini_engine  (system prompt + memory + persona; Gemini tool-calls decide karta hai)
   v
 tools/registry.py  (~100 tools)  --> core/tooling (safe / safe_once)
   |-- risky action (email bhejna, delete, upload, install) --> APPROVAL GATE (Approve / Edit / Deny)
   |-- services/: gmail, outlook, drive, calendar, youtube, instagram, browser, pc, wifi, volume, github, scores, docs ...
   |-- coding request --> DEV AGENT (neeche)
   v
 result wapas Gemini --> final Hinglish reply --> text + TTS voice --> UI
```

## 3. Dev Agent - ek change kaise hota hai

```text
 "Vidhyut, interface mein calculator add karo"
  1. SCAN        dev_project_tree + dev_scan_project  (sirf parse, kuch run nahi hota)
  2. WRITE       calculator module (kisi bhi language mein) -> dev_apply_changes
  3. SAFETY      sirf workspace folder | system files, API keys, passwords, .env = blocked | core files = approval zaroori
  4. APPROVAL    purani file overwrite  -> dialog (Approve/Edit/Deny)
                 nayi files             -> automatic
                 detected error ka fix  -> automatic (bina pooche)
  5. BACKUP      touched files ki copy  (%APPDATA%/VIDHYUT/dev_backups)
  6. SAVE        atomic write
  7. SYNTAX      python/js/c/c++/php/ruby/bash/go/java/json/yaml/toml/xml
  8. TESTS       unittest / pytest / node --test / go test / cargo test
  9. GIT         local commit (kabhi push nahi)
 10. FAIL?       automatic ROLLBACK -> error AI ko wapas -> auto-fix loop (max 3 try) -> phir bhi na ho to aapko report
```

## 4. Safety rules (AI inko band nahi kar sakta)

| Rule | Kaise enforce hota hai |
|---|---|
| Sirf workspace folder | `safety.resolve()` - no `..`, no symlink, no absolute path |
| PC / system files nahi chhedta | Windows, Program Files, ProgramData, /etc, /usr, ~/.ssh, VIDHYUT ka apna data folder, home / drive root workspace ban hi nahi sakte |
| API keys / passwords | `.env`, `*.pem`, `credentials*.json`, `token*.json` ... read/write blocked; file mein key ho to `[REDACTED]` dikhti hai aur key hatane wala edit refuse |
| Core automation | `approvals, lock, worker, tooling, config, registry, gemini_engine, dev_agent` etc. hamesha approval dialog maangte hain |
| .exe/.dll blocked, .bat/.cmd/.ps1/.reg | .exe/.dll hamesha blocked; scripts sirf approval ke baad |
| Error fix bina pooche | sirf tab jab scanner/tests ne file mein sach mein error dikhaya ho (`fix_error` flag akela kaafi nahi) |
| Rollback | har change se pehle snapshot; syntax / test fail par automatic restore |
