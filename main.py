"""DeskPilot entry point.

Flags:  --minimized   start hidden in the tray
        --self-test   build the full app headlessly, then exit 0 (used to verify packaged builds)
"""
import os
import sys

if "--self-test" in sys.argv:
    import tempfile
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ["DESKPILOT_HOME"] = tempfile.mkdtemp(prefix="deskpilot-home-")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtCore import QLockFile, QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

from app.application import DeskPilotCore
from ui.icons import app_icon
from ui.main_window import MainWindow


def main() -> int:
    qapp = QApplication(sys.argv)
    qapp.setApplicationName("DeskPilot")
    qapp.setWindowIcon(app_icon())
    qapp.setQuitOnLastWindowClosed(False)
    self_test = "--self-test" in sys.argv
    core = DeskPilotCore()
    lock = QLockFile(str(core.home / "deskpilot.lock"))
    if not lock.tryLock(100):
        if not self_test:
            QMessageBox.information(None, "DeskPilot", "DeskPilot is already running (check the system tray).")
        return 1
    core.start()
    win = MainWindow(core)
    qapp.aboutToQuit.connect(core.shutdown)
    s = core.settings.get()
    if self_test:
        from app import selftest
        win.show()
        ok = selftest.run(core, win, qapp)
        win._quitting = True
        core.shutdown()
        lock.unlock()
        return 0 if ok else 1
    elif not ("--minimized" in sys.argv or (s.start_minimized and hasattr(win, "tray"))):
        win.show()
    code = qapp.exec()
    lock.unlock()
    return code


if __name__ == "__main__":
    sys.exit(main())
