"""Excel automation.

Two interchangeable engines behind one step interpreter:
  * ExcelCom   - drives the real Microsoft Excel application through COM (Windows + Excel installed).
                 Supports everything: recalculation, macros, PDF export, visible window.
  * OpenpyxlEngine - edits .xlsx/.xlsm files directly (any OS, no Excel needed). No macros / PDF; formulas
                 are written but not recalculated until Excel opens the file.
Everything goes through documented application APIs (no simulated keystrokes or mouse movement).
"""
from __future__ import annotations

import csv
import os
import sys
from pathlib import Path

from app import security
from automation.base import AutomationError, RunContext, expand_vars
from models.task import ExcelConfig, ExcelStep, Task


def _convert(v: str):
    """CSV text -> number when it is one, else text."""
    for cast in (int, float):
        try:
            return cast(v)
        except ValueError:
            pass
    return v


def read_csv(path: str) -> list[list]:
    p = Path(path).expanduser()
    if not p.is_file():
        raise AutomationError(f"CSV not found: {p}")
    with open(p, newline="", encoding="utf-8-sig") as f:
        return [[_convert(c) for c in row] for row in csv.reader(f)]


class OpenpyxlEngine:
    name = "openpyxl"

    def __init__(self, path: Path, create: bool, visible: bool):
        import openpyxl
        self._opx = openpyxl
        self.path = path
        if path.exists():
            self.wb = openpyxl.load_workbook(path, keep_vba=path.suffix.lower() == ".xlsm")
        elif create:
            self.wb = openpyxl.Workbook()
        else:
            raise AutomationError(f"Workbook not found: {path} (enable 'Create workbook if missing')")
        if path.suffix.lower() == ".xls":
            raise AutomationError("Legacy .xls needs the real Excel engine (Microsoft Excel)")

    def _ws(self, name: str):
        if not name:
            return self.wb.active
        if name not in self.wb.sheetnames:
            raise AutomationError(f"Sheet not found: {name}")
        return self.wb[name]

    def set_cell(self, sheet, cell, value): self._ws(sheet)[cell] = value
    def formula(self, sheet, cell, f): self._ws(sheet)[cell] = f

    def set_range(self, sheet, cell, values):
        from openpyxl.utils.cell import coordinate_from_string, column_index_from_string
        col, row = coordinate_from_string(cell.split(":")[0])
        c0 = column_index_from_string(col)
        ws = self._ws(sheet)
        for r, line in enumerate(values):
            for c, v in enumerate(line):
                ws.cell(row=row + r, column=c0 + c, value=v)

    def read_range(self, sheet, ref):
        rows = self._ws(sheet)[ref]
        if not isinstance(rows, tuple):
            return [[rows.value]]
        return [[c.value for c in r] if isinstance(r, tuple) else [r.value] for r in rows]

    def append_row(self, sheet, values): self._ws(sheet).append(list(values))

    def add_sheet(self, name): self.wb.create_sheet(name)

    def fmt(self, sheet, ref, bold, number_format):
        from openpyxl.styles import Font
        cells = self._ws(sheet)[ref]
        flat = [cells] if not isinstance(cells, tuple) else [c for r in cells for c in (r if isinstance(r, tuple) else [r])]
        for c in flat:
            if bold is not None:
                c.font = Font(bold=bold)
            if number_format:
                c.number_format = number_format

    def autofit(self, sheet):
        ws = self._ws(sheet)
        for col in ws.columns:
            width = max((len(str(c.value)) for c in col if c.value is not None), default=0)
            ws.column_dimensions[col[0].column_letter].width = min(80, width + 2)

    def run_macro(self, name): raise AutomationError("Macros need the real Microsoft Excel engine")
    def export_pdf(self, path): raise AutomationError("PDF export needs the real Microsoft Excel engine")
    def save(self): self.wb.save(self.path)

    def save_as(self, path):
        self.path = Path(path)
        self.wb.save(self.path)

    def close(self): pass


