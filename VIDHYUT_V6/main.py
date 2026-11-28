"""VIDHYUT - futuristic AI desktop assistant.  Run: python main.py

Startup is logged to  %APPDATA%\\VIDHYUT\\vidhyut.log  - if the .exe ever fails to open, that file says why
(and a message box is shown instead of silently doing nothing).
"""
import faulthandler
import logging
import os
import sys
import threading
import traceback

try:
    from core import config
    LOG_FILE = config.DATA_DIR / "vidhyut.log"
except Exception:                                   # even config failed: log next to the program
    LOG_FILE = os.path.join(os.path.expanduser("~"), "vidhyut_startup_error.log")

logging.basicConfig(filename=str(LOG_FILE), level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(message)s")
# A windowed .exe has no console: sys.stdout/stderr are None and some libraries crash on print().
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w")
try:                                                # native crashes (segfault etc.) also end up in the log
    faulthandler.enable(open(str(LOG_FILE), "a"))
except Exception:
    pass


def _fatal_box(text):
    """Message box that works even if Qt itself failed to load (Windows only)."""
    try:
        if os.name == "nt":
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, text[:1500], "VIDHYUT - startup error", 0x10)
    except Exception:
        pass


def _excepthook(t, v, tb):
    text = "".join(traceback.format_exception(t, v, tb))
    logging.error(text)
    try:
        from PyQt6.QtWidgets import QMessageBox
        QMessageBox.critical(None, "VIDHYUT - error", f"{v}\n\nDetails saved in:\n{LOG_FILE}")
    except Exception:
        _fatal_box(f"{v}\n\nDetails saved in:\n{LOG_FILE}")


def main():
    sys.excepthook = _excepthook
    threading.excepthook = lambda a: logging.error("thread error: %s", a.exc_value, exc_info=a.exc_value)
    logging.info("VIDHYUT starting (frozen=%s, python=%s)", getattr(sys, "frozen", False), sys.version.split()[0])
    # Mark only a dedicated onedir folder so the self-updater can never rename a
    # generic parent such as Desktop, Downloads or a user's project directory.
    if getattr(sys, "frozen", False):
        try:
            install_dir = __import__("pathlib").Path(sys.executable).resolve().parent
            if install_dir.name.casefold() == "vidhyut":
                marker = install_dir / "VIDHYUT_INSTALL_ROOT.txt"
                if not marker.exists():
                    marker.write_text("VIDHYUT_INSTALL_ROOT_V1", encoding="utf-8")
        except OSError:
            logging.warning("Could not write Vidhyut install marker; self-update will remain disabled.")
    from PyQt6.QtWidgets import QApplication
    app = QApplication(sys.argv)
    app.setApplicationName("VIDHYUT")
    from ui.theme import QSS
    from ui.main_window import MainWindow
    app.setStyleSheet(QSS)
    win = MainWindow()
    win.show()
    logging.info("main window shown")
    sys.exit(app.exec())


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except BaseException:                           # import errors etc. - never fail silently
        err = traceback.format_exc()
        logging.error(err)
        _fatal_box(f"VIDHYUT could not start:\n\n{err[-900:]}\n\nFull log:\n{LOG_FILE}")
        sys.exit(1)
