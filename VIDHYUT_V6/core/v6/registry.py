"""Single source of truth for V6 module availability and reuse mapping."""
MODULES = {
    "smart_brain": {"status":"existing+extended","backend":"Gemini API; V4 memory/history; no local model"},
    "pc_control": {"status":"existing+extended","backend":"V4 pc_service / volume_service + V6 telemetry"},
    "file_manager": {"status":"existing+extended","backend":"V4 pc_service + V6 ZIP / duplicate / MP4 conversion"},
    "developer": {"status":"existing","backend":"V4 Dev Agent: backups, scanner, tests, rollback, Git"},
    "gmail": {"status":"existing","backend":"V4 Gmail OAuth; Good Morning briefing already wired"},
    "automation": {"status":"partial","backend":"V4 task plans/reminders + V6 allowlisted local workflow runner"},
    "browser": {"status":"existing","backend":"V4 Playwright browser controller"},
    "voice": {"status":"existing","backend":"V4 voice input + edge-tts"},
    "knowledge": {"status":"added","backend":"V6 SQLite local knowledge store"},
    "security": {"status":"partial","backend":"V4 approval gates + V6 audit and heuristic script scanner"},
    "notifications": {"status":"partial","backend":"V4 bus notices + V6 persistent notification records"},
    "offline": {"status":"partial","backend":"V6 connectivity detection and offline capability policy"},
    "face_auth": {"status":"not_enabled","backend":"No face data collected; PIN fallback only when OS secret storage works"},
    "desktop_input": {"status":"not_enabled","backend":"No global keyboard/mouse injection module"},
    "screen_vision": {"status":"partial","backend":"V4 explicit screenshot attachment to Gemini; not live UI automation"},
}
def snapshot():
    return {k:dict(v) for k,v in MODULES.items()}
def text_report():
    return "\n".join(f"{k}: {v['status']} — {v['backend']}" for k,v in MODULES.items())
