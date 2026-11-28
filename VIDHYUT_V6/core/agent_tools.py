"""Task planning, reminders and a permission-gated local coding workspace for VIDHYUT."""
import datetime as dt
import json
import os
import subprocess
import sys
from pathlib import Path

from core import config
from core.approvals import DENIED, request_approval

DATA = config.DATA_DIR
PLAN_FILE = DATA / "task_plans.json"
REMINDER_FILE = DATA / "reminders.json"
DEFAULT_WORKSPACE = Path.home() / "Documents" / "VIDHYUT_WORKSPACE"


def _read_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _write_json(path, value):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def _workspace():
    raw = config.get("coding_workspace") or str(DEFAULT_WORKSPACE)
    root = Path(raw).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    # Persist the usable default so the Settings panel and agent always agree.
    if not config.get("coding_workspace"):
        config.set_many(coding_workspace=str(root))
    return root


def _safe_path(relative):
    root = _workspace().resolve()
    supplied = Path(str(relative or ".")).expanduser()
    if supplied.is_absolute():
        raise ValueError("Use a relative path inside the configured Vidhyut coding workspace.")
    # Reject symlink components, including dangling links, to prevent workspace escape.
    cursor = root
    for part in supplied.parts:
        if part in ("", "."):
            continue
        if part == "..":
            raise ValueError("Parent-directory traversal is not allowed.")
        cursor = cursor / part
        if cursor.is_symlink():
            raise ValueError("Symbolic links are not allowed in coding-agent paths.")
    target = cursor.resolve()
    if target != root and root not in target.parents:
        raise ValueError("Path must stay inside the configured Vidhyut coding workspace.")
    return root, target


def save_task_plan(goal: str, steps: str) -> str:
    """Save a task plan for a goal. steps are newline-separated numbered or plain steps; plans persist across restarts."""
    goal = (goal or "").strip()[:300]
    items = [x.strip(" -\t") for x in (steps or "").splitlines() if x.strip()]
    if not items:
        items = [x.strip() for x in (steps or "").split(";") if x.strip()]
    if not goal or not items:
        return "Please provide a goal and at least one step."
    plans = _read_json(PLAN_FILE, [])
    pid = dt.datetime.now().strftime("%Y%m%d%H%M%S%f")
    plan = {"id": pid, "goal": goal, "steps": [{"text": s[:500], "done": False} for s in items[:30]],
            "created_at": dt.datetime.now().astimezone().isoformat()}
    plans.append(plan)
    _write_json(PLAN_FILE, plans[-100:])
    return f"PLAN SAVED [{pid}] — {goal}\n" + "\n".join(f"{i+1}. [ ] {s['text']}" for i, s in enumerate(plan['steps']))


def list_task_plans() -> str:
    """List saved plans and their progress."""
    plans = _read_json(PLAN_FILE, [])
    if not plans:
        return "No saved task plans."
    out = []
    for p in plans[-15:]:
        done = sum(bool(s.get("done")) for s in p.get("steps", []))
        out.append(f"[{p['id']}] {p['goal']} — {done}/{len(p.get('steps', []))} steps complete")
        out.extend(f"  [{'x' if s.get('done') else ' '}] {s['text']}" for s in p.get("steps", []))
    return "\n".join(out)


def update_task_step(plan_id: str, step_number: int, completed: bool = True) -> str:
    """Mark a saved plan step complete or incomplete. step_number is 1-based."""
    plans = _read_json(PLAN_FILE, [])
    p = next((x for x in plans if x.get("id") == plan_id), None)
    if not p or not 1 <= int(step_number) <= len(p.get("steps", [])):
        return "Plan or step not found. Call list_task_plans to see IDs and steps."
    p["steps"][int(step_number)-1]["done"] = bool(completed)
    _write_json(PLAN_FILE, plans)
    return f"Updated plan '{p['goal']}', step {step_number}: {'complete' if completed else 'not complete'}."


