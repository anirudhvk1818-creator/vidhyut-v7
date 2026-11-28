"""Defensive checks and append-only action history. No malware verdicts or auto-execution."""
import ast, hashlib, re
from pathlib import Path
from core.v6 import database, runtime
SUSPICIOUS = [r"powershell\s+.*-enc",r"frombase64string",r"invoke-expression",r"downloadstring",r"certutil\s+-decode",r"bitsadmin\s+/transfer"]
def inspect_text(text, filename=""):
    hits=[p for p in SUSPICIOUS if re.search(p,text,re.I)]
    if filename.lower().endswith((".py",".pyw")):
        try: ast.parse(text)
        except SyntaxError as e: hits.append(f"Python syntax error at line {e.lineno}: {e.msg}")
    return hits
def scan_folder(folder, max_files=500):
    root=Path(folder).expanduser().resolve()
    if not root.is_dir(): return "Folder not found."
    findings=[]; count=0
    for p in root.rglob("*"):
        if not p.is_file() or p.is_symlink(): continue
        count+=1
        if count>max_files: break
        if p.suffix.lower() not in (".py",".ps1",".bat",".cmd",".vbs",".js",".reg"): continue
        try:
            text=p.read_text(encoding="utf-8",errors="replace")
            for hit in inspect_text(text,p.name): findings.append(f"{p}: {hit}")
        except OSError: pass
    database.audit("security_scan",str(root),f"{len(findings)} finding(s)")
    return "\n".join(findings) if findings else f"Scan complete: no configured warning patterns in {min(count,max_files)} files. This is not an antivirus verdict."
def validate_action(action, target=""):
    runtime.check_stop()
    if re.search(r"(?i)(format\s+[a-z]:|diskpart|bcdedit|reg\s+delete|shutdown\s+/s|cipher\s+/w)",str(action)):
        return False,"Destructive/system-level command blocked by V6 policy."
    return True,"Allowed by basic policy; operation-specific approval may still be required."
def audit(action, details, result="completed"): database.audit(action,details,result)