class ExcelCom:
    """Real Microsoft Excel via COM. Only usable on Windows with Excel installed."""
    name = "excel"
    FORMATS = {".xlsx": 51, ".xlsm": 52, ".xlsb": 50, ".xls": 56, ".csv": 6}

    def __init__(self, path: Path, create: bool, visible: bool):
        import pythoncom
        import win32com.client as win32
        pythoncom.CoInitialize()
        self._pythoncom = pythoncom
        self.path = path
        self.app = self.wb = None
        try:
            self.app = win32.DispatchEx("Excel.Application")   # private instance: never touches the user's open Excel
            self.app.Visible = visible
            self.app.DisplayAlerts = False
            self.app.ScreenUpdating = visible
            if path.exists():
                self.wb = self.app.Workbooks.Open(str(path.resolve()))
            elif create:
                self.wb = self.app.Workbooks.Add()
                self.wb.SaveAs(str(path.resolve()), self.FORMATS.get(path.suffix.lower(), 51))
            else:
                raise AutomationError(f"Workbook not found: {path} (enable 'Create workbook if missing')")
        except Exception:
            self.close()
            raise

    def _ws(self, name):
        try:
            return self.wb.Worksheets(name) if name else self.wb.ActiveSheet
        except Exception:
            raise AutomationError(f"Sheet not found: {name}") from None

    def set_cell(self, sheet, cell, value): self._ws(sheet).Range(cell).Value = value
    def formula(self, sheet, cell, f): self._ws(sheet).Range(cell).Formula = f

    def set_range(self, sheet, cell, values):
        ws = self._ws(sheet)
        rows, cols = len(values), max(len(r) for r in values)
        data = tuple(tuple((r[i] if i < len(r) else None) for i in range(cols)) for r in values)
        ws.Range(cell.split(":")[0]).Resize(rows, cols).Value = data

    def read_range(self, sheet, ref):
        v = self._ws(sheet).Range(ref).Value
        if not isinstance(v, tuple):
            return [[v]]
        return [list(r) for r in v]

    def append_row(self, sheet, values):
        ws = self._ws(sheet)
        last = ws.Cells(ws.Rows.Count, 1).End(-4162).Row   # xlUp
        if last == 1 and ws.Cells(1, 1).Value is None:
            last = 0
        ws.Range(ws.Cells(last + 1, 1), ws.Cells(last + 1, len(values))).Value = tuple(values)

    def add_sheet(self, name):
        ws = self.wb.Worksheets.Add(After=self.wb.Worksheets(self.wb.Worksheets.Count))
        ws.Name = name

    def fmt(self, sheet, ref, bold, number_format):
        rng = self._ws(sheet).Range(ref)
        if bold is not None:
            rng.Font.Bold = bold
        if number_format:
            rng.NumberFormat = number_format

    def autofit(self, sheet): self._ws(sheet).UsedRange.Columns.AutoFit()

    def run_macro(self, name):
        self.app.Run(f"'{self.wb.Name}'!{name}")

    def export_pdf(self, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.wb.ExportAsFixedFormat(0, str(Path(path).resolve()))   # 0 = xlTypePDF

    def save(self): self.wb.Save()

    def save_as(self, path):
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        self.wb.SaveAs(str(p.resolve()), self.FORMATS.get(p.suffix.lower(), 51))
        self.path = p

    def close(self):
        try:
            if self.wb is not None:
                self.wb.Close(SaveChanges=False)
        except Exception:
            pass
        try:
            if self.app is not None:
                self.app.Quit()
        except Exception:
            pass
        self.wb = self.app = None
        try:
            self._pythoncom.CoUninitialize()
        except Exception:
            pass


def excel_available() -> bool:
    if os.name != "nt":
        return False
    try:
        import winreg
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, r"Excel.Application\CLSID"))
        import win32com.client  # noqa: F401
        return True
    except Exception:
        return False


