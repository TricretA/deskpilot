import pytest

from automation import excel_automation as ex
from automation.base import AutomationError, Cancelled
from models.task import Task
from tests.test_automation import ctx


def xtask(path, steps, **kw):
    return Task(name="x", type="excel", config={"workbook": str(path), "backend": "openpyxl", "steps": steps, **kw})


def test_create_write_formula_format_save_and_reload(tmp_path):
    import openpyxl
    p = tmp_path / "r.xlsx"
    csvp = tmp_path / "d.csv"; csvp.write_text("item,qty,price\nA,2,1.5\nB,3,2\n")
    steps = [{"action": "import_csv", "cell": "A1", "path": str(csvp)},
             {"action": "formula", "cell": "D2", "value": "=B2*C2"},
             {"action": "set_cell", "cell": "D1", "value": "total"},
             {"action": "add_sheet", "sheet": "Notes"},
             {"action": "set_range", "sheet": "Notes", "cell": "B2", "values": [["x", 1], ["y", 2]]},
             {"action": "format", "cell": "A1:D1", "bold": True},
             {"action": "format", "cell": "C2:C3", "number_format": "0.00"},
             {"action": "autofit"},
             {"action": "read_range", "cell": "A1:C2"}]
    c = ctx()
    ex.run(xtask(p, steps, create_if_missing=True), c)
    wb = openpyxl.load_workbook(p)
    ws = wb.active
    assert ws["A2"].value == "A" and ws["B3"].value == 3 and ws["C2"].value == 1.5   # CSV numbers converted
    assert ws["D2"].value == "=B2*C2" and ws["A1"].font.bold and ws["C2"].number_format == "0.00"
    assert wb["Notes"]["C3"].value == 2
    assert "item | qty | price" in c.output() and "Saved workbook" in c.output()


def test_missing_workbook_and_sheet_errors(tmp_path):
    with pytest.raises(AutomationError, match="not found"):
        ex.run(xtask(tmp_path / "no.xlsx", []), ctx())
    p = tmp_path / "a.xlsx"
    ex.run(xtask(p, [], create_if_missing=True), ctx())
    with pytest.raises(AutomationError, match="Sheet not found"):
        ex.run(xtask(p, [{"action": "set_cell", "sheet": "Nope", "cell": "A1", "value": 1}]), ctx())


def test_unsupported_features_fail_clearly_without_excel(tmp_path):
    p = tmp_path / "a.xlsx"
    ex.run(xtask(p, [], create_if_missing=True), ctx())
    for step in ({"action": "run_macro", "macro": "M"}, {"action": "export_pdf", "path": str(tmp_path / "o.pdf")}):
        with pytest.raises(AutomationError, match="real Microsoft Excel"):
            ex.run(xtask(p, [step]), ctx())


def test_cancel_mid_steps_does_not_save(tmp_path):
    import openpyxl
    p = tmp_path / "a.xlsx"
    ex.run(xtask(p, [], create_if_missing=True), ctx())
    c = ctx(); c.cancel.set()
    with pytest.raises(Cancelled):
        ex.run(xtask(p, [{"action": "set_cell", "cell": "A1", "value": "x"}]), c)
    assert openpyxl.load_workbook(p).active["A1"].value is None


def test_save_as(tmp_path):
    p, q = tmp_path / "a.xlsx", tmp_path / "copy" / "b.xlsx"
    q.parent.mkdir()
    ex.run(xtask(p, [{"action": "set_cell", "cell": "A1", "value": 1}, {"action": "save_as", "path": str(q)}],
                 create_if_missing=True, save_on_finish=False), ctx())
    assert q.exists() and not p.exists()


def test_excel_engine_required_but_missing_is_clear_on_linux(tmp_path):
    t = Task(name="x", type="excel", config={"workbook": str(tmp_path / "a.xlsx"), "backend": "excel"})
    with pytest.raises(AutomationError, match="Microsoft Excel"):
        ex.run(t, ctx())


@pytest.mark.parametrize("bad", [
    {"action": "set_cell", "cell": "A1"}, {"action": "formula", "cell": "A1", "value": "SUM(1)"},
    {"action": "run_macro"}, {"action": "format", "cell": "A1"}, {"action": "export_pdf"}])
def test_invalid_steps_rejected(tmp_path, bad):
    with pytest.raises(Exception):
        xtask(tmp_path / "a.xlsx", [bad])


def test_com_adapter_logic_against_fake_excel_objects(tmp_path, monkeypatch):
    """Exercise ExcelCom's calls with a fake COM object model (the real COM run is tools/verify_excel_com.py)."""
    import sys, types
    log = []

    class Rng:
        def __init__(s, ref): s.ref = ref; s.Font = types.SimpleNamespace()
        def Resize(s, r, c): log.append(("resize", s.ref, r, c)); return s
        def __setattr__(s, k, v):
            if k in ("Value", "Formula", "NumberFormat"):
                log.append((k, s.ref, v))
            else:
                object.__setattr__(s, k, v)
        def __getattr__(s, k):
            if k == "Value": return ((1, 2), (3, 4))
            raise AttributeError(k)
    class WS:
        UsedRange = types.SimpleNamespace(Columns=types.SimpleNamespace(AutoFit=lambda: log.append("autofit")))
        def Range(s, ref): return Rng(ref)
    class WB:
        Name = "w.xlsx"; ActiveSheet = WS()
        def __init__(s): s.Worksheets = lambda name=None: WS(); s.Worksheets.Count = 1
        def Save(s): log.append("save")
        def SaveAs(s, p, f): log.append(("saveas", f))
        def ExportAsFixedFormat(s, t, p): log.append(("pdf", t))
        def Close(s, SaveChanges): log.append("wbclose")
    class App:
        Workbooks = types.SimpleNamespace(Open=lambda p: WB(), Add=lambda: WB())
        def Run(s, m): log.append(("run", m))
        def Quit(s): log.append("quit")
    pc = types.SimpleNamespace(CoInitialize=lambda: log.append("coinit"), CoUninitialize=lambda: log.append("couninit"))
    w32 = types.SimpleNamespace(DispatchEx=lambda n: App())
    monkeypatch.setitem(sys.modules, "pythoncom", pc)
    monkeypatch.setitem(sys.modules, "win32com", types.SimpleNamespace(client=w32))
    monkeypatch.setitem(sys.modules, "win32com.client", w32)
    p = tmp_path / "w.xlsx"; p.write_text("x")
    e = ex.ExcelCom(p, False, False)
    e.set_range("", "B2", [[1, 2], [3]]); e.formula("", "C1", "=1+1"); e.run_macro("Refresh")
    assert e.read_range("", "A1:B2") == [[1, 2], [3, 4]]
    e.export_pdf(tmp_path / "o.pdf"); e.save(); e.close()
    assert ("resize", "B2", 2, 2) in log and ("Formula", "C1", "=1+1") in log
    assert ("run", "'w.xlsx'!Refresh") in log and ("pdf", 0) in log
    assert log[-3:] == ["wbclose", "quit", "couninit"]          # Excel always shut down
