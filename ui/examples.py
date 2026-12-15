"""Ready-to-run example tasks and the script guide. Loading an example fills the task editor; example
support files (sample CSV / script) are created under the DeskPilot data folder when needed."""
from __future__ import annotations

from pathlib import Path

from app.configuration import data_dir

SAMPLE_PY = '''"""DeskPilot sample script: writes a small report file.

Rules for DeskPilot scripts (also give these to an AI when asking it to write one):
  * Plain Python 3, standard library only unless you installed packages yourself.
  * Read inputs from command-line arguments (sys.argv), never from input() - nothing can type into it.
  * Print progress to stdout, print problems to stderr, exit with code 0 on success and non-zero on failure.
  * Finish quickly or respect the task timeout; do not loop forever.
  * Do not simulate keyboard/mouse input, and do not hide what the script does.
"""
import sys
from datetime import datetime
from pathlib import Path

out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path.home() / "DeskPilot Reports"
out_dir.mkdir(parents=True, exist_ok=True)
report = out_dir / f"report_{datetime.now():%Y%m%d_%H%M%S}.txt"
report.write_text(f"Report generated {datetime.now():%Y-%m-%d %H:%M:%S}\\n", encoding="utf-8")
print(f"Wrote {report}")
'''

SAMPLE_PS1 = '''# DeskPilot sample PowerShell script: counts files in a folder.
# Read inputs from parameters, print results with Write-Output, exit non-zero on failure.
param([string]$Folder = "$env:USERPROFILE\\Downloads")
if (-not (Test-Path $Folder)) { Write-Error "Folder not found: $Folder"; exit 1 }
$n = (Get-ChildItem -Path $Folder -File).Count
Write-Output "$n file(s) in $Folder"
'''

SCRIPT_GUIDE = """HOW TO GET A SCRIPT THAT WORKS WITH DESKPILOT

1. Ask an AI (copy this prompt, then describe what you need at the end):
-----------------------------------------------------------------
Write a Python 3 script (standard library only) for the DeskPilot automation app.
Requirements:
- It must run unattended: no input(), no GUI windows, no prompts.
- Take any settings as command-line arguments (sys.argv) with sensible defaults.
- Print progress to stdout; print errors to stderr; exit 0 on success, non-zero on failure.
- Finish in under 60 seconds unless I say otherwise.
- Do not simulate keyboard or mouse input and do not touch other programs' windows.
- Add a short comment at the top saying what it does and what arguments it takes.
(For PowerShell: same rules, using param() and Write-Output / Write-Error, `exit 1` on failure.)
What I need the script to do: <describe it here>
-----------------------------------------------------------------

2. Save it as a .py or .ps1 file (for example in the DeskPilot Scripts folder).
3. READ it. Only approve scripts you understand.
4. Settings > Approved scripts > "Approve script..." and pick the file.
5. Tasks > New task > type "Script" > pick the file, put arguments in "Arguments" (for example:  "C:/My Reports"  ).
6. Run now, then check Execution History for the output and any error.

If you edit the file later, DeskPilot refuses to run it until you approve it again (it checks the file's SHA-256).
Python scripts need Python installed and on PATH when you use the packaged DeskPilot.exe.
"""


def scripts_dir() -> Path:
    d = data_dir() / "scripts"
    d.mkdir(parents=True, exist_ok=True)
    return d


def create_sample_scripts() -> list[Path]:
    out = []
    for name, text in (("sample_report.py", SAMPLE_PY), ("sample_count_files.ps1", SAMPLE_PS1)):
        p = scripts_dir() / name
        if not p.exists():
            p.write_text(text, encoding="utf-8")
        out.append(p)
    return out


