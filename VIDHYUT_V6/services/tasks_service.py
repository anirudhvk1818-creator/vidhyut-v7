"""Read-only Google Tasks support for the morning briefing."""
from core.tooling import safe
from services import google_accounts as ga


@safe
def google_list_tasks(account: str = "", max_results: int = 30) -> str:
    """List incomplete Google Tasks, prioritizing tasks with due dates."""
    svc, alias = ga.build("tasks", "v1", account)
    lists = svc.tasklists().list(maxResults=100).execute().get("items", [])
    rows = []
    for task_list in lists:
        tasks = svc.tasks().list(tasklist=task_list["id"], showCompleted=False,
                                 showHidden=False, maxResults=min(100, max_results)).execute().get("items", [])
        for task in tasks:
            if task.get("status") == "completed":
                continue
            due = (task.get("due") or "")[:10]
            rows.append((due or "9999-99-99", f"{due or 'No due date'} | {task.get('title', '(untitled)')} | list: {task_list.get('title', 'Tasks')}"))
    rows.sort(key=lambda x: x[0])
    return f"[{alias}]\n" + ("\n".join(x[1] for x in rows[:max_results]) or "No incomplete tasks found.")
