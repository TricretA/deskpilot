# PyInstaller spec: pyinstaller deskpilot.spec --noconfirm
import sys
from PyInstaller.utils.hooks import collect_all
extra_datas, extra_bins, extra_hidden = [], [], []
if sys.platform == "win32":
    extra_hidden += ["pygetwindow", "pyrect", "win32com", "win32com.client", "pythoncom", "pywintypes", "winreg"]
try:  # optional browser module: bundle Playwright's driver if it is installed in the build env
    import playwright  # noqa: F401
    d, b, h = collect_all("playwright")
    extra_datas += d; extra_bins += b; extra_hidden += h
except ImportError:
    pass
a = Analysis(
    ["main.py"], pathex=["."], datas=extra_datas, binaries=extra_bins,
    hiddenimports=[*extra_hidden, "pyautogui", "pyscreeze", "pymsgbox", "pytweening", "PIL", "openpyxl", "tzlocal", *(["tzdata"] if sys.platform == "win32" else []), "apscheduler.triggers.date", "apscheduler.triggers.cron",
                   "apscheduler.triggers.interval", "apscheduler.executors.pool",
                   "apscheduler.jobstores.memory", "psutil"],
    excludes=["tkinter", "PySide6.QtNetwork", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtPdf",
              "PySide6.QtSvg", "PySide6.QtOpenGL"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="DeskPilot", console=False,
          icon="assets/icons/deskpilot.ico" if sys.platform == "win32" else None)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="DeskPilot")