def live_sheet_files() -> tuple[Path, Path]:
    """(blank workbook, 40-row sales CSV with a Revenue formula per row) used by the live-typing demo."""
    from automation.excel_automation import demo_sales
    d = _ex_dir()
    csvp, xlsx = d / "live_sales.csv", d / "live_blank.xlsx"
    if not csvp.exists():
        import csv
        rows = demo_sales(40, seed=11)
        with open(csvp, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(rows[0] + ["Revenue"])
            for r, row in enumerate(rows[1:], start=2):
                w.writerow(row + [f"=D{r}*E{r}"])
    if not xlsx.exists():
        import openpyxl
        openpyxl.Workbook().save(xlsx)
    return xlsx, csvp


FR_SAMPLE = [
    ("Client Project Alpha", "Income", "Services", 185000, 0),
    ("Website Maintenance", "Income", "Services", 45000, 0),
    ("Automation Setup", "Income", "Services", 92000, 0),
    ("Software Subscription", "Expense", "Software", 0, 8500),
    ("Internet", "Expense", "Utilities", 0, 5000),
    ("Office Supplies", "Expense", "Operations", 0, 6200),
    ("Mobile App Milestone", "Income", "Services", 135000, 0),
    ("Transport", "Expense", "Travel", 0, 4800),
    ("Cloud Hosting", "Expense", "Software", 0, 7200),
    ("Consulting", "Income", "Services", 78000, 0),
    ("Marketing", "Expense", "Marketing", 0, 12500),
    ("Equipment", "Expense", "Equipment", 0, 28000),
]
FR_BUDGET = [("Software", 90000), ("Utilities", 60000), ("Operations", 75000),
            ("Travel", 50000), ("Marketing", 80000), ("Equipment", 100000)]


def financial_report_blank() -> Path:
    p = _ex_dir() / "financial_report_blank.xlsx"
    if not p.exists():
        import openpyxl
        openpyxl.Workbook().save(p)
    return p


def financial_report_2026_steps(open_path: str) -> list[dict]:
    """Rebuilds the same 'Financial Report 2026' workbook (transactions, monthly analysis, budget vs
    actual, a 2027 forecast, a dashboard) ON SCREEN by typing it into your spreadsheet app, instead of
    writing the .xlsx file directly.

    Everything lives on one sheet, in separate blocks of cells, so every formula is a same-sheet
    reference: no sheet-switching or sheet-renaming keyboard shortcuts are needed, because those differ
    between spreadsheet apps and have not been verified in GridCraft. Moving between blocks uses only
    Ctrl+Home plus arrow-key presses (ordinary cell navigation, not an app-specific shortcut). You can
    split the blocks into separate tabs afterwards with ordinary cut/paste if you want that look.
    """
    from datetime import date

    def goto(col: int, row: int) -> list[dict]:
        s = [{"action": "hotkey", "keys": "ctrl+home"}]
        if col > 1:
            s.append({"action": "press", "keys": "right", "times": col - 1})
        if row > 1:
            s.append({"action": "press", "keys": "down", "times": row - 1})
        return s

    steps = [{"action": "launch", "path": open_path}, {"action": "wait", "seconds": 10},
             {"action": "note", "text": "Spreadsheet should be open with cell A1 selected"}]

    # ---- Transactions: A1, rows 1-50 (title, header, 48 data rows)
    tx_rows = [["TRANSACTION REGISTER | 2026"],
               ["Date", "Description", "Type", "Category", "Income (KES)", "Expense (KES)", "Net (KES)", "Month"]]
    for m in range(1, 13):
        chosen = FR_SAMPLE[:4] if m % 3 else FR_SAMPLE[4:8]
        for j, (desc, typ, cat, inc, exp) in enumerate(chosen):
            r = len(tx_rows) + 1
            d = date(2026, m, min(5 + j * 6, 27))
            tx_rows.append([d.isoformat(), desc, typ, cat, inc, exp, f"=E{r}-F{r}", d.strftime("%B")])
    last_tx = len(tx_rows)   # 50
    steps.append({"action": "type_table", "rows": tx_rows})

    # ---- Monthly Analysis: J1, rows 1-15 (SUMIF/COUNTIF against the Month-name column H -
    # a plain text match, so it does not depend on whether the app parsed column A as a real date)
    steps += goto(10, 1)
    monthly_rows = [["MONTHLY FINANCIAL ANALYSIS | 2026"],
                    ["Month", "Income (KES)", "Expenses (KES)", "Net Profit (KES)", "Profit Margin",
                     "Transactions", "Expense Ratio"]]
    for m in range(1, 13):
        r = len(monthly_rows) + 1
        name = date(2026, m, 1).strftime("%B")
        monthly_rows.append([name, f"=SUMIF($H$3:$H${last_tx},J{r},$E$3:$E${last_tx})",
                             f"=SUMIF($H$3:$H${last_tx},J{r},$F$3:$F${last_tx})",
                             f"=K{r}-L{r}", f"=IFERROR(M{r}/K{r},0)",
                             f"=COUNTIF($H$3:$H${last_tx},J{r})", f"=IFERROR(L{r}/K{r},0)"])
    monthly_rows.append(["ANNUAL TOTAL", "=SUM(K3:K14)", "=SUM(L3:L14)", "=SUM(M3:M14)",
                         "=IFERROR(M15/K15,0)", "=SUM(O3:O14)", "=IFERROR(L15/K15,0)"])
    steps.append({"action": "type_table", "rows": monthly_rows})

    # ---- Budget vs Actual: T1, rows 1-9
    steps += goto(20, 1)
    budget_rows = [["BUDGET VS ACTUAL | 2026"],
                   ["Category", "Annual Budget (KES)", "Actual Expense (KES)", "Variance (KES)",
                    "Variance %", "Status"]]
    for cat, amount in FR_BUDGET:
        r = len(budget_rows) + 1
        budget_rows.append([cat, amount, f"=SUMIF($D$3:$D${last_tx},T{r},$F$3:$F${last_tx})",
                            f"=U{r}-V{r}", f"=IFERROR(W{r}/U{r},0)",
                            f'=IF(W{r}>=0,"Within Budget","Over Budget")'])
    budget_rows.append(["TOTAL", "=SUM(U3:U8)", "=SUM(V3:V8)", "=SUM(W3:W8)", "=IFERROR(W9/U9,0)",
                        '=IF(W9>=0,"Within Budget","Over Budget")'])
    steps.append({"action": "type_table", "rows": budget_rows})

    # ---- Forecast 2027: A53, rows 53-63
    steps += goto(1, 53)
    forecast_rows = [["FINANCIAL FORECAST | 2027"],
                     ["Based on 2026 totals with editable growth assumptions"],
                     ["Assumption / Metric", "Value", "Notes"],
                     ["Revenue growth assumption", 0.10, "Editable assumption: 10% growth"],
                     ["Expense growth assumption", 0.06, "Editable assumption: 6% growth"],
                     ["2026 annual income", "=K15", "Linked from the Monthly Analysis total"],
                     ["2026 annual expenses", "=L15", "Linked from the Monthly Analysis total"],
                     ["2027 projected income", "=B58*(1+B56)", "Income adjusted by the growth assumption"],
                     ["2027 projected expenses", "=B59*(1+B57)", "Expenses adjusted by the growth assumption"],
                     ["2027 projected net profit", "=B60-B61", "Projected income less expenses"],
                     ["2027 projected profit margin", "=IFERROR(B62/B60,0)", "Net profit over income"]]
    steps.append({"action": "type_table", "rows": forecast_rows})

    # ---- Dashboard: J18, rows 18-31
    steps += goto(10, 18)
    dash_rows = [["FINANCIAL REPORT 2026"],
                ["Annual performance overview | Illustrative sample figures | Replace with actual data"],
                ["Metric", "Value", "Interpretation"],
                ["Total Income", "=K15", "Total recorded income for the year"],
                ["Total Expenses", "=L15", "Total recorded expenses for the year"],
                ["Net Profit", "=M15", "Income less expenses"],
                ["Profit Margin", "=N15", "Net profit as a share of income"],
                ["Expense Ratio", "=P15", "Expenses as a share of income"],
                ["Transaction Count", "=O15", "Number of registered transactions"],
                ["Average Monthly Income", "=AVERAGE(K3:K14)", "Average income per month"],
                ["Average Monthly Expenses", "=AVERAGE(L3:L14)", "Average expenses per month"],
                ["Best Revenue Month", "=INDEX(J3:J14,MATCH(MAX(K3:K14),K3:K14,0))", "Month with highest income"],
                ["Highest Expense Month", "=INDEX(J3:J14,MATCH(MAX(L3:L14),L3:L14,0))", "Month with highest expenses"],
                ["DATA NOTE", "All figures are illustrative sample data, not actual accounts."]]
    steps.append({"action": "type_table", "rows": dash_rows})

    steps += goto(1, 1)
    steps.append({"action": "wait", "seconds": 2})
    steps.append({"action": "screenshot",
                  "path": str(Path.home() / "Documents" / "DeskPilot Screenshots" / "financial_report_2026_{date}.png")})
    return steps


PRO_NAME = "Financial Report 2026 PRO"
PRO_QUICK_NAME = "Financial Report 2026 PRO (rehearsal)"
PRO_QUICK_ROWS = 60


def financial_report_pro_files(rows: int = 1200) -> tuple[Path, Path]:
    """A FRESH blank workbook (so a re-run never starts on top of the previous result) and the register CSV
    that the PRO example types. Returns (workbook, csv). The app saves the finished workbook back over the
    blank one with Ctrl+S, so the result lives at the returned workbook path."""
    from ui import financial_report_pro as pro
    import openpyxl
    quick = rows != 1200
    d = _ex_dir()
    xlsx = d / f"{PRO_QUICK_NAME if quick else PRO_NAME}.xlsx"
    csvp = d / ("financial_report_pro_quick_register.csv" if quick else "financial_report_pro_register.csv")
    openpyxl.Workbook().save(xlsx)
    pro.write_register_csv(csvp, rows)
    return xlsx, csvp


def financial_report_pro_example(rows: int = 1200) -> dict:
    """The PRO on-screen example: pacing, steps and an honest time estimate computed from them."""
    from ui import financial_report_pro as pro
    quick = rows != 1200
    d = _ex_dir()
    xlsx = d / f"{PRO_QUICK_NAME if quick else PRO_NAME}.xlsx"
    csvp = d / ("financial_report_pro_quick_register.csv" if quick else "financial_report_pro_register.csv")
    if quick:      # a rehearsal, so brisker; the full run below uses an everyday typing pace
        cfg = {"countdown_seconds": 10, "step_delay": 0.5, "move_duration": 0.8, "type_interval": 0.05,
               "cell_delay": 0.2, "row_delay": 0.2, "type_variation": 0.25}
    else:
        cfg = {"countdown_seconds": 10, "step_delay": 1.0, "move_duration": 1.0, "type_interval": 0.18,
               "cell_delay": 0.8, "row_delay": 1.2, "type_variation": 0.35}
    shot = str(Path.home() / "Documents" / "DeskPilot Screenshots" / "financial_report_pro_{date}.png")
    steps = pro.build_steps(str(xlsx), str(csvp), rows, shot_path=shot, save_every=100 if not quick else 20)
    est = pro.estimate_seconds(steps, cfg, rows)
    how = pro.format_duration(est)
    if quick:
        title = f"[On screen] LIVE: Financial Report 2026 PRO - rehearsal ({rows} rows, {how})"
        desc = (f"A rehearsal of the PRO build: the same {len(pro.build_blocks(rows).blocks)} blocks and advanced "
                f"formulas, but only {rows} register rows, so you can confirm your spreadsheet app handles it "
                f"(typing, Tab/arrow navigation, Ctrl+S) before committing hours to the full run. Estimated {how}.")
        name = PRO_QUICK_NAME
    else:
        title = f"[On screen] LIVE: Financial Report 2026 PRO - 1,200 rows + advanced formulas ({how})"
        desc = (f"The big one: types a 1,200-row transaction register, then SUMIFS/COUNTIFS/AVERAGEIFS/MAXIFS, "
                f"INDEX/MATCH, VLOOKUP/HLOOKUP, OFFSET/INDIRECT, SUMPRODUCT, statistics (VAR, STDEV, CORREL, "
                f"PERCENTILE, RANK, CONFIDENCE), regression, a 2027 forecast, NPV/IRR/PMT and a dashboard, by "
                f"keyboard into your spreadsheet app. Estimated {how} at the pacing below; raise the typing and "
                f"cell delays to stretch it. Saves with Ctrl+S as it goes.")
        name = PRO_NAME
    return dict(title=title, name=name, description=desc, config={**cfg, "steps": steps},
                ensure="financial_report_pro_quick" if quick else "financial_report_pro",
                timeout=min(2_592_000, int(est * 1.5) + 3600))


def ensure_files(kind: str) -> None:
    if kind == "scripts":
        create_sample_scripts()
    elif kind == "live_sheet":
        live_sheet_files()
    elif kind == "financial_report":
        financial_report_blank()
    elif kind == "financial_report_pro":
        financial_report_pro_files(1200)
    elif kind == "financial_report_pro_quick":
        financial_report_pro_files(PRO_QUICK_ROWS)


def _ex_dir() -> Path:
    d = data_dir() / "examples"
    d.mkdir(parents=True, exist_ok=True)
    return d


def build_examples() -> dict[str, list[dict]]:
    """A short, curated example list (about 5-7 total): mostly things that visibly operate the screen,
    since that is what demonstrates DeskPilot actually working. The one exception is simple folder tidying,
    which is genuinely useful running quietly in the background. Every other task type still works fully
    by hand (Tasks > New task), it just has no pre-built example cluttering the dropdown."""
    home = Path.home()
    docs, dl = home / "Documents", home / "Downloads"
    ex = _ex_dir()
    E = lambda title, name, desc, config, **kw: dict(title=title, name=name, description=desc, config=config, **kw)
    return {
        "file": [
            E("[Background] Tidy Downloads by file type", "Tidy Downloads",
              "Runs quietly: moves files into Images / Documents / Video / ... folders. The one background "
              "example kept in this list, because simple folder tidying genuinely doesn't need watching",
              {"operation": "organize", "source": str(dl)}),
        ],
        "script": [
            E("[Background] Python: write a report file (sample)", "Sample Python report",
              "Shows the approve-then-run workflow. Approve the sample script in Settings first",
              {"path": str(scripts_dir() / "sample_report.py"), "args": f'"{home / "DeskPilot Reports"}"'}, ensure="scripts"),
        ],
        "excel": [],
        "screen": [
            E("[On screen] Mouse glide test (watch the pointer draw a square)", "Mouse glide test",
              "Quickest way to see it work: the pointer glides around a square. Fail-safe: top-left corner stops it",
              {"countdown_seconds": 3, "step_delay": 0.4, "move_duration": 1.0,
               "steps": [{"action": "move", "x": 250, "y": 250}, {"action": "move", "x": 750, "y": 250},
                         {"action": "move", "x": 750, "y": 550}, {"action": "move", "x": 250, "y": 550},
                         {"action": "move", "x": 250, "y": 250}]}),
            E("[On screen] Calculator demo (Windows): type a calculation", "Calculator demo", "Opens Calculator and types 1234*56= slowly",
              {"countdown_seconds": 3, "step_delay": 1.0, "type_interval": 0.3,
               "steps": [{"action": "launch", "path": r"C:\Windows\System32\calc.exe"}, {"action": "wait", "seconds": 4},
                         {"action": "type", "text": "1234*56="}, {"action": "wait", "seconds": 3},
                         {"action": "screenshot", "path": str(home / "Documents" / "DeskPilot Screenshots" / "calculator_{date}.png")}]}),
            E("[On screen] Notepad demo (Windows): type a letter slowly (~2 min)", "Notepad letter demo", "Opens Notepad and types a few paragraphs like a person would",
              {"countdown_seconds": 4, "step_delay": 1.2, "type_interval": 0.12,
               "steps": [{"action": "launch", "path": r"C:\Windows\System32\notepad.exe"}, {"action": "wait", "seconds": 4},
                         {"action": "type", "text": "Weekly status - {date}\n\n"},
                         {"action": "type", "text": "Hi team,\nHere is what I finished this week with DeskPilot:\n"},
                         {"action": "type", "text": "- Backed up my documents\n- Built a workbook on screen\n- Cleaned my Downloads folder\n\n"},
                         {"action": "type", "text": "Next week I will automate the monthly report.\n\nThanks!\n"},
                         {"action": "hotkey", "keys": "ctrl+home"}, {"action": "wait", "seconds": 2}]}, timeout=900),
            E("[On screen] LIVE: build a sales sheet in your spreadsheet app (GridCraft/Excel), ~6 minutes", "Live sales sheet",
              "Opens a blank workbook in your default spreadsheet app, then types 40 rows x 6 columns (with formulas), bolds the header, adds a total",
              {"countdown_seconds": 5, "step_delay": 1.0, "type_interval": 0.1, "cell_delay": 0.4,
               "steps": [{"action": "launch", "path": str(ex / "live_blank.xlsx")}, {"action": "wait", "seconds": 10},
                         {"action": "note", "text": "Spreadsheet should be open with cell A1 selected"},
                         {"action": "type_table", "path": str(ex / "live_sales.csv")},
                         {"action": "type", "text": "TOTAL"}, {"action": "press", "keys": "tab", "times": 5},
                         {"action": "type", "text": "=SUM(F2:F41)"}, {"action": "press", "keys": "enter"},
                         {"action": "hotkey", "keys": "ctrl+home"}, {"action": "hotkey", "keys": "shift+right", "times": 5},
                         {"action": "hotkey", "keys": "ctrl+b"}, {"action": "hotkey", "keys": "ctrl+home"}, {"action": "wait", "seconds": 2},
                         {"action": "screenshot", "path": str(home / "Documents" / "DeskPilot Screenshots" / "live_sheet_{date}.png")}]},
              ensure="live_sheet", timeout=3600),
            E("[On screen] LIVE: Financial Report 2026 (full on-screen rebuild, ~15-25 min)", "Financial Report 2026",
              "The flagship complex example: types a complete multi-section workbook on screen - a 48-row "
              "transaction register, a monthly income/expense analysis, a budget-vs-actual comparison, a 2027 "
              "forecast and a dashboard summary, all formula-driven, in KES. Everything is one sheet in separate "
              "blocks (see the task's own notes for why), so no sheet-switching shortcuts are guessed at. This is "
              "the on-screen version of a 'Financial Report 2026' script generated by an AI: it types every cell "
              "and formula into your spreadsheet app instead of writing the .xlsx file in the background.",
              {"countdown_seconds": 5, "step_delay": 0.6, "type_interval": 0.05, "cell_delay": 0.25,
               "move_duration": 1.0, "steps": financial_report_2026_steps(str(_ex_dir() / "financial_report_blank.xlsx"))},
              ensure="financial_report", timeout=3600),
            financial_report_pro_example(PRO_QUICK_ROWS),
            financial_report_pro_example(1200),
        ],
        "browser": [],
        "process": [],
        "launch": [],
        "download": [],
        "textfile": [],
        "notify": [],
        "chain": [],
    }