def add_reminder(title: str, when: str) -> str:
    """Create a local reminder. when must be an ISO local date/time such as 2026-11-28T18:30."""
    try:
        due = dt.datetime.fromisoformat(when)
    except Exception:
        return "Invalid date/time. Use YYYY-MM-DDTHH:MM in your PC's local time."
    if due.tzinfo is None:
        due = due.astimezone()
    if due <= dt.datetime.now().astimezone():
        return "That reminder time is in the past. Choose a future time."
    items = _read_json(REMINDER_FILE, [])
    rid = dt.datetime.now().strftime("%Y%m%d%H%M%S%f")
    items.append({"id": rid, "title": (title or "Reminder")[:250], "due": due.isoformat(), "notified": False})
    _write_json(REMINDER_FILE, items[-500:])
    return f"Reminder saved: {title} at {due.astimezone().strftime('%d %b %Y, %I:%M %p')} local time."


def list_reminders() -> str:
    """List pending local reminders."""
    items = _read_json(REMINDER_FILE, [])
    pending = [x for x in items if not x.get("notified")]
    return "\n".join(f"[{x['id']}] {x['title']} — {dt.datetime.fromisoformat(x['due']).astimezone().strftime('%d %b %Y, %I:%M %p')}" for x in pending) or "No pending reminders."


def cancel_reminder(reminder_id: str) -> str:
    """Cancel a reminder by its ID."""
    items = _read_json(REMINDER_FILE, [])
    new = [x for x in items if x.get("id") != reminder_id]
    if len(new) == len(items):
        return "Reminder ID not found."
    _write_json(REMINDER_FILE, new)
    return "Reminder cancelled."


def due_reminders():
    """Return due reminder titles and mark them notified; called by the GUI timer."""
    items = _read_json(REMINDER_FILE, [])
    now = dt.datetime.now().astimezone()
    due, keep = [], []
    for x in items:
        try:
            if not x.get("notified") and dt.datetime.fromisoformat(x["due"]).astimezone() <= now:
                due.append(x["title"])
                x["notified"] = True
        except Exception:
            x["notified"] = True
        keep.append(x)
    if due:
        _write_json(REMINDER_FILE, keep)
    return due


def set_coding_workspace(path: str) -> str:
    """Choose the local project folder that VIDHYUT's coding tools may inspect and edit."""
    p = Path(path).expanduser().resolve()
    if not p.exists() or not p.is_dir():
        return "Folder does not exist. Create it first or provide an existing project folder."
    from core.dev_agent import safety
    problem = safety.workspace_problem(p)
    if problem:
        return "Refused: " + problem
    approved = request_approval("Set coding workspace", {"Folder": str(p)}, note="Coding tools will be limited to this folder. File edits and test runs still require separate approval.")
    if approved is None:
        return DENIED
    config.set_many(coding_workspace=str(p))
    return f"Coding workspace set to {p}. All coding file paths are restricted to this folder."


def coding_list_files(subfolder: str = ".") -> str:
    """List project files in the configured coding workspace (ignores .git, venv, node_modules and cache folders)."""
    root, folder = _safe_path(subfolder)
    if not folder.exists() or not folder.is_dir():
        return "Folder not found in coding workspace."
    ignored = {".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache"}
    rows = []
    for p in folder.rglob("*"):
        if any(part in ignored for part in p.relative_to(root).parts):
            continue
        if p.is_file():
            rows.append(str(p.relative_to(root)))
        if len(rows) >= 300:
            break
    return "\n".join(rows) or "No project files found."


def coding_read_file(relative_path: str) -> str:
    """Read a UTF-8 text/source file from the coding workspace, up to 200 KB."""
    root, p = _safe_path(relative_path)
    if not p.is_file():
        return "File not found."
    if p.stat().st_size > 200_000:
        return "File is larger than 200 KB; inspect a smaller file or split it first."
    try:
        return p.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return "This is not a UTF-8 text file; binary files are not readable by the coding agent."


