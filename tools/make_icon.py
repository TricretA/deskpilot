"""Generate assets/icons/deskpilot.png and .ico (run once; needs the venv)."""
import os, sys
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from PySide6.QtGui import QGuiApplication
from ui.icons import make_pixmap

app = QGuiApplication([])
out = os.path.join(os.path.dirname(__file__), "..", "assets", "icons")
os.makedirs(out, exist_ok=True)
pm = make_pixmap(256)
print("png", pm.save(os.path.join(out, "deskpilot.png")))
print("ico", pm.save(os.path.join(out, "deskpilot.ico")))
