"""REAL input test of the type_table fix against something that actually behaves like a spreadsheet grid
(Tab commits and moves right; Left/Right/Up/Down, even mid-edit, commit and move - this is the Excel-family
behaviour that a plain text box does NOT have, which is why tools/screen_e2e.py cannot stand in for it).

Run on Linux:   xvfb-run -a python tools/spreadsheet_e2e.py
Run on Windows: python tools/spreadsheet_e2e.py
Prints PASS/FAIL lines and exits non-zero on failure."""
import os
import sys
import threading
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
if os.name != "nt":
    os.environ["QT_QPA_PLATFORM"] = "xcb"

from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import QApplication, QLineEdit, QStyledItemDelegate, QTableWidget, QTableWidgetItem

from automation.base import RunContext
from automation.screen_automation import _type_table
from models.task import ScreenConfig, ScreenStep

ARROWS = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0), Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}


class ExcelLikeEditor(QLineEdit):
    """A cell editor where an arrow key commits the entry and moves the selection, like Excel/GridCraft -
    not like an ordinary text field, where arrow keys just move the text cursor."""

    def __init__(self, table, row, col, parent=None):
        super().__init__(parent)
        self.table, self.row, self.col = table, row, col

    def keyPressEvent(self, ev):
        d = ARROWS.get(ev.key())
        if d is None:
            return super().keyPressEvent(ev)
        self.table.setItem(self.row, self.col, QTableWidgetItem(self.text()))
        nr, nc = self.row + d[1], self.col + d[0]
        if 0 <= nr < self.table.rowCount() and 0 <= nc < self.table.columnCount():
            self.table.setCurrentCell(nr, nc)
        self.table.closePersistentEditor(self.table.item(self.row, self.col) or
                                         self.table.item(self.row, self.col))


class ExcelLikeDelegate(QStyledItemDelegate):
    def createEditor(self, parent, option, index):
        return ExcelLikeEditor(self.parent(), index.row(), index.column(), parent)


app = QApplication([])
ROWS, COLS = 6, 8
table = QTableWidget(ROWS, COLS)
table.setItemDelegate(ExcelLikeDelegate(table))
table.setEditTriggers(table.EditTrigger.AnyKeyPressed | table.EditTrigger.DoubleClicked)
table.setGeometry(100, 100, 520, 220)
table.setCurrentCell(0, 0)
table.show(); table.raise_(); table.activateWindow()
for _ in range(20):
    app.processEvents(); time.sleep(0.05)

step = ScreenStep(action="type_table", rows=[["a1", "b1", "c1"], ["a2", "b2", "c2"], ["a3", "b3"]])
cfg = ScreenConfig(steps=[step], countdown_seconds=0, step_delay=0, cell_delay=0.05, type_interval=0.02)
ctx = RunContext(threading.Event(), time.monotonic() + 120, __import__("models.settings", fromlist=["AppSettings"]).AppSettings())


class FakeBeToReal:
    """Delegates to pyautogui so keystrokes are genuinely sent to the OS, same as DeskPilot does."""

    def __init__(self):
        from automation.screen_backend import PyAutoGuiBackend
        self._be = PyAutoGuiBackend()

    def write(self, t, i): self._be.write(t, i)
    def press(self, k, n): self._be.press(k, n)
    def hotkey(self, keys): self._be.hotkey(keys)


err = []


def work():
    try:
        _type_table(FakeBeToReal(), step, cfg, ctx)
    except Exception as e:  # noqa: BLE001
        err.append(repr(e))


# second pass, straight after the first (cursor is at A4): uneven per-character typing, a row pause and a
# Ctrl+S checkpoint mid-table must not disturb the cell positions either
step2 = ScreenStep(action="type_table", rows=[["p1", "q1"], ["p2", "q2"], ["p3", "q3"]], save_every=2)
cfg2 = ScreenConfig(steps=[step2], countdown_seconds=0, step_delay=0, cell_delay=0.05, type_interval=0.02,
                    row_delay=0.05, type_variation=0.4)


def work():  # noqa: F811
    try:
        be = FakeBeToReal()
        _type_table(be, step, cfg, ctx)
        _type_table(be, step2, cfg2, ctx)
    except Exception as e:  # noqa: BLE001
        err.append(repr(e))


t = threading.Thread(target=work)
t.start()
while t.is_alive():
    app.processEvents(); time.sleep(0.01)
for _ in range(20):
    app.processEvents(); time.sleep(0.02)

expected = {(0, 0): "a1", (0, 1): "b1", (0, 2): "c1", (1, 0): "a2", (1, 1): "b2", (1, 2): "c2",
           (2, 0): "a3", (2, 1): "b3",
           (3, 0): "p1", (3, 1): "q1", (4, 0): "p2", (4, 1): "q2", (5, 0): "p3", (5, 1): "q3"}
got = {}
for r in range(ROWS):
    for c in range(COLS):
        it = table.item(r, c)
        if it and it.text():
            got[(r, c)] = it.text()

fails = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  {detail}" if not ok else ""))
    if not ok:
        fails.append(name)


check("ran without error", not err, err)
check("grid matches exactly - no diagonal drift", got == expected, (expected, got))
print("E2E OK" if not fails else "E2E FAILED")
sys.exit(1 if fails else 0)