def coding_write_file(relative_path: str, content: str) -> str:
    """Write or replace a UTF-8 source/text file inside the coding workspace. Requires user approval; existing files get a .vidhyut.bak backup."""
    root, p = _safe_path(relative_path)
    if len(content.encode("utf-8")) > 500_000:
        return "Refusing file larger than 500 KB. Split the change into smaller files."
    if p.suffix.lower() in {".exe", ".dll", ".sys", ".bat", ".cmd", ".ps1", ".reg"}:
        return "This file type is blocked for direct writes."
    approved = request_approval("Edit project file", {"File": str(p.relative_to(root)), "Bytes": len(content.encode('utf-8')),
        "Operation": "Replace existing file" if p.exists() else "Create new file"}, editable=(),
        note="The file stays inside the configured coding workspace. Existing content will be backed up as .vidhyut.bak.")
    if approved is None:
        return DENIED
    p.parent.mkdir(parents=True, exist_ok=True)
    # Re-check after directory creation before touching the destination.
    root2, checked = _safe_path(relative_path)
    if root2 != root or checked != p or p.is_symlink():
        return "Refusing write: the target path changed or became a symbolic link."
    if p.exists():
        if not p.is_file():
            return "Refusing write: destination is not a regular file."
        backup = p.with_name(p.name + ".vidhyut.bak")
        if backup.is_symlink():
            return "Refusing write: backup path is a symbolic link."
        backup.write_bytes(p.read_bytes())
    tmp = p.with_suffix(p.suffix + ".tmp")
    if tmp.is_symlink():
        return "Refusing write: temporary path is a symbolic link."
    tmp.write_text(content, encoding="utf-8")
    tmp.replace(p)
    return f"DONE. Wrote {p.relative_to(root)} ({p.stat().st_size} bytes)." 


