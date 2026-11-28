"""SQLite persistence for V6 knowledge, task history, notifications and audit events."""
import json, sqlite3, threading, time
from contextlib import contextmanager
from pathlib import Path
from core import config

_lock = threading.RLock()
def db_path():
    p = Path(config.DATA_DIR) / "v6"
    p.mkdir(parents=True, exist_ok=True)
    return p / "vidhyut_v6.sqlite3"

@contextmanager
def connect():
    c = sqlite3.connect(str(db_path()), timeout=10)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA foreign_keys=ON")
    try:
        yield c
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()

def init():
    with _lock, connect() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS knowledge(id INTEGER PRIMARY KEY, topic TEXT NOT NULL, content TEXT NOT NULL, created REAL NOT NULL, updated REAL NOT NULL);
        CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_fts USING fts5(topic, content, content='knowledge', content_rowid='id');
        CREATE TRIGGER IF NOT EXISTS knowledge_ai AFTER INSERT ON knowledge BEGIN INSERT INTO knowledge_fts(rowid,topic,content) VALUES(new.id,new.topic,new.content); END;
        CREATE TRIGGER IF NOT EXISTS knowledge_ad AFTER DELETE ON knowledge BEGIN INSERT INTO knowledge_fts(knowledge_fts,rowid,topic,content) VALUES('delete',old.id,old.topic,old.content); END;
        CREATE TRIGGER IF NOT EXISTS knowledge_au AFTER UPDATE ON knowledge BEGIN INSERT INTO knowledge_fts(knowledge_fts,rowid,topic,content) VALUES('delete',old.id,old.topic,old.content); INSERT INTO knowledge_fts(rowid,topic,content) VALUES(new.id,new.topic,new.content); END;
        CREATE TABLE IF NOT EXISTS tasks(id TEXT PRIMARY KEY, title TEXT NOT NULL, status TEXT NOT NULL, steps TEXT NOT NULL, created REAL NOT NULL, updated REAL NOT NULL, error TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY, ts REAL NOT NULL, action TEXT NOT NULL, details TEXT NOT NULL, result TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS notifications(id INTEGER PRIMARY KEY, ts REAL NOT NULL, category TEXT NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL, dismissed INTEGER DEFAULT 0, dedupe_key TEXT UNIQUE);
        CREATE TABLE IF NOT EXISTS outcomes(id INTEGER PRIMARY KEY, ts REAL NOT NULL, intent TEXT NOT NULL, outcome TEXT NOT NULL, detail TEXT NOT NULL);
        """)
def audit(action, details="", result="recorded"):
    init()
    with _lock, connect() as c:
        c.execute("INSERT INTO audit(ts,action,details,result) VALUES(?,?,?,?)",(time.time(),str(action)[:120],str(details)[:2000],str(result)[:120]))
def add_note(topic, content):
    init(); now=time.time()
    with _lock, connect() as c:
        cur=c.execute("INSERT INTO knowledge(topic,content,created,updated) VALUES(?,?,?,?)",(str(topic)[:120],str(content)[:20000],now,now))
        return cur.lastrowid
def search_notes(query, limit=10):
    init()
    with connect() as c:
        try:
            rows=c.execute("SELECT k.id,k.topic,k.content FROM knowledge_fts f JOIN knowledge k ON k.id=f.rowid WHERE knowledge_fts MATCH ? ORDER BY rank LIMIT ?",(query,limit)).fetchall()
        except sqlite3.OperationalError:
            q=f"%{query}%"; rows=c.execute("SELECT id,topic,content FROM knowledge WHERE topic LIKE ? OR content LIKE ? ORDER BY updated DESC LIMIT ?",(q,q,limit)).fetchall()
    return [dict(r) for r in rows]
def delete_note(note_id):
    init()
    with _lock, connect() as c: return c.execute("DELETE FROM knowledge WHERE id=?",(int(note_id),)).rowcount > 0
def notification(category,title,body,dedupe_key=""):
    init()
    with _lock, connect() as c:
        c.execute("INSERT OR IGNORE INTO notifications(ts,category,title,body,dedupe_key) VALUES(?,?,?,?,?)",(time.time(),category[:50],title[:200],body[:2000],dedupe_key or None))
def recent_notifications(limit=30):
    init()
    with connect() as c:
        return [dict(r) for r in c.execute("SELECT * FROM notifications WHERE dismissed=0 ORDER BY ts DESC LIMIT ?",(limit,))]
def audit_tail(limit=30):
    init()
    with connect() as c: return [dict(r) for r in c.execute("SELECT * FROM audit ORDER BY id DESC LIMIT ?",(limit,))]
