CY = "#3ce1f5"        # main HUD cyan
CY_DIM = "#5a8f9c"
GOLD = "#ffb800"
TEXT = "#cdeff6"

QSS = f"""
* {{ font-family: 'Consolas', 'Segoe UI'; color: {TEXT}; font-size: 12px; }}
QLabel {{ background: transparent; }}
QLabel#cardSys {{ color: #6f98a3; font-size: 9px; letter-spacing: 2px; }}
QLabel#cardTitle {{ color: {CY}; font-size: 10px; letter-spacing: 3px; font-weight: 700; }}
QLabel#cardTag {{ color: #55808b; font-size: 8px; letter-spacing: 2px; }}
QLabel#logo {{ color: {CY}; font-size: 20px; }}
QLabel#appTitle {{ color: #ffffff; font-size: 13px; font-weight: 700; letter-spacing: 4px; }}
QLabel#appSub {{ color: #5f8f9b; font-size: 8px; letter-spacing: 2px; }}
QLabel#topKey {{ color: #5f8f9b; font-size: 8px; letter-spacing: 2px; }}
QLabel#topVal {{ color: {CY}; font-size: 12px; font-weight: 700; letter-spacing: 2px; }}
QLabel#bigNum {{ color: #ffffff; font-size: 34px; font-weight: 700; }}
QLabel#bigUnit {{ color: {CY}; font-size: 10px; letter-spacing: 2px; }}
QLabel#miniKey {{ color: #5f8f9b; font-size: 8px; letter-spacing: 2px; }}
QLabel#miniVal {{ color: {CY}; font-size: 11px; font-weight: 700; }}
QLabel#pill {{ color: {CY}; font-size: 10px; letter-spacing: 3px; border: 1px solid rgba(60,225,245,110);
              border-radius: 12px; padding: 5px 16px; background: rgba(3,14,20,190); }}
QLabel#status {{ color: #7fc4d6; font-size: 10px; }}
QLabel#approvalTitle {{ color: {GOLD}; font-size: 18px; font-weight: 700; letter-spacing: 3px; }}
QFrame#miniBox {{ border: 1px solid rgba(60,225,245,70); background: rgba(3,14,20,140); }}
QDialog {{ background: #040b10; border: 1px solid {CY}; }}
QPushButton#nav {{ background: transparent; border: none; border-bottom: 2px solid transparent; color: #6f98a3;
                  padding: 8px 5px; letter-spacing: 0px; font-size: 10px; }}
QPushButton#nav:hover {{ color: {CY}; }}
QPushButton#nav:checked, QPushButton#nav[active="true"] {{ color: {CY}; border-bottom: 2px solid {CY}; background: rgba(60,225,245,22); }}
QPushButton#nav::menu-indicator {{ image: none; width: 0px; }}
QMenu {{ background: #06121a; border: 1px solid {CY}; padding: 4px; }}
QMenu::item {{ padding: 7px 26px 7px 14px; letter-spacing: 1px; font-size: 12px; }}
QMenu::item:selected {{ background: {CY}; color: black; }}
QMenu::item:disabled {{ color: #4f7f8a; }}
QMenu::separator {{ height: 1px; background: rgba(60,225,245,70); margin: 4px 8px; }}
QMenu::indicator {{ width: 13px; height: 13px; left: 6px; border: 1px solid {CY}; background: transparent; }}
QMenu::indicator:checked {{ background: {CY}; }}
QSpinBox, QDoubleSpinBox, QDateEdit {{ background: rgba(2, 9, 14, 150); border: 1px solid rgba(60, 225, 245, 80); border-radius: 3px;
    padding: 6px; selection-background-color: {CY}; selection-color: black; }}
QSpinBox:focus, QDoubleSpinBox:focus, QDateEdit:focus {{ border: 1px solid {CY}; }}
QDateEdit::drop-down {{ border: none; width: 22px; }}
QCalendarWidget QWidget {{ background: #06121a; color: {TEXT}; alternate-background-color: #0b2630; }}
QCalendarWidget QAbstractItemView {{ selection-background-color: {CY}; selection-color: black; background: #06121a; }}
QCalendarWidget QToolButton {{ color: {CY}; background: transparent; border: none; padding: 4px 8px; }}
QCalendarWidget QMenu {{ background: #06121a; }}
QCalendarWidget QSpinBox {{ background: #06121a; }}
QPushButton#userChip {{ border: 1px solid rgba(60,225,245,110); border-radius: 14px; padding: 5px 14px; color: {TEXT};
                       background: rgba(3,14,20,190); letter-spacing: 2px; font-size: 10px; }}
QPushButton#hudbtn {{ background: rgba(3,14,20,170); border: 1px solid rgba(60,225,245,120); border-radius: 4px;
                     font-size: 16px; min-width: 42px; max-width: 42px; min-height: 36px; max-height: 36px; padding: 0; }}
QPushButton#hudbtn:hover {{ background: rgba(60,225,245,70); }}
QPushButton#chip {{ background: rgba(3,14,20,170); border: 1px solid rgba(60,225,245,90); border-radius: 11px;
                   padding: 4px 12px; font-size: 10px; color: {CY}; }}
QPushButton#chip:hover {{ background: {CY}; color: black; }}
QTextBrowser, QPlainTextEdit, QLineEdit, QComboBox, QTableWidget, QListWidget {{
    background: rgba(2, 9, 14, 150); border: 1px solid rgba(60, 225, 245, 80); border-radius: 3px; padding: 6px;
    selection-background-color: {CY}; selection-color: black; font-size: 12px; }}
QTextBrowser#log {{ border: none; background: transparent; font-size: 10px; padding: 0; }}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus {{ border: 1px solid {CY}; }}
QComboBox QAbstractItemView {{ background: #06121a; selection-background-color: {CY}; selection-color: black; }}
QHeaderView::section {{ background: rgba(6, 18, 26, 220); color: {CY}; border: none; padding: 6px; }}
QTableWidget {{ gridline-color: rgba(60, 225, 245, 40); }}
QPushButton {{ background: rgba(4, 28, 38, 190); border: 1px solid {CY}; border-radius: 3px; padding: 8px 16px;
              color: {CY}; letter-spacing: 2px; }}
QPushButton:hover {{ background: {CY}; color: black; }}
QPushButton:disabled {{ border-color: #234; color: #456; }}
QPushButton#approve {{ border-color: #19e68c; color: #19e68c; }}
QPushButton#approve:hover {{ background: #19e68c; color: black; }}
QPushButton#deny {{ border-color: #ff4d5e; color: #ff4d5e; }}
QPushButton#deny:hover {{ background: #ff4d5e; color: black; }}
QPushButton#gold {{ border-color: {GOLD}; color: {GOLD}; }}
QPushButton#gold:hover {{ background: {GOLD}; color: black; }}
QScrollBar:vertical {{ background: transparent; width: 8px; }}
QScrollBar::handle:vertical {{ background: rgba(60, 225, 245, 90); border-radius: 4px; min-height: 24px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QToolTip {{ background: #06121a; color: {CY}; border: 1px solid {CY}; }}
"""
