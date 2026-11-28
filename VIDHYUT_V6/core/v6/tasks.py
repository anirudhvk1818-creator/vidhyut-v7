"""Persistent task tracker and bounded workflow runner; no arbitrary shell execution."""
import json, time, uuid
from core.v6 import database, runtime
_ACTIONS={}
def register(name, fn): _ACTIONS[name]=fn
def create(title, steps):
    database.init(); tid=uuid.uuid4().hex[:12]; now=time.time()
    clean=[{"action":str(s.get("action","")),"args":s.get("args",{}),"status":"pending","result":""} for s in steps[:30]]
    with database.connect() as c:
        c.execute("INSERT INTO tasks(id,title,status,steps,created,updated) VALUES(?,?,?,?,?,?)",(tid,title[:200],"queued",json.dumps(clean),now,now))
    database.audit("task_create",f"{tid}: {title}","queued")
    return tid
def run(tid):
    runtime.check_stop()
    with database.connect() as c: row=c.execute("SELECT * FROM tasks WHERE id=?",(tid,)).fetchone()
    if not row:return "Task not found."
    steps=json.loads(row["steps"]); results=[]
    with database.connect() as c:c.execute("UPDATE tasks SET status='running',updated=? WHERE id=?",(time.time(),tid))
    for i,s in enumerate(steps):
        runtime.check_stop()
        fn=_ACTIONS.get(s["action"])
        if not fn:
            s["status"]="blocked"; s["result"]="Action is not registered in the safe workflow allowlist."
            results.append(s["result"]); break
        try:
            result=str(fn(**(s.get("args") or {})))
            s["status"]="completed"; s["result"]=result[:1000]; results.append(result[:500])
        except Exception as e:
            s["status"]="failed"; s["result"]=str(e)[:1000]; results.append("Failed: "+str(e)[:300]); break
        with database.connect() as c:c.execute("UPDATE tasks SET steps=?,updated=? WHERE id=?",(json.dumps(steps),time.time(),tid))
    status="completed" if all(x["status"]=="completed" for x in steps) else ("cancelled" if runtime.stopped() else "failed")
    with database.connect() as c:c.execute("UPDATE tasks SET status=?,steps=?,updated=? WHERE id=?",(status,json.dumps(steps),time.time(),tid))
    database.audit("task_run",tid,status)
    return f"Task {tid}: {status}\n"+"\n".join(results)
def list_tasks():
    database.init()
    with database.connect() as c: rows=c.execute("SELECT id,title,status,created FROM tasks ORDER BY created DESC LIMIT 25").fetchall()
    return "\n".join(f"{r['id']} | {r['status']} | {r['title']}" for r in rows) or "No V6 tasks."


# The workflow runner deliberately supports only registered, bounded local actions.
def _register_defaults():
    if _ACTIONS: return
    from core.v6 import system, knowledge, files
    register("system_status", lambda: system.report())
    register("search_knowledge", lambda query: knowledge.search(query))
    register("file_info", lambda path: files.info(path))
def create_from_json(title, steps_json):
    _register_defaults()
    steps=json.loads(steps_json)
    if not isinstance(steps,list) or not steps: return "Provide a non-empty JSON list of safe steps."
    allowed=set(_ACTIONS)
    for step in steps:
        if not isinstance(step,dict) or step.get("action") not in allowed:
            return "Unsupported action. Allowed: "+", ".join(sorted(allowed))
    return "Created V6 workflow "+create(title,steps)
def execute(tid):
    _register_defaults()
    return run(tid)
