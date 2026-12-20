# THEME.PY
# The one place the AADP look is defined. AADP.py applies APP_STYLE to the whole app.

BG, PANEL, HOVER, PRESSED = "#F2F0EC", "#DAD8D5", "#CFCCC7", "#C4C1BB"
LINE, INK, MUTED, ERROR = "#C9C6C0", "#111111", "#6B6A66", "#B3261E"
FIELD = "#FBFAF8"                      # input boxes, a touch lighter than the page

APP_STYLE = f"""
QWidget#central, QWidget#page {{ background-color: {BG}; }}
QMainWindow {{ background-color: {BG}; }}

QLabel {{ color: {INK}; }}
QLabel#wordmark {{ color: {INK}; padding-left: 14px; }}
QLabel#tagline  {{ color: {MUTED}; }}
QLabel#error    {{ color: {ERROR}; }}

QPushButton {{
    background-color: {PANEL}; color: {INK};
    border: 1px solid {LINE}; border-radius: 12px;
    font-size: 15px; font-weight: 600;
}}
QPushButton:hover   {{ background-color: {HOVER}; border-color: {INK}; }}
QPushButton:pressed {{ background-color: {PRESSED}; }}

QPushButton#primary {{ background-color: {INK}; color: {BG}; border: none; font-size: 17px; }}
QPushButton#primary:hover   {{ background-color: #2B2B2B; }}
QPushButton#primary:pressed {{ background-color: #000000; }}

QComboBox, QDoubleSpinBox, QLineEdit {{
    background-color: {FIELD}; color: {INK};
    border: 1px solid {LINE}; border-radius: 8px;
    padding: 5px 8px; min-height: 22px;
}}
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{ width: 0px; border: none; }}
QComboBox::drop-down {{ border: none; width: 26px; }}
QComboBox:focus, QDoubleSpinBox:focus, QLineEdit:focus {{ border-color: {INK}; }}
QComboBox:disabled, QDoubleSpinBox:disabled {{ color: {MUTED}; background-color: {BG}; }}
QComboBox QAbstractItemView {{
    background-color: {FIELD}; color: {INK}; border: 1px solid {LINE};
    selection-background-color: {INK}; selection-color: {BG}; outline: 0;
}}
QCheckBox {{ color: {INK}; spacing: 8px; }}

QListWidget#sidebar {{ background: transparent; border: none; outline: 0; }}
QListWidget#sidebar::item {{ font-size: 14px; padding: 14px 10px; margin-bottom: 12px; border-radius: 10px; color: {INK}; }}
QListWidget#sidebar::item:hover    {{ background-color: {PANEL}; }}
QListWidget#sidebar::item:selected {{ background-color: {INK}; color: {BG}; }}
QFrame#divider {{ background-color: {INK}; border: none; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}

QSplitter::handle {{ background-color: {LINE}; }}
QStatusBar {{ background-color: {BG}; border-top: 1px solid {LINE}; }}
QStatusBar::item {{ border: none; }}
QProgressBar {{ background-color: {PANEL}; border: none; max-height: 6px; }}
QProgressBar::chunk {{ background-color: {INK}; }}
"""