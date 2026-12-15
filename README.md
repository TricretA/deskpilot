# DeskPilot

A lightweight Windows desktop automation assistant: schedule file jobs, **Excel workbook automation**, approved scripts,
explicit browser workflows, app/document launching and process management, with a transparent execution history. Local-only; no account, no cloud,
no network traffic of its own.

**On mouse/keyboard automation:** DeskPilot's screen-automation task type drives a real mouse and keyboard,
because that is what operating a desktop application requires. The pointer follows a natural curved path (not a
straight line) at a pace you set. What it deliberately does **not** do: an idle "stay active" mode, or anything
aimed at defeating activity-tracking or verification software. Every step is one you wrote, it is logged, and it can be
stopped instantly from the system tray or by moving the mouse to the top-left screen corner.

## What it can automate

| Task type | Examples |
|---|---|
| **Excel workbook** | Works with **GridCraft, LibreOffice and any `.xlsx` app** (default "file" engine: edits the workbook file directly, no Excel needed; "Open afterwards" opens it in your spreadsheet app). Open/create a workbook, append log rows, import a CSV, write cells/ranges, formulas, bold/number formats, autofit, add sheets, **run macros**, **export PDF**, save/save-as. With Microsoft Excel installed it drives the real application through COM (visible window optional, formulas actually recalculate). Without Excel it edits `.xlsx/.xlsm` files directly. |
| **Screen automation** | **Visibly operates the screen**: the mouse pointer travels a natural curved path to targets and clicks, keys are really typed, hotkeys, `type_table` (types rows of cells with Tab/Enter into any spreadsheet), click-by-image, focus a window, launch apps, screenshots. Speed is yours to set (pause per step, glide time, typing delay) so you can watch it work for minutes. |
| **File automation** | move, copy, rename, organize by type, zip, duplicate report, timestamped backups, folder change monitor; "older than N days" filter |
| **Script** | approved `.py` / `.ps1` with args, working directory, timeout, captured output |
| **Browser** | Edge/Chromium via Playwright: open pages, click, fill forms, extract text, download files, limited to domains you list |
| **Launch app / open file** | open a document in its default app, or start a program (optionally wait + capture output) |
| **Download file** | fetch one URL into a folder (size-capped, never overwrites unless asked) |
| **Write / append text file** | daily logs and notes with `{date}` `{time}` placeholders |
| **Desktop reminder** | tray notification at a scheduled time |
| **Task chain** | run several existing tasks in order as one workflow |
| **Process management** | list processes and memory, end specific processes you name |

Example "monthly report" job: Excel task = import `sales.csv` at A1 -> formula `=SUM(B2:B500)` -> format header bold -> export PDF,
scheduled for the 1st of each month. All of this uses the applications' own APIs (COM, files, Playwright).
**Screen automation guardrails.** It performs exactly the steps you wrote, at configurable pacing (exact by default), and
logs each one. While it runs, the tray icon changes and its menu gets a **Stop screen automation** entry (also
a one-time tray notification at the start, naming the task); nothing is drawn over your other windows, so the
screen stays clear. Emergency stop and Cancel also work, and slamming the mouse into the **top-left screen
corner** aborts instantly (fail-safe). A countdown (default 5 s) lets you take your hands off first. It has no
idle/keep-awake mode and nothing aimed at any monitoring software.

