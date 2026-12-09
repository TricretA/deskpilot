"""End-to-end self test, runnable from source and from the packaged executable (main.py --self-test)."""
from __future__ import annotations

import os
import tempfile
import time
from pathlib import Path


def run(core, window, qapp) -> bool:
    from models.task import Task
    results: list[tuple[str, str, str]] = []

    def check(name, fn):
        try:
            detail = fn() or ""
            results.append((name, "PASS", str(detail)))
        except Exception as e:  # noqa: BLE001
            results.append((name, "FAIL", f"{type(e).__name__}: {e}"))

    tmp = Path(tempfile.mkdtemp(prefix="deskpilot-selftest-"))

    def engine_e2e():
        (tmp / "a.txt").write_text("same"); (tmp / "b.txt").write_text("same")
        t = core.tasks.create(Task(name="selftest", type="file",
                                   config={"operation": "duplicates", "source": str(tmp)}))
        eid = core.engine.submit(t.id)
        end = time.time() + 10
        while time.time() < end:
            qapp.processEvents()
            e = core.db.get_execution(eid)
            if e.status != "running":
                break
            time.sleep(0.02)
        assert e.status == "success" and "1 duplicate set" in e.output, f"{e.status} {e.error}"
        return "background run + history recorded"

    def excel_engine():
        import openpyxl
        from automation import excel_automation as ex
        from automation.base import RunContext
        import threading
        p = tmp / "t.xlsx"
        t = Task(name="x", type="excel", config={"workbook": str(p), "backend": "openpyxl", "create_if_missing": True,
                                                  "steps": [{"action": "set_cell", "cell": "A1", "value": 7},
                                                            {"action": "formula", "cell": "B1", "value": "=A1*2"}]})
        ctx = RunContext(threading.Event(), time.monotonic() + 30, core.settings.get())
        ex.run(t, ctx)
        assert openpyxl.load_workbook(p).active["B1"].value == "=A1*2"
        from automation.excel_automation import excel_available
        return f"file engine OK; real Excel available: {excel_available()}"

    def playwright_import():
        import playwright.sync_api  # noqa: F401
        return "importable"

    def pywin32_import():
        if os.name != "nt":
            return "n/a (not Windows)"
        import pythoncom, win32com.client  # noqa: F401
        return "importable"

    def tray():
        from PySide6.QtWidgets import QSystemTrayIcon
        avail = QSystemTrayIcon.isSystemTrayAvailable()
        if avail:
            assert hasattr(window, "tray"), "tray available but not created"
        return f"system tray available: {avail}"

    def screen_backend():
        from automation.screen_backend import PyAutoGuiBackend
        w, h = PyAutoGuiBackend().size()
        return f"input control ready, screen {w}x{h}"

    check("engine end-to-end", engine_e2e)
    check("excel (file engine)", excel_engine)
    check("playwright (optional)", playwright_import)
    check("pywin32", pywin32_import)
    check("screen automation (optional)", screen_backend)
    check("system tray", tray)
    lines = [f"{s:4} {n}: {d}" for n, s, d in results]
    ok = all(s == "PASS" or n.endswith("(optional)") for n, s, d in results)
    out = "\n".join(lines) + f"\nSELFTEST {'OK' if ok else 'FAILED'}\n"
    print(out)
    (core.home / "selftest.txt").write_text(out, encoding="utf-8")
    return ok
