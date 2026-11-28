"""Safe website/app project helpers for Vidhyut Dev Agent.

All paths are confined to the configured coding workspace. External commands are
fixed allow-lists (PyInstaller only); no shell command is accepted from Gemini.
"""
from __future__ import annotations
import os, re, shutil, subprocess, sys, threading, zipfile
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from functools import partial

from core.dev_agent import safety, scanner, runner, git_integration

EXCLUDE_DIRS = {'.git', '.venv', 'venv', '__pycache__', 'node_modules', '.pytest_cache', 'dist', 'build'}


def _project(root: Path, relative: str) -> Path:
    p = safety.resolve(root, relative)
    if not p.exists() or not p.is_dir():
        raise safety.SafetyError('Project folder does not exist inside the coding workspace.')
    return p


def _slug(name: str) -> str:
    value = re.sub(r'[^a-zA-Z0-9_-]+', '-', (name or 'my-web-app')).strip('-_').lower()
    if not value or value in {'.', '..'}:
        raise ValueError('Invalid project name.')
    return value[:48]


def create_web_project(root: Path, name: str, description: str = '', kind: str = 'fullstack') -> dict[str, str]:
    """Generate runnable static website or Flask+SQLite full-stack starter."""
    slug = _slug(name)
    kind = (kind or 'fullstack').lower().strip()
    if kind in {'website', 'frontend', 'static'}:
        return {
            f'{slug}/index.html': f'''<!doctype html>\n<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{slug}</title><link rel="stylesheet" href="style.css"></head><body><main class="card"><h1>{slug.replace('-', ' ').title()}</h1><p>Your website is ready.</p><button id="hello">Try it</button><p id="result" aria-live="polite"></p></main><script src="app.js"></script></body></html>\n''',
            f'{slug}/style.css': 'body{font-family:system-ui,sans-serif;margin:0;min-height:100vh;display:grid;place-items:center;background:#eef3f8;color:#182433}.card{background:white;padding:2rem;border-radius:18px;max-width:36rem;box-shadow:0 8px 32px #18243318}button{padding:.7rem 1rem;border:0;border-radius:8px;background:#146c94;color:white;cursor:pointer}\n',
            f'{slug}/app.js': "document.querySelector('#hello').addEventListener('click',()=>{document.querySelector('#result').textContent='JavaScript is working!'});\n",
            f'{slug}/README.md': f'# {slug}\n\nStatic website. Run a local preview with Vidhyut Dev Agent or `python -m http.server 8000`.\n',
        }
    if kind not in {'fullstack', 'flask', 'webapp', 'python-web'}:
        raise ValueError("Project type must be 'static' or 'fullstack'.")
    return {
        f'{slug}/app.py': '''from pathlib import Path\nimport sqlite3\nfrom flask import Flask, jsonify, request, send_from_directory\n\nBASE = Path(__file__).resolve().parent\nDB = BASE / "data.sqlite3"\napp = Flask(__name__, static_folder="frontend", static_url_path="")\n\ndef connect():\n    conn = sqlite3.connect(DB)\n    conn.row_factory = sqlite3.Row\n    return conn\n\nwith connect() as db:\n    db.execute("CREATE TABLE IF NOT EXISTS notes (id INTEGER PRIMARY KEY, text TEXT NOT NULL)")\n\n@app.get("/")\ndef home():\n    return send_from_directory(app.static_folder, "index.html")\n\n@app.get("/api/health")\ndef health():\n    return jsonify({"ok": True, "database": DB.name})\n\n@app.get("/api/notes")\ndef notes_list():\n    with connect() as db:\n        rows = db.execute("SELECT id, text FROM notes ORDER BY id DESC").fetchall()\n    return jsonify([dict(row) for row in rows])\n\n@app.post("/api/notes")\ndef notes_add():\n    payload = request.get_json(silent=True) or {}\n    text = str(payload.get("text", "")).strip()[:500]\n    if not text:\n        return jsonify({"error": "text is required"}), 400\n    with connect() as db:\n        cur = db.execute("INSERT INTO notes(text) VALUES (?)", (text,))\n        item_id = cur.lastrowid\n    return jsonify({"id": item_id, "text": text}), 201\n\nif __name__ == "__main__":\n    app.run(host="127.0.0.1", port=5000, debug=False)\n''',
        f'{slug}/frontend/index.html': '''<!doctype html>\n<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Vidhyut Web App</title><link rel="stylesheet" href="style.css"></head><body><main><h1>My Notes</h1><form id="form"><input id="note" maxlength="500" placeholder="Write a note" required><button>Add</button></form><ul id="items"></ul><p id="status" aria-live="polite"></p></main><script src="app.js"></script></body></html>\n''',
        f'{slug}/frontend/style.css': 'body{font-family:system-ui,sans-serif;background:#eef3f8;color:#172536;margin:0;padding:3rem 1rem}main{max-width:42rem;margin:auto;background:white;padding:2rem;border-radius:16px}form{display:flex;gap:.5rem}input{flex:1;min-width:0;padding:.7rem;border:1px solid #ccd5df;border-radius:8px}button{padding:.7rem 1rem;border:0;border-radius:8px;background:#146c94;color:white}li{padding:.5rem;border-bottom:1px solid #eee}\n',
        f'{slug}/frontend/app.js': '''const list=document.querySelector('#items');const status=document.querySelector('#status');async function load(){try{const r=await fetch('/api/notes');if(!r.ok)throw Error('API unavailable');const items=await r.json();list.replaceChildren(...items.map(x=>{const li=document.createElement('li');li.textContent=x.text;return li;}));status.textContent='Connected to backend and SQLite.';}catch(e){status.textContent=e.message;}}document.querySelector('#form').addEventListener('submit',async e=>{e.preventDefault();const input=document.querySelector('#note');const r=await fetch('/api/notes',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:input.value})});if(r.ok){input.value='';load();}else status.textContent='Could not save note.';});load();\n''',
        f'{slug}/requirements.txt': 'Flask>=3.0,<4\n',
        f'{slug}/tests/test_app.py': '''import tempfile\nimport unittest\nfrom pathlib import Path\nfrom app import app, DB\n\nclass AppTests(unittest.TestCase):\n    def setUp(self):\n        self.tmp = tempfile.TemporaryDirectory()\n        self.old_db = __import__('app').DB\n        __import__('app').DB = Path(self.tmp.name) / 'test.sqlite3'\n        with __import__('app').connect() as db:\n            db.execute('CREATE TABLE IF NOT EXISTS notes (id INTEGER PRIMARY KEY, text TEXT NOT NULL)')\n        self.client = app.test_client()\n    def tearDown(self):\n        __import__('app').DB = self.old_db\n        self.tmp.cleanup()\n    def test_health(self):\n        self.assertTrue(self.client.get('/api/health').json['ok'])\n    def test_note_roundtrip(self):\n        self.assertEqual(self.client.post('/api/notes', json={'text':'hello'}).status_code, 201)\n        self.assertEqual(self.client.get('/api/notes').json[0]['text'], 'hello')\n\nif __name__ == '__main__':\n    unittest.main()\n''',
        f'{slug}/README.md': f'# {slug}\n\nFull-stack starter: Flask backend + SQLite database + HTML/CSS/JS frontend.\n\n1. `python -m venv .venv`\n2. Activate the environment and run `pip install -r requirements.txt`\n3. `python app.py`\n4. Open `http://127.0.0.1:5000`\n5. Tests: `python -m unittest discover -s tests`\n',
    }