**Examples built in:** Tasks > New task > *Example* drop-down. The list is deliberately short (about 5-7)
and weighted toward on-screen demos, because a page of background-only examples doesn't show you anything
actually happening. It's labelled **[Background]** (runs invisibly, edits the file directly) or **[On screen]**
(really operates the mouse and keyboard). Try them in order: *Mouse glide test* (seconds, confirms screen
control works at all) -> *Calculator demo* -> *Notepad letter demo* (~2 min) -> *Live sales sheet* (~6 min) ->
**Financial Report 2026** (~15-25 min): a full multi-section workbook - a transaction register, a monthly
analysis, a budget-vs-actual comparison, a 2027 forecast, a dashboard - typed on screen with real formulas,
cell by cell, into whatever app owns `.xlsx` (GridCraft included). Every other task type still works fully by
hand (Tasks > New task, no example needed); only the example *list* was trimmed, not the capability.
**Financial Report 2026 PRO** (two entries: a *rehearsal* with 60 rows, and the full build with 1,200 rows).
This is the big one: it types a 1,200-row transaction register and then about 2,000 formulas by keyboard -
SUMIFS / COUNTIFS / AVERAGEIFS / MAXIFS / MINIFS, nested IF / IFS / LOOKUP grading, INDEX/MATCH, VLOOKUP / HLOOKUP,
two-way lookups, OFFSET / INDIRECT / ADDRESS, SUMPRODUCT multi-condition filtering, DSUM / DCOUNT, top-N lists,
descriptive statistics (VAR, STDEV, SKEW, KURT, PERCENTILE, QUARTILE, RANK, CONFIDENCE), CORREL / RSQ / SLOPE /
FORECAST regression, T.TEST / F.TEST, a 2027 forecast with scenarios, NPV / IRR / PMT / IPMT / SLN / DDB, a
dashboard and a self-checking integrity block. About 16,000 typed cells, 144,000 characters. Everything is one
sheet in labelled blocks; navigation is only Ctrl+Home plus arrow keys. Ctrl+S is pressed every 100 register rows
and after each block, so a crash costs minutes, not hours.
* **How long it takes is your setting, not a fixed number.** At the example's everyday typing pace (0.18 s per
  character, 0.8 s per cell, 1.2 s per row) it runs about **12-13 hours**. Open the task and change *Delay between
  typed characters*, *Delay between table cells* and *Extra pause after each table row*: roughly 0.3 / 1.5 / 2 is
  21 h, 0.5 / 2.5 / 3 is 34 h, 0.8 / 3 / 4 is 48 h. The *Timeout* field allows up to 30 days.
* **Pace variation** (0 - 0.6, example uses 0.35 / 0.25) makes each keystroke and pause a little different, like a
  person typing. It is cosmetic and bounded; set it to 0 for exact, identical pauses.
* **Rehearse first.** Run the 60-row rehearsal (about 80 minutes) before committing hours: it types the same
  blocks and formulas and confirms your spreadsheet app handles Tab / arrow navigation and Ctrl+S the way the
  full run assumes. If a "keep this format?" box appears on Ctrl+S in your app, turn the app's prompt off first -
  while a dialog is open the keystrokes go to the dialog, not the sheet.
* **What is not in it, on purpose:** Power Query, VBA and macro solvers cannot be typed into a cell, so they are
  not here. The right-hand band uses Microsoft 365-only functions (LET, LAMBDA, REDUCE / SCAN / MAP, XLOOKUP,
  XMATCH, FILTER, UNIQUE, SORT); in an app without them those few cells show `#NAME?` and nothing else is
  affected. They sit alone so a missing function cannot break the report.
* **Verified how:** every formula is recalculated by a real LibreOffice in the test suite (all evaluate except
  the 365-only band) and the totals are compared with independently computed ones; the workbook's own 10 integrity
  checks must read ALL OK. What has *not* been verified here is GridCraft itself, which is why the rehearsal exists.
* **A run cannot be resumed from the middle**: if you stop it, start it again (it opens a fresh blank workbook)
  or finish by hand from the last saved copy in DeskPilot's `examples` folder.
Scripts: see [docs/SCRIPTS.md](docs/SCRIPTS.md) for how to get an AI to write a compatible one.
**Try the scheduler:** Scheduler > select a task > *Test: run in 1 minute*.

**Finding coordinates:** Tasks > *Mouse position...* shows live pointer x,y (same coordinate space the automation uses).
For buttons whose position changes, save a small PNG of the button and use the `click_image` step.
Screen steps: `launch, wait, focus_window, move, click, double_click, right_click, click_image, type, type_table, press, hotkey, scroll, screenshot, note`.
Timing fields (all editable in the task form): *Pause after each step*, *Mouse glide time*, *Delay between typed characters*, *Delay between table cells*, *Extra pause after each table row*, *Pace variation*. A `type_table` step can also set `save_every` (press Ctrl+S every N rows).
Typing supports plain keyboard characters (ASCII).

**`type_table` and cell navigation:** moving to the next row never relies on a bare Enter returning the
cursor to the row's starting column - that is a specific Excel behaviour not every spreadsheet app
replicates, and without it each row drifts one column further right than the last (a diagonal pattern).
Instead it presses Left enough times to get back to the first column, then Down once: this only assumes
ordinary arrow-key cell navigation, which is standard in effectively every spreadsheet grid.

