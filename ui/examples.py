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
            E("Sales report from a CSV (works with GridCraft)", "Sales report", "Imports a CSV, adds totals, formats, saves .xlsx",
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
            E("Add a row to a daily log workbook", "Daily log row", "Appends date + note on every run ({date} is filled in)",
              {"workbook": str(ex / "daily_log.xlsx"), "create_if_missing": True, "backend": "file",
               "steps": [{"action": "append_row", "values": [["{date} {time}", "Automated check ran", 1]]}]}),
            E("Open a workbook in your spreadsheet app", "Open sales report", "Saves nothing, just opens the file in its default app (GridCraft)",
              {"workbook": str(ex / "sales_report.xlsx"), "backend": "file", "save_on_finish": False, "open_after": True, "steps": []}),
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
