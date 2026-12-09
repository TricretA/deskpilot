"""Run on Windows only (CI runs these on windows-latest; run them locally with: pytest tests/test_windows_only.py -v).
The real-Excel test additionally needs Microsoft Excel installed and is SKIPPED (not passed) without it."""
import os
import shutil

import pytest

from app import security, startup
from automation import excel_automation as ex
from automation import script_execution
from models.settings import AppSettings
from models.task import Task
from tests.test_automation import ctx

win_only = pytest.mark.skipif(os.name != "nt", reason="Windows only")


@win_only
def test_start_with_windows_registry_roundtrip():
    import winreg
    def value():
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, startup.RUN_KEY) as k:
                return winreg.QueryValueEx(k, startup.VALUE)[0]
        except FileNotFoundError:
            return None
    try:
        startup.set_enabled(True)
        assert value() and "main.py" in value() or value().endswith('.exe"')
    finally:
        startup.set_enabled(False)
    assert value() is None


@win_only
def test_powershell_script_runs_approved(tmp_path):
    if not (shutil.which("powershell") or shutil.which("pwsh")):
        pytest.skip("no PowerShell")
    p = tmp_path / "s.ps1"
    p.write_text("param($a) Write-Output \"hello $a\"; Write-Error 'oops' -ErrorAction Continue")
    s = AppSettings(approved_scripts=[security.approve_script(p)])
    c = ctx(s, timeout=60)
    script_execution.run(Task(name="ps", type="script", config={"path": str(p), "args": "world"}), c)
    assert "hello world" in c.output()


@win_only
def test_python_script_runs_with_system_python(tmp_path):
    p = tmp_path / "s.py"; p.write_text("print('py ok')")
    c = ctx(AppSettings(approved_scripts=[security.approve_script(p)]), timeout=60)
    script_execution.run(Task(name="py", type="script", config={"path": str(p)}), c)
    assert "py ok" in c.output()


@pytest.mark.skipif(not ex.excel_available(), reason="Microsoft Excel not installed on this machine")
def test_real_microsoft_excel_end_to_end(tmp_path):
    import openpyxl
    pdf = tmp_path / "out" / "report.pdf"
    steps = [{"action": "set_range", "cell": "A1", "values": [[2, 3], [4, 5]]},
             {"action": "formula", "cell": "C1", "value": "=A1*B1"},
             {"action": "formula", "cell": "C2", "value": "=SUM(A1:B2)"},
             {"action": "read_range", "cell": "C1:C2"},
             {"action": "format", "cell": "A1:C1", "bold": True},
             {"action": "autofit"}, {"action": "add_sheet", "sheet": "Extra"},
             {"action": "export_pdf", "path": str(pdf)}]
    wb = tmp_path / "w.xlsx"
    c = ctx(timeout=120)
    ex.run(Task(name="x", type="excel", config={"workbook": str(wb), "backend": "excel", "create_if_missing": True,
                                                 "steps": steps}), c)
    assert "Engine: excel" in c.output()
    assert "6" in c.output() and "14" in c.output()          # Excel really recalculated the formulas
    assert pdf.exists() and pdf.stat().st_size > 1000
    ws = openpyxl.load_workbook(wb, data_only=True).active
    assert ws["C1"].value == 6 and ws["C2"].value == 14
    assert "Extra" in openpyxl.load_workbook(wb).sheetnames