def open_engine(cfg: ExcelConfig, path: Path, engines: dict | None = None):
    engines = engines or {"excel": ExcelCom, "openpyxl": OpenpyxlEngine}
    choice = "openpyxl" if cfg.backend in ("file", "openpyxl") else cfg.backend
    if choice == "auto":
        if excel_available():
            try:
                return engines["excel"](path, cfg.create_if_missing, cfg.visible)
            except Exception:  # unlicensed / broken Excel install: fall back to editing the file directly
                pass
        choice = "openpyxl"
    if choice == "excel" and not excel_available():
        raise AutomationError("Microsoft Excel (and pywin32) not found on this computer; use engine 'file'")
    return engines[choice](path, cfg.create_if_missing, cfg.visible)


def run_steps(eng, cfg: ExcelConfig, ctx: RunContext) -> None:
    for i, s in enumerate(cfg.steps, 1):
        ctx.check()
        a = s.action
        where = f"{s.sheet + '!' if s.sheet else ''}{s.cell}"
        if a == "set_cell":
            v = expand_vars(s.value) if isinstance(s.value, str) and not s.value.startswith("=") else s.value
            eng.set_cell(s.sheet, s.cell, v); ctx.say(f"{i}. set {where} = {v!r}")
        elif a == "set_range":
            vals = [[expand_vars(c) if isinstance(c, str) else c for c in r] for r in s.values]
            eng.set_range(s.sheet, s.cell, vals); ctx.say(f"{i}. wrote {len(vals)} row(s) at {where}")
        elif a == "append_row":
            row = [expand_vars(c) if isinstance(c, str) else c for c in s.values[0]]
            eng.append_row(s.sheet, row); ctx.say(f"{i}. appended row: {row}")
        elif a == "formula":
            eng.formula(s.sheet, s.cell, s.value); ctx.say(f"{i}. formula {where} {s.value}")
        elif a == "import_csv":
            rows = read_csv(s.path)
            eng.set_range(s.sheet, s.cell, rows); ctx.say(f"{i}. imported {len(rows)} CSV row(s) at {where}")
        elif a == "read_range":
            rows = eng.read_range(s.sheet, s.cell)
            ctx.say(f"{i}. read {where}:\n" + "\n".join("  " + " | ".join("" if v is None else str(v) for v in r) for r in rows[:50]))
        elif a == "add_sheet":
            eng.add_sheet(s.sheet); ctx.say(f"{i}. added sheet {s.sheet}")
        elif a == "format":
            eng.fmt(s.sheet, s.cell, s.bold, s.number_format); ctx.say(f"{i}. formatted {where}")
        elif a == "autofit":
            eng.autofit(s.sheet); ctx.say(f"{i}. autofit columns")
        elif a == "run_macro":
            eng.run_macro(s.macro); ctx.say(f"{i}. ran macro {s.macro}")
        elif a == "save_as":
            dest = security.assert_safe_path(s.path, "save path"); eng.save_as(dest); ctx.say(f"{i}. saved as {dest}")
        elif a == "export_pdf":
            dest = security.assert_safe_path(s.path, "pdf path"); eng.export_pdf(dest); ctx.say(f"{i}. exported PDF {dest}")


def run(task: Task, ctx: RunContext, engines: dict | None = None) -> None:
    cfg: ExcelConfig = task.typed_config()
    path = security.assert_safe_path(cfg.workbook, "workbook")
    eng = open_engine(cfg, path, engines)
    ctx.say(f"Engine: {eng.name} | workbook: {path}")
    try:
        run_steps(eng, cfg, ctx)
        ctx.check()
        if cfg.save_on_finish:
            eng.save(); ctx.say("Saved workbook.")
    finally:
        eng.close()
    if cfg.open_after:
        from automation.launch import open_document
        open_document(eng.path, ctx)
