"""Automatic lightweight settings for older/low-memory Windows PCs.

No external dependency is required. The mode is conservative: systems with two or
fewer logical CPUs, or up to 6 GiB RAM, use lower animation/rendering workloads.
"""
import os
import sys

def _total_ram_gib():
    if sys.platform == "win32":
        try:
            import ctypes

            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            status = MEMORYSTATUSEX()
            status.dwLength = ctypes.sizeof(status)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return status.ullTotalPhys / (1024 ** 3)
        except Exception:
            pass
    try:
        import psutil
        return psutil.virtual_memory().total / (1024 ** 3)
    except Exception:
        return None

def is_low_power(cpu_count, total_ram_gib):
    """Return True for dual-core-era or low-memory machines."""
    return (cpu_count is not None and cpu_count <= 2) or (
        total_ram_gib is not None and total_ram_gib <= 6.0
    )


CPU_COUNT = os.cpu_count() or 2
TOTAL_RAM_GIB = _total_ram_gib()
LOW_POWER_MODE = is_low_power(CPU_COUNT, TOTAL_RAM_GIB)

# Timers are intentionally slower on older PCs to reduce GUI-thread repaint work.
ANIMATION_INTERVAL_MS = 100 if LOW_POWER_MODE else 40
CYBER_INTERVAL_MS = 140 if LOW_POWER_MODE else 40
TIME_CORE_INTERVAL_MS = 100 if LOW_POWER_MODE else 16
MINI_CLOCK_INTERVAL_MS = 120 if LOW_POWER_MODE else 40
GALAXY_POINT_COUNT = 2600 if LOW_POWER_MODE else 9500
STAR_COUNT = 110 if LOW_POWER_MODE else 240
BLACK_HOLE_PARTICLE_COUNT = 22 if LOW_POWER_MODE else 46
ATTRACTOR_TRAIL_LENGTH = 280 if LOW_POWER_MODE else 950
ATTRACTOR_STEPS_MIN = 2 if LOW_POWER_MODE else 4
ATTRACTOR_STEPS_EXTRA = 3 if LOW_POWER_MODE else 9
