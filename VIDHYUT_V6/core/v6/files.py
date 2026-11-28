"""Safe file helpers. Never follows archive paths outside the chosen destination."""
import os, shutil, zipfile, hashlib, mimetypes
from pathlib import Path
from core.v6 import database
def _path(p):
    x=Path(p).expanduser().resolve()
    home=Path.home().resolve()
    if not (x==home or home in x.parents): raise ValueError("V6 file tools are limited to your user profile.")
    return x
def info(path):
    p=_path(path)
    if not p.exists(): return "File not found."
    s=p.stat()
    return f"{p}\nType: {'Folder' if p.is_dir() else mimetypes.guess_type(p.name)[0] or 'unknown'}\nSize: {s.st_size} bytes"
def copy(src,dst):
    a,b=_path(src),_path(dst)
    if not a.exists(): return "Source not found."
    if b.exists(): return "Destination already exists; refusing to overwrite."
    b.parent.mkdir(parents=True,exist_ok=True)
    shutil.copytree(a,b) if a.is_dir() else shutil.copy2(a,b)
    database.audit("file_copy",f"{a} -> {b}","success")
    return f"Copied to {b}"
def move(src,dst):
    a,b=_path(src),_path(dst)
    if not a.exists(): return "Source not found."
    if b.exists(): return "Destination already exists; refusing to overwrite."
    b.parent.mkdir(parents=True,exist_ok=True); shutil.move(str(a),str(b))
    database.audit("file_move",f"{a} -> {b}","success")
    return f"Moved to {b}"
def zip_folder(src,dst):
    a,b=_path(src),_path(dst)
    if not a.is_dir(): return "Source must be a folder."
    if b.exists(): return "Archive already exists; refusing to overwrite."
    b.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(b,"w",zipfile.ZIP_DEFLATED) as z:
        for f in a.rglob("*"):
            if f.is_file() and not f.is_symlink(): z.write(f,f.relative_to(a.parent))
    database.audit("zip_create",f"{a} -> {b}","success")
    return f"ZIP created: {b}"
def unzip(src,dst):
    a,b=_path(src),_path(dst)
    if not zipfile.is_zipfile(a): return "Not a valid ZIP archive."
    b.mkdir(parents=True,exist_ok=True)
    root=b.resolve()
    with zipfile.ZipFile(a) as z:
        entries=z.infolist()
        if len(entries)>5000: return "Archive rejected: more than 5,000 entries."
        if sum(x.file_size for x in entries)>1024*1024*1024: return "Archive rejected: expanded size exceeds 1 GiB."
        for item in entries:
            target=(b/item.filename).resolve()
            if not (target==root or root in target.parents): raise ValueError("Unsafe ZIP entry rejected (path traversal).")
            if ((item.external_attr >> 16) & 0o170000) == 0o120000:
                raise ValueError("Unsafe ZIP symbolic-link entry rejected.")
        z.extractall(b)
    database.audit("zip_extract",f"{a} -> {b}","success")
    return f"Extracted into {b}"
def duplicates(folder, max_files=3000):
    import time
    root=_path(folder); seen={}; dup=[]; count=0; deadline=time.monotonic()+25
    for f in root.rglob("*"):
        if f.is_file() and not f.is_symlink():
            count+=1
            if count>max_files or time.monotonic()>deadline:
                return ("\n".join(dup) if dup else "No duplicates found in scanned files.") + f"\nScan stopped safely at {count-1} files / time limit."
            try:
                h=hashlib.sha256()
                with f.open("rb") as stream:
                    for chunk in iter(lambda:stream.read(1024*1024),b""): h.update(chunk)
                key=(f.stat().st_size,h.hexdigest())
                if key in seen: dup.append(f"{f} == {seen[key]}")
                else: seen[key]=f
            except OSError: pass
    return "\n".join(dup) if dup else "No duplicates found."
def convert_mp4_mp3(src,dst):
    a,b=_path(src),_path(dst)
    if a.suffix.lower()!=".mp4" or b.suffix.lower()!=".mp3": return "Provide an MP4 source and MP3 destination."
    if not a.is_file(): return "Source video not found."
    if b.exists(): return "Destination already exists; original and destination will not be overwritten."
    exe=shutil.which("ffmpeg")
    if not exe: return "FFmpeg is not installed. Install FFmpeg separately; V6 will not download or run an installer automatically."
    import subprocess
    p=subprocess.run([exe,"-nostdin","-i",str(a),"-vn","-codec:a","libmp3lame","-q:a","2",str(b)],capture_output=True,text=True,timeout=900,shell=False)
    if p.returncode:
        try: b.unlink(missing_ok=True)
        except Exception: pass
        return "Conversion failed; original MP4 preserved. "+p.stderr[-800:]
    database.audit("media_convert",f"{a} -> {b}","success")
    return f"MP3 created: {b}. Original MP4 preserved."
