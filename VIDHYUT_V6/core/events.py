"""Thread-safe signal bus between worker thread and the GUI."""
from PyQt6.QtCore import QObject, pyqtSignal


class Bus(QObject):
    status = pyqtSignal(str)               # small status line text
    approval_requested = pyqtSignal(object)  # ApprovalRequest
    reply_ready = pyqtSignal(str, bool)    # text, is_error
    quick_reply = pyqtSignal(str)          # instant local command result (folder open / volume) - shown, not spoken
    notice = pyqtSignal(str)               # visible system line in the chat
    image = pyqtSignal(str)                # path of a generated image to show in chat
    memory_changed = pyqtSignal()
    accounts_changed = pyqtSignal()
    ui_command = pyqtSignal(str, str)      # kind ('tab' | 'timecore'), argument - handled on the GUI thread
    sports_changed = pyqtSignal()          # SPORTS tab data changed (also from chat tools)
    tabs_changed = pyqtSignal()            # custom tab created / deleted / locked / column added -> rebuild MORE menu
    tab_rows_changed = pyqtSignal(str)     # rows of one custom tab changed (tab id)


bus = Bus()