## Run (development)

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows   (Linux/macOS: source .venv/bin/activate)
pip install -r requirements.txt
python main.py                  # add --minimized to start in the tray
```
Optional browser tasks: `pip install -r requirements-browser.txt && playwright install chromium`.

## Test

```bash
pip install -r requirements-dev.txt
python -m pytest -q -rs         # ~180 tests: core, Excel, real Chromium, GUI + tray (offscreen Qt)
xvfb-run -a python tools/screen_e2e.py        # (Linux) REAL mouse+keyboard test in a real window; Windows: drop xvfb-run
xvfb-run -a python tools/spreadsheet_e2e.py   # REAL test of the type_table cell navigation against a grid widget
python main.py --self-test      # end-to-end check of the app/exe; prints PASS/FAIL per subsystem
```

## Quick manual test (5 minutes)

1. **Tasks > New task**: type *File automation*, operation *copy*, pick a source and destination, Save.
2. Select it, **Run now**. Open **Execution History**: a `success` row appears; click it for the output.
3. **Scheduler > Edit schedule…**: choose *Daily*; the dialog previews the next run. Check the Dashboard "Next scheduled task".
4. **Settings > Approve script…**: approve a `.py` file, create a *Script* task for it, run it. Output and errors are captured.
   Edit the script afterwards and run again: it is refused until you re-approve it (hash check).
5. Start a long script (`time.sleep(60)`) and press **Cancel run**, or **Emergency stop** (top right): status becomes
   `cancelled`, and no new job starts until you press **Resume**.
6. Kill the app mid-run, restart: the run is shown as `interrupted`.

## Architecture

```
main.py              entry point (single-instance lock, --minimized, --self-test)
app/                 pure-Python core (no Qt): database, scheduler, execution_engine, task_manager,
                     security, configuration, logging_manager, system_monitor, startup, application
automation/          handlers: file_operations, script_execution, browser_automation, process_management
models/              pydantic models: task (+ per-type config validation), schedule, execution, settings
ui/                  PySide6: main_window, dashboard, tasks_page, scheduler_page, history_page,
                     settings_page, bridge (thread-safe signals), components/, styles/
tests/               pytest suite
```
* Workers run in a small thread pool; the UI only receives Qt signals, so it never blocks.
* Schedules are stored in SQLite and re-registered on every start (APScheduler in-memory, local timezone).
* Data: `%APPDATA%\DeskPilot` (`deskpilot.db`, `settings.json`, `logs\`). Override with `DESKPILOT_HOME`.

## Behaviour you should know about

* **Authorization model.** Move / rename / organize / overwrite, ending processes and form filling are "destructive".
  Manual runs always ask for confirmation. Scheduled runs only happen if you ticked *Authorize scheduled changes* on the task.
* **Scripts** must be approved in Settings (path + SHA-256). A modified script is refused until re-approved.
  PowerShell runs with `-ExecutionPolicy Bypass` for that single process only (approved scripts only).
* **File moves never overwrite**; on a name clash the new file gets a ` (1)` suffix. *Duplicates* is report-only.
  *Monitor* compares a snapshot of the folder each time the task runs (no background watcher, so zero idle cost).
* **Missed schedules** (app closed at the due time) are skipped, not replayed. One-time schedules in the past do not run.
* **Interval schedules** without a start date count from application start.
* **Browser tasks** are limited to the allowed domains you list; password fields and CAPTCHAs are not supported.
* Emergency stop = pause (persisted across restarts) + cancel running tasks. Resume from the header or Settings.
* Task output is truncated to 20 KB per run; history is pruned by *History retention*.
* **Settings > Danger zone > Reset DeskPilot** deletes every task, schedule and execution history, clears the logs,
  removes generated example files, and restores default settings (type `RESET` to confirm). Scripts you approved
  are kept on disk, just unapproved. Use it to start completely fresh.

## Verifying on Windows (what is and is not proven)

GitHub Actions (`.github/workflows/windows.yml`) runs on a real `windows-latest` machine: the full test suite
(including real Microsoft Edge automation, PowerShell scripts and the "Start with Windows" registry key), the
PyInstaller build, and `DeskPilot.exe --self-test`. The built folder is uploaded as the `DeskPilot-windows` artifact.

CI machines have no Microsoft Excel, so the **real-Excel COM path** is only verified on your computer. After installing, run:

```bash
python -m pytest tests/test_windows_only.py -v -rs
```
`test_real_microsoft_excel_end_to_end` must show PASSED (it recalculates formulas in real Excel and exports a PDF).
If it shows SKIPPED, Excel was not detected.

Notes: `.py` scripts need a Python on PATH when running the packaged exe. Excel tasks run a private, hidden Excel
instance (never your open Excel windows) unless you tick "Show Excel window".

## Build the Windows executable

On Windows with Python 3.12+: run `build_windows.bat`. It installs dependencies, runs the tests, builds
`dist\DeskPilot\DeskPilot.exe` with PyInstaller (`deskpilot.spec`) and verifies it with `--self-test`.
"Start with Windows" writes `HKCU\...\Run` (no admin rights).