def coding_run_tests(test_type: str = "compileall") -> str:
    """Run a safe test command in the coding workspace. Allowed: compileall, unittest, pytest. Requires user approval."""
    root = _workspace()
    kind = (test_type or "compileall").strip().lower()
    if kind == "compileall":
        cmd = [sys.executable, "-m", "compileall", "-q", "."]
    elif kind == "unittest":
        cmd = [sys.executable, "-m", "unittest", "discover", "-v"]
    elif kind == "pytest":
        cmd = [sys.executable, "-m", "pytest", "-q"]
    else:
        return "Allowed test_type values: compileall, unittest, pytest. Arbitrary shell commands are disabled."
    approved = request_approval("Run project tests", {"Workspace": str(root), "Command": " ".join(cmd)},
                                note="Only the listed Python test runner is allowed; no arbitrary shell command will run.")
    if approved is None:
        return DENIED
    try:
        proc = subprocess.run(cmd, cwd=str(root), capture_output=True, text=True, timeout=120,
                              shell=False, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        output = (proc.stdout + "\n" + proc.stderr).strip()
        return f"Exit code: {proc.returncode}\n{output[-12000:] or '(no output)'}"
    except subprocess.TimeoutExpired:
        return "Test run timed out after 120 seconds."
    except Exception as exc:
        return f"Could not run tests: {exc}"


# ---------------- OPTIONAL JARVIS HARDWARE / HOME AUTOMATION / SECURITY ----------------
def hardware_readiness() -> str:
    """Report microphone and webcam availability. Missing devices are normal and do not disable text/chat features."""
    rows = []
    try:
        from PyQt6.QtMultimedia import QMediaDevices
        mic = QMediaDevices.audioInputs()
        cams = QMediaDevices.videoInputs()
        rows.append("Microphones: " + (", ".join(d.description() for d in mic) if mic else "NONE DETECTED — voice input unavailable until a mic is connected"))
        rows.append("Cameras: " + (", ".join(d.description() for d in cams) if cams else "NONE DETECTED — webcam vision unavailable; SCREEN CAPTURE still works"))
    except Exception as exc:
        rows.append(f"Hardware detection unavailable: {exc}")
    return "\n".join(rows)


def capture_webcam_frame() -> str:
    """Capture one frame from the default webcam. Requires an attached webcam and optional opencv-python package; never activates camera silently."""
    try:
        import cv2
    except Exception:
        return "Webcam capture needs optional package opencv-python. Install it with: pip install opencv-python"
    cap = cv2.VideoCapture(0)
    try:
        if not cap.isOpened():
            return "No webcam detected. Connect a webcam; meanwhile use the SCREEN CAPTURE button for screen vision."
        ok, frame = cap.read()
        if not ok:
            return "Webcam is present but did not provide a frame. Check Windows camera permissions."
        out_dir = DATA / "vision"
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / ("webcam_" + dt.datetime.now().strftime("%Y%m%d_%H%M%S") + ".jpg")
        if not cv2.imwrite(str(path), frame):
            return "Could not save webcam frame."
        return f"Captured one webcam frame: {path}. Camera is now released. Attach this image to chat for visual analysis."
    finally:
        cap.release()


def security_snapshot() -> str:
    """Read-only security overview: top processes, CPU/memory, and listening ports. Does not kill processes or label them malware."""
    try:
        import psutil
        rows = [f"CPU: {psutil.cpu_percent(interval=0.4)}%", f"Memory: {psutil.virtual_memory().percent}%"]
        procs = []
        for proc in psutil.process_iter(["pid", "name", "cpu_percent", "memory_percent"]):
            try:
                info = proc.info
                procs.append((float(info.get("cpu_percent") or 0), int(info.get("pid") or 0), info.get("name") or "unknown", float(info.get("memory_percent") or 0)))
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        rows.append("Top processes by CPU (not a malware verdict):")
        rows.extend(f"PID {pid} | {name} | CPU {cpu:.1f}% | RAM {mem:.1f}%" for cpu, pid, name, mem in sorted(procs, reverse=True)[:10])
        ports = set()
        try:
            for c in psutil.net_connections(kind="inet"):
                if c.status == psutil.CONN_LISTEN and c.laddr:
                    ports.add(f"{c.laddr.ip}:{c.laddr.port}")
        except (psutil.AccessDenied, OSError):
            rows.append("Listening ports: permission denied by OS")
        else:
            rows.append("Listening ports: " + (", ".join(sorted(ports)[:40]) or "none detected"))
        return "\n".join(rows)
    except Exception as exc:
        return f"Security overview unavailable: {exc}"


def configure_home_assistant(base_url: str, token: str) -> str:
    """Save Home Assistant URL and long-lived access token securely for optional smart-home control."""
    url = (base_url or "").strip().rstrip("/")
    from urllib.parse import urlsplit
    parsed = urlsplit(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password:
        return "Provide a valid Home Assistant URL without embedded credentials."
    if parsed.query or parsed.fragment:
        return "Home Assistant URL must not contain query parameters or fragments."
    if not token.strip():
        return "Provide a Home Assistant long-lived access token."
    config.set_many(home_assistant_url=url)
    config.set_secret("home_assistant_token", token.strip())
    return "Home Assistant settings saved securely. Say 'list my smart home devices' to test the connection."


def home_assistant_request(method: str, endpoint: str, payload=None):
    import requests
    base = (config.get("home_assistant_url") or "").rstrip("/")
    token = config.get_secret("home_assistant_token")
    if not base or not token:
        return None, "Home Assistant is not configured. In SETTINGS add its URL and a long-lived access token, then save."
    try:
        r = requests.request(method, base + endpoint, headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"}, json=payload, timeout=12)
        if r.status_code >= 400:
            return None, f"Home Assistant returned HTTP {r.status_code}: {r.text[:300]}"
        return (r.json() if r.content else {}), ""
    except Exception as exc:
        return None, f"Home Assistant connection failed: {exc}"


def smart_home_list_entities() -> str:
    """List Home Assistant entities and their current states. Requires user-configured Home Assistant."""
    data, err = home_assistant_request("GET", "/api/states")
    if err: return err
    rows = [f"{x.get('entity_id')} | {x.get('state')}" for x in data if x.get("entity_id")]
    return "\n".join(rows[:150]) or "No entities returned."


def smart_home_control(entity_id: str, action: str) -> str:
    """Control a Home Assistant light/switch/fan/cover entity. action: turn_on, turn_off, toggle. Requires approval."""
    entity = (entity_id or "").strip()
    action = (action or "").strip().lower()
    if "." not in entity or action not in {"turn_on", "turn_off", "toggle"}:
        return "Use a valid entity_id such as light.desk_lamp and action turn_on, turn_off, or toggle."
    domain = entity.split(".", 1)[0]
    if domain not in {"light", "switch", "fan", "cover", "input_boolean"}:
        return "For safety, only light, switch, fan, cover, and input_boolean entities are supported."
    service = ({"turn_on": "open_cover", "turn_off": "close_cover"}.get(action, action)
               if domain == "cover" else action)
    approved = request_approval("Smart-home control", {"Entity": entity, "Action": service}, note="This sends a control command to your Home Assistant device.")
    if approved is None: return DENIED
    data, err = home_assistant_request("POST", f"/api/services/{domain}/{service}", {"entity_id": entity})
    return err or f"DONE: Home Assistant accepted {service} for {entity}."
