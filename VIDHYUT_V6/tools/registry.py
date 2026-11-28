"""Every function in all_tools() is exposed to Gemini as a callable tool."""
import datetime

from core import memory
from core.approvals import DENIED, request_approval
from core.tooling import safe, safe_once


@safe
def web_search(query: str) -> str:
    """Search the live internet with Google Search grounding for current, real-time information."""
    from core.gemini_engine import engine
    return engine.grounded_search(query)


@safe
def get_current_datetime() -> str:
    """Current local date and time on the user's PC."""
    return datetime.datetime.now().strftime("%A, %d %B %Y, %H:%M")


@safe
def list_google_accounts() -> str:
    """List connected Google accounts (alias + email) and which is active."""
    from services import google_accounts as ga
    a, act = ga.list_accounts(), ga.active()
    return "\n".join(f"{k} <{v['email']}>{'  (ACTIVE)' if k == act else ''}" for k, v in a.items()) or "No accounts connected."


@safe
def set_active_google_account(alias: str) -> str:
    """Switch the default Google account used when no account is specified."""
    from services import google_accounts as ga
    a = ga.resolve(alias)
    ga.set_active(a)
    return f"Active account is now {a}."


@safe
def remember_fact(fact: str) -> str:
    """Save a lasting fact about the user (name, family, preferences, projects, routines, account nicknames) so it is
    remembered in all future chats. Call this whenever the user shares something worth remembering or says 'yaad rakhna'."""
    from core.gemini_engine import engine
    added = memory.add_fact(fact)
    engine.reset()
    return "Saved to memory." if added else "Already in memory."


@safe
def forget_fact(keyword: str) -> str:
    """Delete remembered facts that contain the keyword."""
    from core.gemini_engine import engine
    n = memory.forget_matching(keyword)
    engine.reset()
    return f"Forgot {n} memory item(s)."


@safe
def list_memories() -> str:
    """Show everything remembered about the user."""
    f = memory.list_facts()
    return "\n".join(f"- {x['text']} ({x['ts']})" for x in f) or "Nothing remembered yet."


@safe
def search_past_chats(query: str) -> str:
    """Search older conversations with the user by keywords (use when they refer to something said earlier)."""
    hits = memory.search_history(query)
    return "\n".join(f"[{h['ts']}] {h['role']}: {h['text'][:300]}" for h in hits) or "No matching past chat."



@safe
def get_live_scores(sport: str = "football") -> str:
    """Live scores + today's matches (India time). sport = 'football' (Premier League, La Liga, UEFA CL/EL/ECL,
    Saudi Pro League + international football), 'cricket' (all cricket incl. international), 'international'
    (international cricket + football only: World Cup, qualifiers, Nations League, tours, friendlies) or 'all'.
    Use this for any score / match / fixture question instead of web_search."""
    from services import scores_service as sc
    k = (sport or "").lower()
    if any(w in k for w in ("intern", "country", "national", "world")):
        key = "international"
    elif "cric" in k:
        key = "cricket"
    elif k == "all" or "both" in k:
        key = "all"
    else:
        key = "football"
    return sc.text_summary(key)


@safe
def wifi_networks() -> str:
    """Scan nearby Wi-Fi networks (name, signal strength, secured/open, channel, which one is connected)."""
    from services import wifi_service
    return wifi_service.text_summary()


@safe
def open_tab(tab: str) -> str:
    """Switch VIDHYUT's own window to a tab: console, live hub (scores/weather), sports (sports + fitness tracker), time core (clock),
    accounts, memory, settings, dev agent (coding / code scanner / backups), v6 control center, terminal (CMD-style shell, typed by the user only) - or any custom tab the user made (pass its name, e.g. 'logins')."""
    from core.events import bus
    bus.ui_command.emit("tab", tab)
    return f"DONE. Opened the {tab} tab."


@safe
def time_core_control(action: str) -> str:
    """Open the TIME CORE clock and control it. action: 'open', 'hack_on', 'hack_off', '12h', '24h', 'color' (next colour)."""
    from core.events import bus
    bus.ui_command.emit("timecore", action)
    return f"DONE. Time Core: {action}."



