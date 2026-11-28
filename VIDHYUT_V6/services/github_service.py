"""GitHub for VIDHYUT: list / clone / create repos, commit + push, pull, issues.

Auth: a GitHub Personal Access Token (SETTINGS -> GITHUB).  It is kept in Windows Credential Manager (keyring), is
NEVER sent to Gemini and never written into a repo's .git/config - for clone / pull / push it is passed to git for that
single command only.  Anything that publishes (create repo, push, create issue) shows the Approve / Edit / Deny pop-up.
Needs Git for Windows (winget install Git.Git) for clone / pull / push / status.
"""
import base64
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import requests

from core import config, folders
from core.approvals import DENIED, request_approval
from core.tooling import safe, safe_once

API = "https://api.github.com"
NO_TOKEN = ("GitHub token nahi mila. SETTINGS → GITHUB me token paste karke SAVE karo "
            "(github.com → Settings → Developer settings → Personal access tokens, 'repo' permission).")
NO_GIT = "Git installed nahi hai. Install karo: winget install Git.Git  (phir VIDHYUT restart karo)."


# ------------------------------------------------------------------ helpers
def _token() -> str:
    return (config.get_secret("github_token") or "").strip()


def _headers() -> dict:
    return {"Authorization": f"Bearer {_token()}", "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "VIDHYUT"}


def _api(method: str, path: str, **kw):
    if not _token():
        raise RuntimeError(NO_TOKEN)
    r = requests.request(method, API + path, headers=_headers(), timeout=25, **kw)
    if r.status_code == 401:
        raise RuntimeError("GitHub ne token reject kar diya (galat ya expire). SETTINGS me naya token daalo.")
    if r.status_code == 403 and "rate limit" in r.text.lower():
        raise RuntimeError("GitHub rate limit lag gayi, thodi der baad try karo.")
    if r.status_code >= 400:
        try:
            msg = r.json().get("message", r.text)
        except Exception:
            msg = r.text
        raise RuntimeError(f"GitHub error {r.status_code}: {str(msg)[:200]}")
    return r.json() if r.text else {}


def _login() -> str:
    u = config.get("github_user")
    if u:
        return u
    u = _api("GET", "/user")["login"]
    config.set_many(github_user=u)
    return u


def _scrub(text: str) -> str:
    tok = _token()
    if tok:
        text = text.replace(tok, "***")
        text = text.replace(base64.b64encode(f"x-access-token:{tok}".encode()).decode(), "***")
    return text


def _git_exe() -> str:
    return shutil.which("git") or ""


def _repo_path(path: str) -> Path:
    """'projects' (favourite folder) / 'desktop/app' / full path -> repo folder that contains .git"""
    from services import pc_service as pc
    hit = folders.find(path) if path and not os.path.isabs(os.path.expandvars(os.path.expanduser(path))) else None
    p = Path(hit[1]) if hit else pc._resolve(path)
    if pc._under(p, config.DATA_DIR):
        raise RuntimeError("Refused: that is VIDHYUT's private data folder.")
    if not p.is_dir():
        raise RuntimeError(f"Folder nahi mila: {p}")
    if not (p / ".git").exists():
        raise RuntimeError(f"{p} ek git repository nahi hai (.git folder nahi mila).")
    return p


def _git(cwd, *args, auth=False, timeout=180, extra=()) -> str:
    exe = _git_exe()
    if not exe:
        raise RuntimeError(NO_GIT)
    cmd = [exe]
    if auth:
        if not _token():
            raise RuntimeError(NO_TOKEN)
        b = base64.b64encode(f"x-access-token:{_token()}".encode()).decode()
        cmd += ["-c", f"http.extraheader=AUTHORIZATION: basic {b}"]
    cmd += list(extra) + list(args)
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    r = subprocess.run(cmd, cwd=str(cwd) if cwd else None, capture_output=True, text=True, timeout=timeout,
                       env=env, creationflags=flags, encoding="utf-8", errors="replace")
    out = _scrub((r.stdout or "") + (r.stderr or "")).strip()
    if r.returncode != 0:
        raise RuntimeError(out[-500:] or f"git {args[0]} failed")
    return out


def _is_github_remote(path: Path) -> bool:
    try:
        return "github.com" in _git(path, "remote", "get-url", "origin")
    except Exception:
        return False


def _norm_repo(repo: str) -> str:
    """'owner/name', 'name' (mine) or a github URL -> 'owner/name'"""
    repo = (repo or "").strip().strip("/")
    m = re.search(r"github\.com[/:]([\w.\-]+)/([\w.\-]+?)(?:\.git)?/?$", repo)
    if m:
        return f"{m.group(1)}/{m.group(2)}"
    if "/" not in repo:
        return f"{_login()}/{repo}"
    return repo


def _clone_root() -> Path:
    from services import pc_service as pc
    return pc._known_dir("documents") / "GitHub"


# ------------------------------------------------------------------ tools
@safe
def github_status() -> str:
    """Check the GitHub connection: is a token saved, which account it belongs to, is Git installed."""
    lines = ["Git: " + ("installed" if _git_exe() else "NOT installed (winget install Git.Git)")]
    if not _token():
        return "\n".join(lines + [NO_TOKEN])
    u = _api("GET", "/user")
    config.set_many(github_user=u["login"])
    lines.append(f"Connected as {u['login']} ({u.get('public_repos', 0)} public repos).")
    return "\n".join(lines)


@safe
def github_list_repos(limit: int = 20) -> str:
    """List the user's GitHub repositories (name, private/public, last update, description)."""
    data = _api("GET", "/user/repos", params={"per_page": max(1, min(60, int(limit))), "sort": "updated"})
    rows = [f"{r['full_name']} | {'private' if r['private'] else 'public'} | {r['updated_at'][:10]} | "
            f"{(r.get('description') or '')[:70]}" for r in data]
    return "\n".join(rows) or "No repositories yet."


@safe_once
def github_clone_repo(repo: str, folder: str = "") -> str:
    """Download (git clone) a GitHub repository to this PC. repo = 'owner/name', just 'name' (user's own) or a github URL.
    folder = optional parent folder (default Documents/GitHub). Never overwrites an existing folder."""
    from services import pc_service as pc
    full = _norm_repo(repo)
    if folder:
        fav = folders.find(folder)
        parent = Path(fav[1]) if fav else pc._resolve(folder)
    else:
        parent = _clone_root()
    bad = pc._guard(parent)
    if bad:
        return bad
    dest = parent / full.split("/")[1]
    if dest.exists():
        return f"Already exists: {dest}. (Use github_pull to update it.)"
    parent.mkdir(parents=True, exist_ok=True)
    _git(None, "clone", f"https://github.com/{full}.git", str(dest), auth=bool(_token()), timeout=600)
    return f"DONE. Cloned {full} to {dest}"


@safe_once
def github_create_repo(name: str, private: bool = True, description: str = "") -> str:
    """Create a NEW repository on the user's GitHub account (user approves in a pop-up). Private by default."""
    if not re.fullmatch(r"[\w.\-]{1,100}", name or ""):
        return "Refused: repo name can only have letters, numbers, - _ ."
    r = request_approval("CREATE GITHUB REPO", {"Name": name, "Visibility (private / public)": "private" if private else "public",
                                                "Description": description},
                         editable=["Name", "Visibility (private / public)", "Description"],
                         note="A new repository will be created on your GitHub account.")
    if r is None:
        return DENIED
    vis = r["Visibility (private / public)"].strip().lower() != "public"
    d = _api("POST", "/user/repos", json={"name": r["Name"].strip(), "private": vis,
                                          "description": r["Description"][:300], "auto_init": False})
    return f"DONE. Created {d['full_name']} ({'private' if d['private'] else 'public'}): {d['html_url']}"


@safe
def github_repo_status(path: str) -> str:
    """Show the git status (branch + changed files) of a local repository folder (path or a favourite folder name)."""
    p = _repo_path(path)
    return f"{p}\n" + (_git(p, "status", "-sb") or "clean")


@safe_once
def github_pull(path: str) -> str:
    """git pull the latest changes into a local repository folder (path or favourite folder name)."""
    p = _repo_path(path)
    return "DONE. " + (_git(p, "pull", "--ff-only", auth=_is_github_remote(p), timeout=300) or "Already up to date.")


@safe_once
def github_commit_and_push(path: str, message: str) -> str:
    """Commit ALL changes of a local repository and push them to GitHub. The user approves (and can edit the commit
    message) in a pop-up first."""
    p = _repo_path(path)
    changes = _git(p, "status", "--porcelain")
    if not changes:
        return "Nothing to commit - the repository is clean."
    try:                                                  # also works in a brand-new repo that has no commit yet
        branch = _git(p, "symbolic-ref", "--short", "HEAD")
    except RuntimeError:
        branch = "(detached HEAD)"
    r = request_approval("COMMIT + PUSH TO GITHUB", {"Repo folder": str(p), "Branch": branch,
                                                      "Changed files": changes[:900], "Commit message": message},
                         editable=["Commit message"], note="All changed files will be committed and pushed.")
    if r is None:
        return DENIED
    msg = (r["Commit message"] or "Update").strip()[:200]
    ident = ()
    if not _safe_cfg(p, "user.email"):                    # git has no identity yet -> use the GitHub no-reply one
        login = _login()
        ident = ("-c", f"user.name={login}", "-c", f"user.email={login}@users.noreply.github.com")
    _git(p, "add", "-A")
    _git(p, "commit", "-m", msg, extra=ident)
    out = _git(p, "push", "-u", "origin", "HEAD", auth=_is_github_remote(p), timeout=300)
    return f"DONE. Committed and pushed to '{branch}'. {out[-200:]}"


def _safe_cfg(p, key):
    try:
        return _git(p, "config", key)
    except Exception:
        return None


@safe
def github_list_issues(repo: str, state: str = "open") -> str:
    """List issues of a repo ('owner/name' or just the user's repo name). state = open | closed | all."""
    full = _norm_repo(repo)
    data = _api("GET", f"/repos/{full}/issues", params={"state": state if state in ("open", "closed", "all") else "open",
                                                        "per_page": 20})
    rows = [f"#{i['number']} [{i['state']}] {i['title']}" for i in data if "pull_request" not in i]
    return f"{full}\n" + ("\n".join(rows) or "No issues.")


@safe_once
def github_create_issue(repo: str, title: str, body: str = "") -> str:
    """Open a new issue on a GitHub repo (user approves in a pop-up)."""
    full = _norm_repo(repo)
    r = request_approval("CREATE GITHUB ISSUE", {"Repo": full, "Title": title, "Body": body},
                         editable=["Title", "Body"])
    if r is None:
        return DENIED
    d = _api("POST", f"/repos/{full}/issues", json={"title": r["Title"][:250], "body": r["Body"][:5000]})
    return f"DONE. Issue #{d['number']} created: {d['html_url']}"


def verify_token(token: str) -> str:
    """Used by SETTINGS: check a token and return the login name (raises RuntimeError with a readable message)."""
    r = requests.get(API + "/user", headers={"Authorization": f"Bearer {token.strip()}", "User-Agent": "VIDHYUT",
                                             "Accept": "application/vnd.github+json"}, timeout=20)
    if r.status_code != 200:
        raise RuntimeError("Token galat ya expire hai." if r.status_code == 401 else f"GitHub error {r.status_code}")
    return json.loads(r.text)["login"]
