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


def demo_sales(count: int, seed: int = 1) -> list[list]:
    """Deterministic demo data: header + `count` rows of Date, Region, Product, Units, UnitPrice."""
    import random
    rnd = random.Random(seed)
    prices = {"Pens": 1.5, "Notebooks": 3.25, "Staplers": 8.0, "Markers": 2.75, "Folders": 0.9, "Lamps": 24.0}
    regions = ["North", "South", "East", "West"]
    rows: list[list] = [["Date", "Region", "Product", "Units", "UnitPrice"]]
    for i in range(count):
        prod = rnd.choice(list(prices))
        rows.append([f"2026-{1 + i * 12 // max(count, 1):02d}-{1 + i % 28:02d}", rnd.choice(regions), prod,
                     rnd.randint(1, 60), prices[prod]])
    return rows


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

    def _flat(self, sheet, ref):
        cells = self._ws(sheet)[ref]
        return [cells] if not isinstance(cells, tuple) else [c for r in cells for c in (r if isinstance(r, tuple) else [r])]

    def fmt(self, sheet, ref, **o):
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
        ws = self._ws(sheet)
        if o.get("merge"):
            ws.merge_cells(ref)
        for c in self._flat(sheet, ref):
            if any(o.get(k) is not None and o.get(k) != "" for k in ("bold", "font_color", "font_size")):
                f = c.font
                c.font = Font(name=f.name, size=o.get("font_size") or f.size,
                              bold=f.bold if o.get("bold") is None else o["bold"],
                              color=o.get("font_color") or f.color)
            if o.get("number_format"):
                c.number_format = o["number_format"]
            if o.get("fill"):
                c.fill = PatternFill("solid", start_color=o["fill"], end_color=o["fill"])
            if o.get("border"):
                side = Side(style="thin", color="999999")
                c.border = Border(left=side, right=side, top=side, bottom=side)
            if o.get("align") or o.get("wrap") is not None:
                c.alignment = Alignment(horizontal=o.get("align") or None, wrap_text=o.get("wrap"))

    def rename_sheet(self, sheet, new): self._ws(sheet).title = new

    def freeze(self, sheet, cell): self._ws(sheet).freeze_panes = cell

    def set_width(self, sheet, col, width): self._ws(sheet).column_dimensions[col.upper()].width = width

    def cond_format(self, sheet, ref, threshold, fill):
        from openpyxl.formatting.rule import CellIsRule
        from openpyxl.styles import PatternFill
        self._ws(sheet).conditional_formatting.add(ref, CellIsRule(
            operator="greaterThan", formula=[str(threshold)], fill=PatternFill("solid", start_color=fill, end_color=fill)))

    def chart(self, sheet, kind, data_range, cats_range, anchor, title):
        from openpyxl.chart import BarChart, LineChart, PieChart, Reference
        from openpyxl.utils.cell import range_boundaries
        ws = self._ws(sheet)
        ch = {"bar": BarChart, "line": LineChart, "pie": PieChart}[kind]()
        ch.title = title or None
        c1, r1, c2, r2 = range_boundaries(data_range)
        ch.add_data(Reference(ws, min_col=c1, min_row=r1, max_col=c2, max_row=r2), titles_from_data=True)
        if cats_range:
            k1, q1, k2, q2 = range_boundaries(cats_range)
            ch.set_categories(Reference(ws, min_col=k1, min_row=q1, max_col=k2, max_row=q2))
        ch.width, ch.height = 18, 9
        ws.add_chart(ch, anchor)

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

    @staticmethod
    def _bgr(hex6): return int(hex6[4:6] + hex6[2:4] + hex6[0:2], 16)

    def fmt(self, sheet, ref, **o):
        rng = self._ws(sheet).Range(ref)
        if o.get("merge"): rng.Merge()
        if o.get("bold") is not None: rng.Font.Bold = o["bold"]
        if o.get("number_format"): rng.NumberFormat = o["number_format"]
        if o.get("fill"): rng.Interior.Color = self._bgr(o["fill"])
        if o.get("font_color"): rng.Font.Color = self._bgr(o["font_color"])
        if o.get("font_size"): rng.Font.Size = o["font_size"]
        if o.get("border"): rng.Borders.LineStyle = 1
        if o.get("wrap") is not None: rng.WrapText = o["wrap"]
        if o.get("align"): rng.HorizontalAlignment = {"left": -4131, "center": -4108, "right": -4152}[o["align"]]

    def rename_sheet(self, sheet, new): self._ws(sheet).Name = new
    def freeze(self, sheet, cell):
        ws = self._ws(sheet); ws.Activate(); self.app.ActiveWindow.FreezePanes = False
        ws.Range(cell).Select(); self.app.ActiveWindow.FreezePanes = True
    def set_width(self, sheet, col, width): self._ws(sheet).Columns(col.upper()).ColumnWidth = width
    def cond_format(self, sheet, ref, threshold, fill):
        fc = self._ws(sheet).Range(ref).FormatConditions.Add(1, 5, str(threshold))   # xlCellValue, xlGreater
        fc.Interior.Color = self._bgr(fill)
    def chart(self, sheet, kind, data_range, cats_range, anchor, title):
        ws = self._ws(sheet)
        left, top = ws.Range(anchor).Left, ws.Range(anchor).Top
        co = ws.ChartObjects().Add(left, top, 480, 260)
        ch = co.Chart
        ch.ChartType = {"bar": 51, "line": 4, "pie": 5}[kind]
        ch.SetSourceData(ws.Range(data_range))
        if cats_range: ch.SeriesCollection(1).XValues = ws.Range(cats_range)
        if title: ch.HasTitle = True; ch.ChartTitle.Text = title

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
            eng.fmt(s.sheet, s.cell, bold=s.bold, number_format=s.number_format, fill=s.fill, font_color=s.font_color,
                    font_size=s.font_size, align=s.align, border=s.border, wrap=s.wrap, merge=s.merge)
            ctx.say(f"{i}. formatted {where}")
        elif a == "rename_sheet":
            eng.rename_sheet(s.sheet, str(s.value)); ctx.say(f"{i}. renamed sheet to {s.value}")
        elif a == "generate_data":
            rows = demo_sales(s.count, s.seed)
            eng.set_range(s.sheet, s.cell, rows); ctx.say(f"{i}. generated {s.count} demo sales rows at {where}")
        elif a == "formula_fill":
            from openpyxl.utils.cell import coordinate_from_string
            col, r0 = coordinate_from_string(s.cell)
            for r in range(r0, r0 + s.count):
                ctx.check(); eng.formula(s.sheet, f"{col}{r}", str(s.value).replace("{r}", str(r)))
            ctx.say(f"{i}. filled {s.count} formulas down column {col}")
        elif a == "chart":
            eng.chart(s.sheet, s.kind, s.data_range, s.cats_range, s.cell, s.title); ctx.say(f"{i}. added {s.kind} chart '{s.title}'")
        elif a == "conditional_format":
            eng.cond_format(s.sheet, s.cell, s.threshold, s.fill or "FFC7CE"); ctx.say(f"{i}. highlight > {s.threshold} in {s.cell}")
        elif a == "freeze":
            eng.freeze(s.sheet, s.cell); ctx.say(f"{i}. froze panes at {s.cell}")
        elif a == "set_width":
            eng.set_width(s.sheet, s.cell, s.width); ctx.say(f"{i}. column {s.cell} width {s.width}")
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