def debug_project(root: Path, relative: str, approver=None) -> str:
    project = _project(root, relative)
    fix_report = ""
    if approver is not None:
        from core.dev_agent import engine
        fix_report = engine.auto_fix(project, approver)
    report = scanner.scan_project(project)
    lines = []
    if fix_report:
        lines.append("SAFE AUTO-FIX REPORT:\n" + fix_report)
    lines.append(f'Static scan after safe fixes: {len(report.errors)} error(s), {len(report.warnings)} warning(s).')
    lines.append(report.text(40))
    test = runner.run(project)
    lines.append(test.text())
    if report.errors or test.status in {"fail", "error", "timeout"}:
        lines.append('Remaining logic/runtime failures are reported with context. Gemini can propose a patch; file changes still pass Vidhyut backup, approval, syntax and rollback checks.')
    return '\n'.join(x for x in lines if x)


def browser_test(root: Path, relative: str, entry: str = 'index.html') -> str:
    """Open a local static site with Playwright. Does not navigate to arbitrary internet sites."""
    project = _project(root, relative)
    entry_path = safety.resolve(project, entry)
    if not entry_path.is_file() or entry_path.suffix.lower() not in {'.html', '.htm'}:
        return 'Browser test requires an HTML entry file inside the selected project.'
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        return 'Playwright Python package is not installed. Install requirements, then run `playwright install chromium` once.'
    handler = partial(SimpleHTTPRequestHandler, directory=str(project))
    server = ThreadingHTTPServer(('127.0.0.1', 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f'http://127.0.0.1:{server.server_port}/{entry}'
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            errors = []
            page.on('pageerror', lambda exc: errors.append('page: ' + str(exc)[:300]))
            page.on('console', lambda msg: errors.append('console: ' + msg.text[:300]) if msg.type == 'error' else None)
            # Browser QA is deliberately restricted to this local preview server.
            page.route('**/*', lambda route: route.continue_() if route.request.url.startswith(f'http://127.0.0.1:{server.server_port}/') else route.abort())
            response = page.goto(url, wait_until='load', timeout=15000)
            title = page.title()
            browser.close()
        if response is None or response.status >= 400:
            return f'Browser test FAILED: HTTP {response.status if response else "no response"} at {url}'
        if errors:
            return 'Browser loaded but JavaScript error(s) found:\n' + '\n'.join(errors[:5])
        return f'Browser test PASSED: HTTP {response.status}, title={title!r}, no uncaught page errors. URL: {url}'
    except Exception as exc:
        return f'Browser test could not complete: {type(exc).__name__}: {str(exc)[:400]}'
    finally:
        server.shutdown(); server.server_close()


def package_exe(root: Path, relative: str, entry: str = 'app.py', approver=None) -> str:
    project = _project(root, relative)
    if os.name != 'nt':
        return 'Windows EXE packaging must run on Windows; this operating system is not Windows.'
    target = safety.resolve(project, entry)
    if not target.is_file() or target.suffix.lower() != '.py':
        return 'EXE packaging currently supports a Python entry file only.'
    pyinstaller = shutil.which('pyinstaller')
    if not pyinstaller:
        return 'PyInstaller is not installed. Install it in Vidhyut environment, then retry.'
    if approver and not approver('Dev Agent: build Windows EXE', {'Project': str(project), 'Entry': entry},
                                  'PyInstaller will run against this project and create files under its dist/build folders.'):
        return 'USER DENIED EXE build.'
    cmd = [pyinstaller, '--noconfirm', '--clean', '--onefile', '--name', _slug(project.name), '--distpath', str(project/'dist'),
           '--workpath', str(project/'build'), '--specpath', str(project), str(target)]
    try:
        proc = subprocess.run(cmd, cwd=str(project), capture_output=True, text=True, timeout=300, shell=False,
                              env={k:v for k,v in os.environ.items() if not re.search(r'(KEY|TOKEN|SECRET|PASSWORD|CREDENTIAL)',k,re.I)},
                              creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except subprocess.TimeoutExpired:
        return 'EXE build timed out after 300 seconds.'
    if proc.returncode:
        return 'EXE build FAILED:\n' + (proc.stdout + '\n' + proc.stderr)[-2500:]
    exe = project/'dist'/f'{_slug(project.name)}.exe'
    return f'EXE build completed: {exe}' if exe.exists() else 'PyInstaller completed but expected EXE was not found. Check build output.'


def export_zip(root: Path, relative: str, destination_name: str | None = None, approver=None) -> str:
    project = _project(root, relative)
    out_dir = root/'exports'; out_dir.mkdir(exist_ok=True)
    filename = _slug(destination_name or project.name) + '.zip'
    target = safety.resolve(root, f'exports/{filename}')
    if target.exists():
        return f'Export already exists: {target}. Choose a different export name.'
    if approver and not approver('Dev Agent: export project ZIP', {'Project': str(project), 'ZIP': str(target)},
                                'Creates a local ZIP in the coding workspace. Secret files, virtual environments, caches, Git internals and build output are excluded.'):
        return 'USER DENIED ZIP export.'
    with zipfile.ZipFile(target, 'x', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for path in project.rglob('*'):
            if path.is_symlink() or not path.is_file() or any(part.lower() in EXCLUDE_DIRS for part in path.relative_to(project).parts):
                continue
            rel = path.relative_to(project).as_posix()
            if safety.is_secret_path(rel) or rel.lower() in {'.env', '.env.local'}:
                continue
            zf.write(path, f'{project.name}/{rel}')
    return f'ZIP exported: {target} ({target.stat().st_size} bytes). Secret files, virtual environments, node_modules and .git were excluded.'


def git_status(root: Path, relative: str) -> str:
    project = _project(root, relative)
    if not git_integration.available():
        return 'Git is not installed.'
    if not git_integration.ensure_repo(project, allow_init=False):
        return 'This project is not a Git repository yet. Use the existing Git controls to initialize it after approval.'
    import subprocess
    p = subprocess.run(['git', 'status', '--short', '--branch'], cwd=str(project), capture_output=True, text=True,
                       timeout=15, shell=False, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    return (p.stdout + p.stderr).strip() or 'Git working tree clean.'