# ------------------------------------------------------------------ SPORTS & FITNESS tracker
@safe_once
def log_sport_activity(activity: str, minutes: int, intensity: str = "Moderate", note: str = "", day: str = "") -> str:
    """Add a sport or fitness session to the user's SPORTS tab (e.g. cricket 60 min, pushups, gym, yoga, running).
    intensity = Light | Moderate | Hard. day = '' (today), 'yesterday' or YYYY-MM-DD. note = score / distance / reps (optional)."""
    from core import sports_store as sp
    d = sp.parse_day(day)
    s = sp.add_session(d, activity, minutes, intensity, note)
    t = sp.day_totals(d)
    return (f"DONE. Logged {s['activity']} ({s['category'].lower()}) {s['minutes']} min, {s['intensity']} on {d}. "
            f"Day total: {t['minutes']} min, ~{t['kcal']} kcal. Streak: {sp.streak()} day(s).")


@safe_once
def log_body_metrics(weight_kg: float = 0, steps: int = 0, sleep_hours: float = 0, water_glasses: int = 0, day: str = "") -> str:
    """Save the user's daily fitness numbers in the SPORTS tab: body weight (kg), steps, sleep hours, water glasses.
    Pass only what the user told you (0 = leave unchanged). day = '' (today), 'yesterday' or YYYY-MM-DD."""
    from core import sports_store as sp
    d = sp.parse_day(day)
    kw = {k: v for k, v in (("weight", weight_kg), ("steps", steps), ("sleep", sleep_hours), ("water", water_glasses)) if v}
    if not kw:
        return "Nothing to save - tell me at least one of weight, steps, sleep or water."
    m = sp.set_metrics(d, **kw)
    return f"DONE. Saved for {d}: " + ", ".join(f"{k} {v}" for k, v in m.items())


@safe
def sports_report(days: int = 7) -> str:
    """Summary of the user's sports + fitness log for the last N days (minutes, kcal estimate, streak, top activities)."""
    from core import sports_store as sp
    return sp.text_summary(max(1, min(90, int(days))))


@safe
def list_sports(category: str = "all") -> str:
    """Names of all sports / fitness activities VIDHYUT can track. category = sport | fitness | all."""
    from core import sports_store as sp
    c = (category or "all").lower()
    out = []
    if c in ("all", "sport", "sports"):
        out.append("SPORTS: " + ", ".join(sp.activities("SPORT")))
    if c in ("all", "fitness"):
        out.append("FITNESS: " + ", ".join(sp.activities("FITNESS")))
    return "\n".join(out) + "\n(The user can also log any other activity name.)"


# ------------------------------------------------------------------ CUSTOM TABS (MORE dropdown)
@safe_once
def create_custom_tab(name: str, columns: str = "", icon: str = "", locked: bool = False) -> str:
    """Create a NEW tab in VIDHYUT's MORE dropdown, e.g. 'Logins' (passwords), 'Notes', 'Expenses', 'Contacts'.
    columns = comma-separated column names you choose to fit the purpose; put * after any column that must be hidden and
    encrypted, e.g. 'Site, Username, Password*, Notes'. icon = one emoji. Set locked=True for private tabs
    (passwords, personal data) so the user's VIDHYUT password is needed to open it."""
    from core import custom_tabs as ct
    from core.events import bus
    tab = ct.create_tab(name, columns, None, icon, locked)
    cols = ", ".join(c["name"] + ("*" if c["secret"] else "") for c in tab["columns"])
    if tab["locked"]:
        return (f"DONE. Tab '{tab['name']}' created in MORE ▾ (columns: {cols}). It is LOCKED: the user opens it from MORE ▾ and "
                "VIDHYUT asks for the password (a new one is set on first use). Tell the user to type secret values in the tab "
                "themselves - never ask for passwords in chat.")
    bus.ui_command.emit("tab", tab["name"])
    return (f"DONE. Tab '{tab['name']}' created in MORE ▾ and opened (columns: {cols}). The user can lock it with the "
            "🔒 button inside the tab or from MORE ▾.")


