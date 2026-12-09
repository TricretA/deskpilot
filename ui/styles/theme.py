"""Dark (default) and light Qt stylesheets."""

PALETTES = {
    "dark": dict(bg="#14161a", surface="#1b1e24", raised="#22262e", border="#2c313a", text="#e6e8ec",
                 muted="#8b92a1", accent="#4c8dff", accent_hi="#6aa0ff", ok="#3fb97f", bad="#e5534b",
                 warn="#d9a441", sel="#27406b"),
    "light": dict(bg="#f4f5f7", surface="#ffffff", raised="#eef0f3", border="#d5d9e0", text="#1b1f27",
                  muted="#697386", accent="#2f6fe4", accent_hi="#4c88f0", ok="#1e9d63", bad="#cf3b33",
                  warn="#b9811d", sel="#cfe0ff"),
}
STATUS_COLORS = {"success": "ok", "failed": "bad", "timeout": "bad", "cancelled": "warn",
                 "interrupted": "warn", "running": "accent"}


def color(theme: str, key: str) -> str:
    return PALETTES[theme][key]


def stylesheet(theme: str = "dark") -> str:
    p = PALETTES.get(theme, PALETTES["dark"])
    return """
* { font-family: "Segoe UI", "Inter", "Noto Sans", sans-serif; font-size: 13px; color: %(text)s; }
QMainWindow, QDialog, QWidget#page { background: %(bg)s; }
QWidget#sidebar { background: %(surface)s; border-right: 1px solid %(border)s; }
QLabel#brand { font-size: 17px; font-weight: 600; padding: 4px 8px 14px 8px; }
QLabel#h1 { font-size: 20px; font-weight: 600; }
QLabel#muted, QLabel[muted="true"] { color: %(muted)s; }
QPushButton#nav { text-align: left; padding: 9px 14px; border: none; border-radius: 6px;
  background: transparent; color: %(muted)s; }
QPushButton#nav:hover { background: %(raised)s; color: %(text)s; }
QPushButton#nav:checked { background: %(sel)s; color: %(text)s; font-weight: 600; }
QPushButton { background: %(raised)s; border: 1px solid %(border)s; border-radius: 6px; padding: 6px 14px; }
QPushButton:hover { border-color: %(accent)s; }
QPushButton:disabled { color: %(muted)s; border-color: %(border)s; background: %(surface)s; }
QPushButton#primary { background: %(accent)s; border-color: %(accent)s; color: white; font-weight: 600; }
QPushButton#primary:hover { background: %(accent_hi)s; }
QPushButton#danger { background: %(bad)s; border-color: %(bad)s; color: white; font-weight: 600; }
QFrame#card { background: %(surface)s; border: 1px solid %(border)s; border-radius: 10px; }
QLabel#cardTitle { color: %(muted)s; font-size: 12px; }
QLabel#cardValue { font-size: 24px; font-weight: 600; }
QLabel#pill { padding: 3px 10px; border-radius: 10px; font-weight: 600; background: %(raised)s; }
QLineEdit, QPlainTextEdit, QSpinBox, QComboBox, QDateTimeEdit, QDateEdit, QTimeEdit {
  background: %(surface)s; border: 1px solid %(border)s; border-radius: 6px; padding: 5px 8px;
  selection-background-color: %(sel)s; }
QLineEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QComboBox:focus { border-color: %(accent)s; }
QComboBox QAbstractItemView { background: %(surface)s; border: 1px solid %(border)s; selection-background-color: %(sel)s; }
QTableWidget, QListWidget { background: %(surface)s; border: 1px solid %(border)s; border-radius: 8px;
  gridline-color: %(border)s; alternate-background-color: %(bg)s; selection-background-color: %(sel)s;
  selection-color: %(text)s; outline: 0; }
QTableWidget::item { padding: 4px 8px; border: none; }
QHeaderView::section { background: %(raised)s; color: %(muted)s; border: none; border-bottom: 1px solid %(border)s;
  padding: 6px 8px; font-weight: 600; }
QCheckBox::indicator { width: 16px; height: 16px; border: 1px solid %(border)s; border-radius: 4px; background: %(surface)s; }
QCheckBox::indicator:checked { background: %(accent)s; border-color: %(accent)s; }
QGroupBox { border: 1px solid %(border)s; border-radius: 8px; margin-top: 10px; padding: 10px; }
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; color: %(muted)s; }
QScrollBar:vertical { background: transparent; width: 10px; }
QScrollBar::handle:vertical { background: %(border)s; border-radius: 5px; min-height: 24px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
QMenu, QToolTip { background: %(surface)s; border: 1px solid %(border)s; }
QMenu::item:selected { background: %(sel)s; }
QMessageBox { background: %(bg)s; }
""" % p
