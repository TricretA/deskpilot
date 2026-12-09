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

SAMPLE_CSV = "item,qty,price\nPens,10,1.5\nNotebooks,4,3.25\nStaplers,2,8\n"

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


def live_big_files() -> tuple[Path, Path]:
    """(blank workbook, 60-row sales CSV with Revenue formulas) for the long on-screen analytics demo."""
    from automation.excel_automation import demo_sales
    d = _ex_dir()
    csvp, xlsx = d / "live_sales_60.csv", d / "live_blank_big.xlsx"
    if not csvp.exists():
        import csv
        rows = demo_sales(60, seed=21)
        with open(csvp, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(rows[0] + ["Revenue"])
            for r, row in enumerate(rows[1:], start=2):
                w.writerow(row + [f"=D{r}*E{r}"])
    if not xlsx.exists():
        import openpyxl
        openpyxl.Workbook().save(xlsx)
    return xlsx, csvp


def ensure_files(kind: str) -> None:
    if kind == "scripts":
        create_sample_scripts()
    elif kind == "live_sheet":
        live_sheet_files()
    elif kind == "live_big":
        live_big_files()


def _ex_dir() -> Path:
    d = data_dir() / "examples"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _sample_csv() -> Path:
    p = _ex_dir() / "sample_sales.csv"
    if not p.exists():
        p.write_text(SAMPLE_CSV, encoding="utf-8")
    return p


def build_examples() -> dict[str, list[dict]]:
    """Examples per task type. Built on demand so paths match this user's folders."""
    home = Path.home()
    docs, dl = home / "Documents", home / "Downloads"
    ex = _ex_dir()
    E = lambda title, name, desc, config, **kw: dict(title=title, name=name, description=desc, config=config, **kw)
    return {
        "file": [
            E("Back up Documents (timestamped copy)", "Back up Documents", "Copies Documents into a new dated folder",
              {"operation": "backup", "source": str(docs), "destination": str(home / "DeskPilot Backups")}, timeout=3600),
            E("Zip a folder", "Zip Documents", "Compresses Documents into one dated .zip",
              {"operation": "zip", "source": str(docs), "destination": str(home / "DeskPilot Backups")}, timeout=3600),
            E("Tidy Downloads by file type", "Tidy Downloads", "Moves files into Images / Documents / Video / ... folders",
              {"operation": "organize", "source": str(dl)}),
            E("Archive downloads older than 60 days", "Archive old downloads", "Moves old files into Downloads/Archive",
              {"operation": "move", "source": str(dl), "destination": str(dl / "Archive"), "older_than_days": 60}),
            E("Rename files: IMG_ -> Photo_", "Rename photos", "Replaces text in file names",
              {"operation": "rename", "source": str(home / "Pictures"), "pattern": "*.jpg", "rename_find": "IMG_", "rename_replace": "Photo_"}),
            E("Find duplicate files (report only)", "Find duplicates", "Lists identical files; deletes nothing",
              {"operation": "duplicates", "source": str(home / "Pictures"), "recursive": True}),
            E("Watch a folder for changes", "Watch Documents", "Reports files added/changed/removed since the last run",
              {"operation": "monitor", "source": str(docs), "recursive": True}),
        ],
        "script": [
            E("Python: write a report file (sample)", "Sample Python report", "Approve the sample script in Settings first",
              {"path": str(scripts_dir() / "sample_report.py"), "args": f'"{home / "DeskPilot Reports"}"'}, ensure="scripts"),
            E("PowerShell: count files in a folder (sample)", "Sample PowerShell count", "Approve the sample script in Settings first",
              {"path": str(scripts_dir() / "sample_count_files.ps1"), "args": f'-Folder "{dl}"'}, ensure="scripts"),
        ],
        "excel": [
            E("[Background, instant] Sales report from a CSV (works with GridCraft)", "Sales report", "NOT on screen: writes the file directly, nothing moves. Imports a CSV, adds totals, formats, saves .xlsx",
              {"workbook": str(ex / "sales_report.xlsx"), "create_if_missing": True, "backend": "file", "save_on_finish": True, "open_after": False,
               "steps": [{"action": "import_csv", "cell": "A1", "path": str(_sample_csv())},
                         {"action": "set_cell", "cell": "D1", "value": "total"},
                         {"action": "formula", "cell": "D2", "value": "=B2*C2"},
                         {"action": "formula", "cell": "D3", "value": "=B3*C3"},
                         {"action": "formula", "cell": "D4", "value": "=B4*C4"},
                         {"action": "set_cell", "cell": "A6", "value": "Grand total"},
                         {"action": "formula", "cell": "D6", "value": "=SUM(D2:D4)"},
                         {"action": "format", "cell": "A1:D1", "bold": True},
                         {"action": "format", "cell": "D2:D6", "number_format": "0.00"},
                         {"action": "autofit"}]}),
            E("[Background, instant] COMPLEX sales analytics workbook (data, formulas, charts, formatting)", "Sales analytics workbook (background)",
              "NOT on screen: writes the file directly, nothing moves. For on-screen work use the [On screen] examples. 120 generated sales rows, revenue formulas, styled header, frozen panes, conditional highlighting, regional + product summary sheets with a bar chart and a pie chart",
              {"workbook": str(ex / "sales_analytics.xlsx"), "create_if_missing": True, "backend": "file", "open_after": False,
               "steps": [{"action": "rename_sheet", "value": "Data"},
                         {"action": "generate_data", "cell": "A1", "kind": "sales", "count": 120, "seed": 7},
                         {"action": "set_cell", "cell": "F1", "value": "Revenue"},
                         {"action": "formula_fill", "cell": "F2", "count": 120, "value": "=D{r}*E{r}"},
                         {"action": "format", "cell": "A1:F1", "bold": True, "fill": "1F4E78", "font_color": "FFFFFF", "align": "center", "border": True},
                         {"action": "format", "cell": "E2:F121", "number_format": "#,##0.00"},
                         {"action": "freeze", "cell": "A2"},
                         {"action": "conditional_format", "cell": "F2:F121", "threshold": 500, "fill": "C6EFCE"},
                         {"action": "autofit"},
                         {"action": "add_sheet", "sheet": "Summary"},
                         {"action": "set_range", "sheet": "Summary", "cell": "A1", "values": [
                             ["Region", "Revenue", "Avg order"],
                             ["North", "=SUMIF(Data!B2:B121,A2,Data!F2:F121)", "=AVERAGEIF(Data!B2:B121,A2,Data!F2:F121)"],
                             ["South", "=SUMIF(Data!B2:B121,A3,Data!F2:F121)", "=AVERAGEIF(Data!B2:B121,A3,Data!F2:F121)"],
                             ["East", "=SUMIF(Data!B2:B121,A4,Data!F2:F121)", "=AVERAGEIF(Data!B2:B121,A4,Data!F2:F121)"],
                             ["West", "=SUMIF(Data!B2:B121,A5,Data!F2:F121)", "=AVERAGEIF(Data!B2:B121,A5,Data!F2:F121)"],
                             ["TOTAL", "=SUM(B2:B5)", "=AVERAGE(Data!F2:F121)"]]},
                         {"action": "set_range", "sheet": "Summary", "cell": "A9", "values": [
                             ["Product", "Units"],
                             ["Pens", "=SUMIF(Data!C2:C121,A10,Data!D2:D121)"], ["Notebooks", "=SUMIF(Data!C2:C121,A11,Data!D2:D121)"],
                             ["Staplers", "=SUMIF(Data!C2:C121,A12,Data!D2:D121)"], ["Markers", "=SUMIF(Data!C2:C121,A13,Data!D2:D121)"],
                             ["Folders", "=SUMIF(Data!C2:C121,A14,Data!D2:D121)"], ["Lamps", "=SUMIF(Data!C2:C121,A15,Data!D2:D121)"]]},
                         {"action": "format", "sheet": "Summary", "cell": "A1:C1", "bold": True, "fill": "1F4E78", "font_color": "FFFFFF"},
                         {"action": "format", "sheet": "Summary", "cell": "A9:B9", "bold": True, "fill": "1F4E78", "font_color": "FFFFFF"},
                         {"action": "format", "sheet": "Summary", "cell": "A6:C6", "bold": True, "fill": "DDEBF7"},
                         {"action": "format", "sheet": "Summary", "cell": "B2:C6", "number_format": "#,##0.00"},
                         {"action": "chart", "sheet": "Summary", "kind": "bar", "data_range": "B1:B5", "cats_range": "A2:A5", "cell": "E2", "title": "Revenue by region"},
                         {"action": "chart", "sheet": "Summary", "kind": "pie", "data_range": "B9:B15", "cats_range": "A10:A15", "cell": "E22", "title": "Units by product"},
                         {"action": "autofit", "sheet": "Summary"}]}),
            E("[Background, instant] Add a row to a daily log workbook", "Daily log row", "Appends date + note on every run ({date} is filled in)",
              {"workbook": str(ex / "daily_log.xlsx"), "create_if_missing": True, "backend": "file",
               "steps": [{"action": "append_row", "values": [["{date} {time}", "Automated check ran", 1]]}]}),
            E("[Background] Open a workbook in your spreadsheet app", "Open sales report", "Saves nothing, just opens the file in its default app (GridCraft)",
              {"workbook": str(ex / "sales_report.xlsx"), "backend": "file", "save_on_finish": False, "open_after": True, "steps": []}),
        ],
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
                         {"action": "type", "text": "- Backed up my documents\n- Built the sales analytics workbook\n- Cleaned my Downloads folder\n\n"},
                         {"action": "type", "text": "Next week I will automate the monthly report.\n\nThanks!\n"},
                         {"action": "hotkey", "keys": "ctrl+home"}, {"action": "wait", "seconds": 2}]}, timeout=900),
            E("[On screen] LIVE: build a sales sheet in your spreadsheet app (GridCraft/Excel), ~6 minutes", "Live sales sheet",
              "Opens a blank workbook in your default spreadsheet app, then types 40 rows x 6 columns (with formulas), bolds the header, adds a total. Works with any app that behaves like Excel (Tab = next cell, Enter = next row)",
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
            E("[On screen] LIVE COMPLEX: sales analytics typed into your spreadsheet app, ~9 minutes", "Live sales analytics",
              "Opens a blank workbook in your default spreadsheet app and builds it on screen: 60 data rows with revenue formulas, a TOTAL row, a regional summary block (SUMIF / AVERAGEIF), bold headers. Charts and fills need your app's own menus: add click_image steps with screenshots of its buttons. Shortcuts assume Excel-like behaviour",
              {"countdown_seconds": 5, "step_delay": 1.0, "type_interval": 0.1, "cell_delay": 0.4, "move_duration": 1.2,
               "steps": [{"action": "launch", "path": str(ex / "live_blank_big.xlsx")}, {"action": "wait", "seconds": 10},
                         {"action": "note", "text": "Spreadsheet should be open with cell A1 selected"},
                         {"action": "type_table", "path": str(ex / "live_sales_60.csv")},
                         {"action": "type", "text": "TOTAL"}, {"action": "press", "keys": "tab", "times": 5},
                         {"action": "type", "text": "=SUM(F2:F61)"}, {"action": "press", "keys": "enter"},
                         {"action": "hotkey", "keys": "ctrl+home"}, {"action": "press", "keys": "right", "times": 7},
                         {"action": "type_table", "rows": [
                             ["Region", "Revenue", "Avg order"],
                             ["North", "=SUMIF($B$2:$B$61,H2,$F$2:$F$61)", "=AVERAGEIF($B$2:$B$61,H2,$F$2:$F$61)"],
                             ["South", "=SUMIF($B$2:$B$61,H3,$F$2:$F$61)", "=AVERAGEIF($B$2:$B$61,H3,$F$2:$F$61)"],
                             ["East", "=SUMIF($B$2:$B$61,H4,$F$2:$F$61)", "=AVERAGEIF($B$2:$B$61,H4,$F$2:$F$61)"],
                             ["West", "=SUMIF($B$2:$B$61,H5,$F$2:$F$61)", "=AVERAGEIF($B$2:$B$61,H5,$F$2:$F$61)"],
                             ["ALL", "=SUM(I2:I5)", "=AVERAGE(F2:F61)"]]},
                         {"action": "hotkey", "keys": "ctrl+home"}, {"action": "hotkey", "keys": "shift+right", "times": 5},
                         {"action": "hotkey", "keys": "ctrl+b"},
                         {"action": "hotkey", "keys": "ctrl+home"}, {"action": "press", "keys": "right", "times": 7},
                         {"action": "hotkey", "keys": "shift+right", "times": 2}, {"action": "hotkey", "keys": "ctrl+b"},
                         {"action": "hotkey", "keys": "ctrl+home"}, {"action": "wait", "seconds": 2},
                         {"action": "screenshot", "path": str(home / "Documents" / "DeskPilot Screenshots" / "live_analytics_{date}.png")}]},
              ensure="live_big", timeout=3600),
        ],
        "browser": [
            E("Read a page headline", "Read headline", "Opens a page and reports the main heading",
              {"allowed_domains": ["example.com"], "start_url": "https://example.com",
               "steps": [{"action": "extract", "selector": "h1"}]}),
            E("Download a file from a page (click a link)", "Download from page", "Edit the domain, URL and selector for your site",
              {"allowed_domains": ["example.com"], "start_url": "https://example.com/downloads",
               "steps": [{"action": "download", "selector": "a.download"}], "download_dir": str(dl)}),
        ],
        "process": [
            E("List the 25 biggest memory users", "Top processes", "Reports PID, memory and name", {"action": "list"}),
            E("End a program by name (example: notepad.exe)", "Close Notepad", "Ends every process with this exact name",
              {"action": "terminate", "name": "notepad.exe"}),
        ],
        "launch": [
            E("Open your Downloads folder", "Open Downloads", "Opens the folder in File Explorer",
              {"mode": "document", "path": str(dl)}),
            E("Start a program and wait", "Run program", "Edit the path to the program you want",
              {"mode": "program", "path": r"C:\Windows\System32\notepad.exe", "wait": False}),
        ],
        "download": [
            E("Download a file into Downloads", "Download file", "Edit the URL; existing files are never overwritten",
              {"url": "https://example.com/file.pdf", "destination": str(dl)}),
        ],
        "textfile": [
            E("Append a timestamp to a work log", "Work log", "Adds one line per run",
              {"path": str(home / "Documents" / "work_log.txt"), "text": "{datetime} - automation ran", "mode": "append"}),
        ],
        "notify": [
            E("Reminder: stretch break", "Stretch reminder", "Shows a desktop notification (pair it with a schedule)",
              {"title": "DeskPilot reminder", "message": "Time to stand up and stretch."}),
        ],
        "chain": [
            E("Report pipeline: back up, then build report, then remind", "Morning pipeline",
              "Runs existing tasks in order. Create tasks with these names first (use their examples)",
              {"tasks": ["Back up Documents", "Sales report", "Stretch reminder"], "stop_on_failure": True}),
        ],
    }