@safe
def list_custom_tabs() -> str:
    """List the user's custom tabs (MORE dropdown) with their columns, entry count and lock state."""
    from core import custom_tabs as ct
    tabs = ct.list_tabs()
    return "\n".join(f"{t['name']} | columns: {', '.join(c['name'] + ('*' if c['secret'] else '') for c in t['columns'])} | "
                     f"{len(t['rows'])} entries | {'LOCKED' if t['locked'] else 'not locked'}" for t in tabs) or "No custom tabs yet."


@safe
def delete_custom_tab(name: str) -> str:
    """Delete one of the user's custom tabs and all its entries (the user must approve in a pop-up)."""
    from core import custom_tabs as ct
    t = ct.find(name)
    if not t:
        return f"No custom tab called '{name}'."
    ok = request_approval("Delete custom tab", {"Tab": t["name"], "Entries": len(t["rows"])},
                          note="The tab and everything saved in it will be removed permanently.")
    if ok is None:
        return DENIED
    ct.delete_tab(t["id"])
    return f"DONE. Tab '{t['name']}' deleted."


@safe
def set_custom_tab_lock(name: str, locked: bool) -> str:
    """Turn the password lock of a custom tab ON or OFF. Turning it OFF needs the user's approval in a pop-up."""
    from core import custom_tabs as ct
    t = ct.find(name)
    if not t:
        return f"No custom tab called '{name}'."
    if locked:
        ct.set_locked(t["id"], True)
        return f"DONE. '{t['name']}' is now locked (VIDHYUT password needed to open it)."
    if request_approval("Remove lock from tab", {"Tab": t["name"]}, note="Anyone using this PC will be able to open it.") is None:
        return DENIED
    ct.set_locked(t["id"], False)
    return f"DONE. Lock removed from '{t['name']}'."


@safe_once
def add_tab_entry(tab: str, fields: str) -> str:
    """Add one row to an UNLOCKED custom tab. fields = 'Column=Value; Column2=Value2'. Hidden/secret columns (passwords)
    and locked tabs cannot be filled through chat - the user types those in the tab themselves."""
    from core import custom_tabs as ct
    t = ct.find(tab)
    if not t:
        return f"No custom tab called '{tab}'. Use list_custom_tabs."
    if t["locked"]:
        return f"'{t['name']}' is LOCKED, so it cannot be changed from chat. Ask the user to open it and add the entry there."
    names = {c["name"].lower(): c for c in t["columns"]}
    values, skipped = {}, []
    for part in fields.split(";"):
        if "=" in part:
            k, v = part.split("=", 1)
            col = names.get(k.strip().lower())
            if col is None:
                skipped.append(k.strip())
            elif col["secret"]:
                skipped.append(col["name"] + " (secret - user must type it in the tab)")
            else:
                values[col["name"]] = v.strip()
    if not values:
        return "No usable 'Column=Value' pairs. Columns: " + ", ".join(c["name"] for c in t["columns"])
    ct.add_row(t["id"], values)
    return f"DONE. Entry added to '{t['name']}'." + (f" Not saved: {', '.join(skipped)}." if skipped else "")


@safe
def list_tab_entries(tab: str) -> str:
    """Read the entries of an UNLOCKED custom tab (secret columns always show as ••••). Locked tabs cannot be read from chat."""
    from core import custom_tabs as ct
    t = ct.find(tab)
    if not t:
        return f"No custom tab called '{tab}'."
    if t["locked"]:
        return f"'{t['name']}' is LOCKED - its contents are not available to chat. The user can open it from MORE ▾."
    rows = ct.public_rows(t)
    return "\n".join(" | ".join(f"{k}: {v}" for k, v in r.items() if v) for r in rows[-40:]) or f"'{t['name']}' has no entries yet."


@safe
def list_chrome_profiles() -> str:
    """List the user's existing Chrome profiles (display name, directory, and visible email)."""
    from services import chrome_profiles as cp
    profiles = cp.list_profiles()
    return "\n".join(f'{p["name"]} | {p["directory"]} | {p["email"]}' for p in profiles) or "No Chrome profiles detected. Open Chrome once, then refresh profiles in SETTINGS."

