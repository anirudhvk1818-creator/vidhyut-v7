"""Tiny in-memory state shared by the dev-agent modules (last failing test output / files)."""
import time

last_failure = {"files": set(), "output": "", "time": 0.0}


def set_failure(files, output):
    last_failure["files"] = set(files)
    last_failure["output"] = output
    last_failure["time"] = time.time()


def clear_failure():
    set_failure((), "")
