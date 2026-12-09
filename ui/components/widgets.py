"""Small reusable widgets."""
from __future__ import annotations

from PySide6.QtWidgets import (QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget, QHeaderView,
                               QAbstractItemView)
from PySide6.QtGui import QColor

from ui.styles.theme import STATUS_COLORS, color


class Card(QFrame):
    def __init__(self, title: str):
        super().__init__()
        self.setObjectName("card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(4)
        t = QLabel(title); t.setObjectName("cardTitle")
        self.value = QLabel("-"); self.value.setObjectName("cardValue")
        self.sub = QLabel(""); self.sub.setObjectName("muted"); self.sub.setWordWrap(True)
        for w in (t, self.value, self.sub):
            lay.addWidget(w)

    def set(self, value: str, sub: str = "", color_hex: str | None = None) -> None:
        self.value.setText(value)
        self.value.setStyleSheet(f"color: {color_hex};" if color_hex else "")
        self.sub.setText(sub)


class PathEdit(QWidget):
    """Line edit with Browse buttons. mode: 'dir' | 'file' | 'any'."""

    def __init__(self, mode: str = "any"):
        super().__init__()
        lay = QHBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0)
        self.edit = QLineEdit(); lay.addWidget(self.edit, 1)
        if mode in ("dir", "any"):
            b = QPushButton("Folder…"); b.clicked.connect(self._dir); lay.addWidget(b)
        if mode in ("file", "any"):
            b = QPushButton("File…"); b.clicked.connect(self._file); lay.addWidget(b)

    def _dir(self):
        p = QFileDialog.getExistingDirectory(self, "Choose folder", self.edit.text())
        if p: self.edit.setText(p)

    def _file(self):
        p, _ = QFileDialog.getOpenFileName(self, "Choose file", self.edit.text())
        if p: self.edit.setText(p)

    def text(self) -> str: return self.edit.text().strip()
    def setText(self, s: str) -> None: self.edit.setText(s)


def make_table(headers: list[str]) -> QTableWidget:
    t = QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.verticalHeader().setVisible(False)
    t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    t.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    t.setAlternatingRowColors(True)
    t.setShowGrid(False)
    t.horizontalHeader().setStretchLastSection(True)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
    return t


def set_row(table: QTableWidget, row: int, values: list[str], status_col: int | None = None,
            theme: str = "dark", user_data=None) -> None:
    for c, v in enumerate(values):
        it = QTableWidgetItem(v)
        if c == status_col and v.lower() in STATUS_COLORS:
            it.setForeground(QColor(color(theme, STATUS_COLORS[v.lower()])))
        if c == 0 and user_data is not None:
            it.setData(0x0100, user_data)  # Qt.UserRole
        table.setItem(row, c, it)


def page_header(title: str, subtitle: str = "") -> QWidget:
    w = QWidget(); lay = QVBoxLayout(w); lay.setContentsMargins(0, 0, 0, 6); lay.setSpacing(2)
    h = QLabel(title); h.setObjectName("h1"); lay.addWidget(h)
    if subtitle:
        s = QLabel(subtitle); s.setObjectName("muted"); lay.addWidget(s)
    return w


def fmt_duration(sec: float | None) -> str:
    if sec is None: return "-"
    if sec < 1: return f"{sec * 1000:.0f} ms"
    if sec < 60: return f"{sec:.1f} s"
    m, s = divmod(int(sec), 60)
    return f"{m}m {s:02d}s" if m < 60 else f"{m // 60}h {m % 60:02d}m"


def fmt_dt(ts: float | None) -> str:
    from datetime import datetime
    return "-" if ts is None else datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")
