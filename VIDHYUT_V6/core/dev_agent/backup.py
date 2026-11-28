"""Backups + rollback.  Every change set is snapshotted BEFORE anything is written."""
import datetime as dt
import json
import shutil
import uuid
from pathlib import Path

from core import config
from core.dev_agent import safety

BACKUP_ROOT = config.DATA_DIR / "dev_backups"
KEEP = 100


def _dir(bid):
    return BACKUP_ROOT / bid


def snapshot(root: Path, rels, label: str = "") -> str:
    bid = dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f") + "-" + uuid.uuid4().hex[:3]
    d = _dir(bid)
    (d / "files").mkdir(parents=True, exist_ok=True)
    entries = []
    for rel in rels:
        src = safety.resolve(root, rel)
        existed = src.is_file()
        if existed:
            dst = d / "files" / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
        entries.append({"rel": rel, "existed": existed})
    (d / "manifest.json").write_text(json.dumps(
        {"id": bid, "root": str(root), "label": label[:200], "time": dt.datetime.now().isoformat(timespec="seconds"),
         "files": entries, "restored": False}, indent=2), encoding="utf-8")
    prune()
    return bid


def _manifest(bid):
    try:
        return json.loads((_dir(bid) / "manifest.json").read_text(encoding="utf-8"))
    except Exception:
        return None


def list_backups(root: Path = None, limit: int = 20):
    out = []
    if not BACKUP_ROOT.exists():
        return out
    for d in sorted(BACKUP_ROOT.iterdir(), reverse=True):
        m = _manifest(d.name) if d.is_dir() else None
        if m and (root is None or Path(m["root"]) == root):
            out.append(m)
        if len(out) >= limit:
            break
    return out


def restore(bid: str, root: Path):
    """Put every file of backup `bid` back.  Files that did not exist before are removed.  Returns (ok, message)."""
    m = _manifest(bid)
    if not m:
        return False, f"Backup {bid} not found."
    if Path(m["root"]) != root:
        return False, "That backup belongs to a different workspace."
    done, errors = [], []
    for e in m["files"]:
        rel = e["rel"]
        try:
            target = safety.resolve(root, rel)
            if e["existed"]:
                src = _dir(bid) / "files" / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, target)
            elif target.is_file():
                target.unlink()
                p = target.parent                      # remove now-empty folders we created
                while p != root and p.exists() and not any(p.iterdir()):
                    p.rmdir()
                    p = p.parent
            done.append(rel)
        except Exception as exc:                       # noqa
            errors.append(f"{rel}: {exc}")
    m["restored"] = not errors
    (_dir(bid) / "manifest.json").write_text(json.dumps(m, indent=2), encoding="utf-8")
    msg = f"Restored {len(done)} file(s) from backup {bid}."
    if errors:
        msg += " Problems: " + "; ".join(errors)
    return not errors, msg


def latest_id(root: Path):
    for m in list_backups(root, 50):
        if not m.get("restored"):
            return m["id"]
    return None


def prune(keep: int = KEEP):
    try:
        dirs = sorted([d for d in BACKUP_ROOT.iterdir() if d.is_dir()])
        for d in dirs[:-keep]:
            shutil.rmtree(d, ignore_errors=True)
    except Exception:
        pass