# ------------------------------------------------------------------ TASK PLANNING, REMINDERS & CODING AGENT
from core.agent_tools import (save_task_plan, list_task_plans, update_task_step, add_reminder,
                              list_reminders, cancel_reminder, set_coding_workspace,
                              coding_list_files, coding_read_file, coding_write_file, coding_run_tests)

def all_tools():
    from services import (browser_service as br, calendar_service as cal, drive_service as dr,
                          gmail_service as gm, instagram_service as ig, outlook_service as ol,
                          pc_service as pc, youtube_service as yt, video_service as vd,
                          image_service as im, doc_service as ds,
                          volume_service as vol, github_service as gh)
    from core.agent_tools import (hardware_readiness, capture_webcam_frame, security_snapshot, smart_home_list_entities, smart_home_control)
    from core.dev_agent import tools as dev
    return [
        web_search, get_live_scores, wifi_networks, open_tab, time_core_control, get_current_datetime, list_google_accounts, set_active_google_account, list_chrome_profiles,
        gm.gmail_list_emails, gm.gmail_read_email, gm.gmail_send_email,
        ol.outlook_list_emails, ol.outlook_read_email, ol.outlook_send_email,
        dr.drive_search, dr.drive_upload, dr.drive_download, dr.drive_create_folder, dr.drive_move_file,
        cal.calendar_list_events, cal.calendar_create_event,
        yt.youtube_upload_video, ig.instagram_upload_reel,
        br.browser_open, br.browser_search, br.youtube_play, br.browser_login_assist, br.browser_read_page, br.browser_click, br.browser_type,
        br.browser_download_by_click, br.browser_close,
        pc.search_files, pc.open_path, pc.launch_app, pc.list_installed_apps, pc.delete_file, pc.move_file,
        pc.special_folders, pc.list_folder, pc.read_text_file, pc.create_folder, pc.create_file, pc.copy_file, pc.rename_file,
        vd.download_video, im.generate_image, gm.gmail_mark_as_read, gm.gmail_delete_emails,
        ds.create_pdf, ds.create_word_document, ds.create_excel_sheet, ds.create_presentation,
        remember_fact, forget_fact, list_memories, search_past_chats,
        log_sport_activity, log_body_metrics, sports_report, list_sports,
        create_custom_tab, list_custom_tabs, delete_custom_tab, set_custom_tab_lock, add_tab_entry, list_tab_entries,
        pc.download_file, pc.run_installer, pc.winget_search, pc.winget_install,
        pc.open_favorite_folder, pc.list_favorite_folders, pc.add_favorite_folder, pc.remove_favorite_folder,
        vol.get_volume, vol.set_volume, vol.change_volume, vol.mute_volume,
        gh.github_status, gh.github_list_repos, gh.github_clone_repo, gh.github_create_repo, gh.github_repo_status,
        gh.github_pull, gh.github_commit_and_push, gh.github_list_issues, gh.github_create_issue,
        save_task_plan, list_task_plans, update_task_step, add_reminder, list_reminders, cancel_reminder,
        set_coding_workspace, coding_list_files, coding_read_file, coding_write_file, coding_run_tests,
        hardware_readiness, capture_webcam_frame, security_snapshot, smart_home_list_entities, smart_home_control,
        # v5 Dev Agent: any language, scan/fix, backup + rollback, tests, git
        dev.dev_status, dev.dev_supported_languages, dev.dev_project_tree, dev.dev_read_file, dev.dev_scan_project,
        dev.dev_auto_fix, dev.dev_apply_changes, dev.dev_replace_in_file, dev.dev_create_project, dev.dev_run_tests,
        dev.dev_list_backups, dev.dev_rollback, dev.dev_git_log, dev.dev_last_error,
        dev.dev_create_web_project, dev.dev_debug_app, dev.dev_browser_test, dev.dev_build_windows_exe,
        dev.dev_export_project_zip, dev.dev_project_git_status,
        dev.dev_self_update_status, dev.dev_prepare_self_update,
        # V6 orchestration, knowledge, system telemetry, file safety and emergency stop
        *(__import__("core.v6.tools", fromlist=["all_tools"]).all_tools()),
    ]

