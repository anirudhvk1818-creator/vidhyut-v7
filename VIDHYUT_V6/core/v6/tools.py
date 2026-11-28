"""Gemini-callable V6 tools; dangerous operations stay behind existing approval gates."""
from core.v6 import database, knowledge, system, files, security, runtime, tasks, offline, auth
from core.approvals import request_approval, DENIED
from core.tooling import safe, safe_once

@safe
def v6_system_status() -> str:
    """Current PC status: CPU, RAM, disk, processes, battery and network."""
    return system.report()
@safe
def v6_network_mode() -> str:
    """Check whether the PC is online or offline and which features that affects."""
    return offline.status()
@safe
def v6_save_knowledge(topic: str, content: str) -> str:
    """Save a note in the local V6 knowledge base under a topic."""
    return knowledge.save(topic,content)
@safe
def v6_search_knowledge(query: str) -> str:
    """Search the local V6 knowledge base."""
    return knowledge.search(query)
@safe
def v6_delete_knowledge(note_id: int) -> str:
    """Delete a saved V6 knowledge item by id (asks the user for approval)."""
    if request_approval("Delete saved V6 knowledge",{"Item ID":note_id},note="This permanently deletes the selected local knowledge item.") is None:return DENIED
    return knowledge.delete(note_id)
@safe
def v6_file_info(path: str) -> str:
    """Basic info (type, size) of a file or folder inside the user profile."""
    return files.info(path)
@safe
def v6_find_duplicates(folder: str) -> str:
    """Find duplicate files (same content) inside a folder of the user profile."""
    return files.duplicates(folder)
@safe_once
def v6_zip_folder(source: str, destination_zip: str) -> str:
    """Zip a folder of the user profile into a new .zip (asks for approval, never overwrites)."""
    if request_approval("Create ZIP archive",{"Source":source,"Destination":destination_zip}) is None:return DENIED
    return files.zip_folder(source,destination_zip)
@safe_once
def v6_extract_zip(source_zip: str, destination_folder: str) -> str:
    """Extract a .zip into a folder (asks for approval, blocks path-traversal)."""
    if request_approval("Extract ZIP archive",{"Archive":source_zip,"Destination":destination_folder}) is None:return DENIED
    return files.unzip(source_zip,destination_folder)
@safe_once
def v6_convert_mp4_to_mp3(source_mp4: str, destination_mp3: str) -> str:
    """Convert an MP4 to MP3 with FFmpeg (asks for approval; original is kept)."""
    if request_approval("Convert MP4 to MP3",{"Source":source_mp4,"Output":destination_mp3},note="The original MP4 is preserved.") is None:return DENIED
    return files.convert_mp4_mp3(source_mp4,destination_mp3)
@safe
def v6_security_scan(folder: str) -> str:
    """Heuristic scan of scripts in a folder for suspicious patterns (not an antivirus verdict)."""
    return security.scan_folder(folder)
@safe
def v6_audit_history(limit: int = 20) -> str:
    """Show the latest V6 audit-trail entries (tool name + outcome, never arguments)."""
    rows=database.audit_tail(max(1,min(100,int(limit))))
    return "\n".join(f"{r['ts']:.0f} | {r['action']} | {r['result']} | {r['details']}" for r in rows) or "No V6 audit events."
@safe
def v6_task_list() -> str:
    """List the most recent V6 workflows / tasks with their id and status."""
    return tasks.list_tasks()
@safe_once
def v6_create_workflow(title: str, steps_json: str) -> str:
    """Create a saved V6 workflow. steps_json is a JSON list like [{"action": "system_status", "args": {}}].
    Only allow-listed read-only actions are accepted: system_status, search_knowledge (args: query), file_info (args: path).
    Returns the new workflow id; run it with v6_run_workflow."""
    try:
        return tasks.create_from_json(title, steps_json)
    except ValueError as exc:                       # json.JSONDecodeError is a ValueError
        return f"steps_json is not valid JSON: {exc}"
@safe_once
def v6_run_workflow(task_id: str) -> str:
    """Run a workflow created by v6_create_workflow (use v6_task_list to find its id). Blocked while emergency stop is active."""
    return tasks.execute(str(task_id).strip())
@safe
def v6_emergency_stop() -> str:
    """Emergency stop: block new V6 workflow actions until resumed."""
    return runtime.emergency_stop()
@safe
def v6_resume_automation() -> str:
    """Clear the emergency stop so V6 workflows can run again (asks for approval)."""
    if request_approval("Resume V6 automation",{"Action":"Clear emergency stop"}) is None:return DENIED
    return runtime.resume()
@safe
def v6_face_auth_status() -> str:
    """Explain that face authentication is not enabled in this build."""
    return auth.face_status()

def all_tools():
    return [v6_system_status,v6_network_mode,v6_save_knowledge,v6_search_knowledge,v6_delete_knowledge,
            v6_file_info,v6_find_duplicates,v6_zip_folder,v6_extract_zip,v6_convert_mp4_to_mp3,
            v6_security_scan,v6_audit_history,v6_task_list,v6_create_workflow,v6_run_workflow,v6_emergency_stop,v6_resume_automation,v6_face_auth_status]
