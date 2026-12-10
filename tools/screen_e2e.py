"""REAL input test: opens a real window, then DeskPilot's screen automation moves the real mouse, clicks and types.
Run on Linux:   xvfb-run -a python tools/screen_e2e.py
Run on Windows: python tools/screen_e2e.py        (needs an interactive desktop; do not touch the mouse meanwhile)
Prints PASS/FAIL lines and exits non-zero on failure."""
import os, sys, threading, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
if os.name != "nt":
    os.environ["QT_QPA_PLATFORM"] = "xcb"
from PySide6.QtCore import QPoint, QTimer, Qt
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QApplication, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget

from automation import screen_automation as sa
from automation.base import RunContext
from models.settings import AppSettings
from models.task import Task

app = QApplication([])
w = QWidget(); w.setWindowTitle("DeskPilot e2e"); w.setGeometry(100, 100, 500, 300)
lay = QVBoxLayout(w); edit = QPlainTextEdit(); btn = QPushButton("Press me"); lay.addWidget(edit); lay.addWidget(btn)
clicks = []; btn.clicked.connect(lambda: clicks.append(1))
w.show(); w.raise_(); w.activateWindow()
for _ in range(30): app.processEvents(); time.sleep(0.05)

def center(wd):
    p = wd.mapToGlobal(wd.rect().center()); return p.x(), p.y()
ex, ey = center(edit); bx, by = center(btn)
steps = [{"action": "move", "x": ex, "y": ey}, {"action": "click"},
         {"action": "type", "text": "hello world"},
         {"action": "press", "keys": "enter"},
         {"action": "type", "text": "second line"},
         {"action": "hotkey", "keys": "ctrl+a"},
         {"action": "click", "x": bx, "y": by}, {"action": "click", "x": bx, "y": by, "times": 2}]
# Note: type_table's Tab/Left/Down cell navigation is validated separately, against something that
# actually behaves like a spreadsheet grid (tools/spreadsheet_e2e.py) - a plain text box treats arrow
# keys as ordinary text-cursor movement, not "commit the cell and move", so it is not a fair target for it.
task = Task(name="e2e", type="screen", config={"steps": steps, "countdown_seconds": 0, "step_delay": 0.15,
                                              "move_duration": 0.4, "type_interval": 0.02, "cell_delay": 0.05})
ctx = RunContext(threading.Event(), time.monotonic() + 120, AppSettings())
err = []
def work():
    try: sa.run(task, ctx)
    except Exception as e: err.append(repr(e))
t = threading.Thread(target=work); t.start()
while t.is_alive(): app.processEvents(); time.sleep(0.01)
for _ in range(20): app.processEvents(); time.sleep(0.02)
fails = []
def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  {detail}" if not ok else "")); (None if ok else fails.append(name))
check("automation ran without error", not err, err)
check("typed text arrived via real keyboard", edit.toPlainText() == "hello world\nsecond line", repr(edit.toPlainText()))
check("button was really clicked (3 clicks)", len(clicks) == 3, clicks)
pos = QCursor.pos()
check("pointer really ended on the button", abs(pos.x() - bx) <= 2 and abs(pos.y() - by) <= 2, (pos, bx, by))
print("E2E OK" if not fails else "E2E FAILED"); sys.exit(1 if fails else 0)
