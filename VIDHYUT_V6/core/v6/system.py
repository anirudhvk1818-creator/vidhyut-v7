"""Low-overhead PC status helpers; psutil is optional and no process is modified."""
import os, shutil, platform, socket
from pathlib import Path
def snapshot():
    d={"os":platform.platform(),"cpu_count":os.cpu_count() or 1,"disk_free_gb":round(shutil.disk_usage(Path.home()).free/1024**3,1),"network":"online" if _net() else "offline"}
    try:
        import psutil
        d.update(cpu_percent=psutil.cpu_percent(interval=.15),ram_percent=psutil.virtual_memory().percent,
                 ram_used_gb=round(psutil.virtual_memory().used/1024**3,2),ram_total_gb=round(psutil.virtual_memory().total/1024**3,2),
                 processes=len(psutil.pids()))
        try:
            b=psutil.sensors_battery(); d["battery_percent"]=round(b.percent) if b else None
        except Exception: d["battery_percent"]=None
    except Exception: d["psutil"]="not installed; basic metrics only"
    return d
def _net():
    try:
        s=socket.create_connection(("1.1.1.1",53),timeout=1); s.close(); return True
    except OSError:return False
def report():
    d=snapshot()
    return "\n".join(f"{k.replace('_',' ').title()}: {v}" for k,v in d.items())
