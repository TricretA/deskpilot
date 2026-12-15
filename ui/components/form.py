"""Declarative per-task-type config form (so each task type needs only a field list)."""
from __future__ import annotations

import json
from dataclasses import dataclass, field

from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QLabel, QLineEdit, QPlainTextEdit,
                               QSpinBox, QWidget)

from ui.components.widgets import PathEdit


@dataclass
class F:
    key: str
    label: str
    kind: str = "text"          # text | path_dir | path_file | path_any | combo | bool | int | csv | json
    choices: list[str] = field(default_factory=list)
    default: object = ""
    when: tuple[str, set] | None = None   # (other_key, values) -> only shown for those values
    hint: str = ""
    none_if_zero: bool = False


FIELDS: dict[str, list[F]] = {
    "file": [
        F("operation", "Operation", "combo", ["move", "copy", "rename", "organize", "duplicates", "backup", "monitor", "zip"], "copy",
          hint="move/rename/organize change files and need authorization for scheduled runs."),
        F("source", "Source", "path_any", hint="Folder (or single file for move/copy)"),
        F("destination", "Destination folder", "path_dir",
          when=("operation", {"move", "copy", "backup", "organize", "zip"}), hint="organize: optional, defaults to the source folder"),
        F("pattern", "File pattern", "text", default="*", hint="e.g. *.pdf"),
        F("recursive", "Include subfolders", "bool", default=False),
        F("older_than_days", "Only files older than (days)", "int", default=0, hint="0 = any age"),
        F("rename_find", "Find text", "text", when=("operation", {"rename"})),
        F("rename_replace", "Replace with", "text", when=("operation", {"rename"})),
        F("overwrite", "Overwrite existing files", "bool", default=False, when=("operation", {"move", "copy"})),
    ],
    "script": [
        F("path", "Script (.py / .ps1)", "path_file", hint="Must be approved in Settings first"),
        F("args", "Arguments", "text"),
        F("cwd", "Working directory", "path_dir", hint="Defaults to the script's folder"),
    ],
    "browser": [
        F("allowed_domains", "Allowed domains", "csv", default=[], hint="Comma separated, e.g. example.com"),
        F("start_url", "Start URL", "text"),
        F("steps", "Steps (JSON)", "json", default=[],
          hint='[{"action":"goto","url":"https://example.com"},{"action":"extract","selector":"h1"}]'),
        F("download_dir", "Download folder", "path_dir"),
        F("headless", "Run headless (no visible window)", "bool", default=True),
        F("browser", "Browser", "combo", ["auto", "chromium", "msedge", "chrome"], "auto",
          hint="auto = Microsoft Edge on Windows (nothing to download)"),
        F("executable_path", "Browser executable (optional)", "path_file"),
    ],
    "excel": [
        F("workbook", "Workbook (.xlsx/.xlsm/.xls)", "path_file"),
        F("create_if_missing", "Create workbook if missing", "bool", default=False),
        F("backend", "Engine", "combo", ["file", "excel", "auto"], "file",
          hint="file = edit the .xlsx directly (GridCraft, LibreOffice, any app; recommended). excel = drive real Microsoft Excel (macros, PDF). auto = try Excel, fall back to file"),
        F("visible", "Show Excel window while working", "bool", default=False),
        F("save_on_finish", "Save workbook at the end", "bool", default=True),
        F("open_after", "Open the workbook afterwards (in GridCraft / Excel / ...)", "bool", default=False),
        F("steps", "Steps (JSON)", "json", default=[],
          hint='[{"action":"import_csv","cell":"A1","path":"C:/data/sales.csv"},{"action":"formula","cell":"D2","value":"=SUM(B2:C2)"},{"action":"export_pdf","path":"C:/out/report.pdf"}]'),
    ],
    "download": [
        F("url", "URL", "text", hint="https://..."),
        F("destination", "Save into folder", "path_dir"),
        F("filename", "File name (optional)", "text", hint="default: taken from the URL"),
        F("overwrite", "Overwrite if it exists", "bool", default=False),
        F("max_mb", "Maximum size (MB)", "int", default=500),
    ],
    "textfile": [
        F("path", "Text file", "path_file", hint="Created if missing"),
        F("text", "Text to write", "text", hint="{date} {time} {datetime} are filled in"),
        F("mode", "Mode", "combo", ["append", "overwrite"], "append"),
    ],
    "notify": [
        F("title", "Title", "text", default="DeskPilot"),
        F("message", "Message", "text"),
    ],
    "chain": [
        F("tasks", "Task names (in order)", "csv", default=[], hint="Existing task names, comma separated"),
        F("stop_on_failure", "Stop if a step fails", "bool", default=True),
    ],
    "screen": [
        F("countdown_seconds", "Countdown before starting (s)", "int", default=5, hint="Time to take your hands off the mouse/keyboard"),
        F("step_delay", "Pause after each step (s)", "float", default=0.8, hint="Higher = slower and easier to watch"),
        F("move_duration", "Mouse glide time (s)", "float", default=0.7, hint="How long the pointer takes to travel to a target"),
        F("type_interval", "Delay between typed characters (s)", "float", default=0.08),
        F("cell_delay", "Delay between table cells (s)", "float", default=0.35),
        F("row_delay", "Extra pause after each table row (s)", "float", default=0.0, hint="type_table only"),
        F("type_variation", "Pace variation (0 = exact, 0.3 = +/-30%)", "float", default=0.0,
          hint="Makes typing and pauses a little uneven so it looks like a person, not a metronome. Max 0.6"),
        F("steps", "Steps (JSON)", "json", default=[],
          hint='[{"action":"launch","path":"C:/Windows/System32/notepad.exe"},{"action":"wait","seconds":3},{"action":"type","text":"Hello"},{"action":"hotkey","keys":"ctrl+s"}]'),
    ],
    "launch": [
        F("mode", "Mode", "combo", ["document", "program"], "document",
          hint="document = open with its default app (e.g. a PDF); program = start an .exe"),
        F("path", "File or program", "path_file"),
        F("args", "Arguments", "text", when=("mode", {"program"})),
        F("cwd", "Working directory", "path_dir", when=("mode", {"program"})),
        F("wait", "Wait for it to finish and capture output", "bool", default=False, when=("mode", {"program"})),
    ],
    "process": [
        F("action", "Action", "combo", ["list", "terminate"], "list"),
        F("pid", "PID", "int", default=0, when=("action", {"terminate"}), hint="0 = use name instead", none_if_zero=True),
        F("name", "Exact process name", "text", when=("action", {"terminate"})),
        F("force", "Force kill", "bool", default=False, when=("action", {"terminate"})),
    ],
}


class ConfigForm(QWidget):
    def __init__(self, task_type: str):
        super().__init__()
        self.fields = FIELDS[task_type]
        self.form = QFormLayout(self)
        self.form.setContentsMargins(0, 0, 0, 0)
        self.widgets: dict[str, QWidget] = {}
        for f in self.fields:
            w = self._make(f)
            self.widgets[f.key] = w
            if f.hint:
                w.setToolTip(f.hint)
            self.form.addRow(f.label, w)
        for f in self.fields:
            if f.kind == "combo":
                self.widgets[f.key].currentTextChanged.connect(self._update_visibility)
        self.set_values({})

    def _make(self, f: F) -> QWidget:
        if f.kind.startswith("path_"):
            return PathEdit(f.kind[5:])
        if f.kind == "combo":
            w = QComboBox(); w.addItems(f.choices); return w
        if f.kind == "bool":
            return QCheckBox()
        if f.kind == "int":
            w = QSpinBox(); w.setRange(0, 4_000_000); return w
        if f.kind == "float":
            w = QDoubleSpinBox(); w.setRange(0, 3600); w.setDecimals(2); w.setSingleStep(0.1); return w
        if f.kind == "json":
            w = QPlainTextEdit(); w.setFixedHeight(110)
            w.setPlaceholderText(f.hint); return w
        w = QLineEdit()
        if f.hint:
            w.setPlaceholderText(f.hint)
        return w

    def _update_visibility(self, *_):
        for f in self.fields:
            if f.when:
                other = self.widgets[f.when[0]]
                self.form.setRowVisible(self.widgets[f.key], other.currentText() in f.when[1])

    def set_values(self, cfg: dict) -> None:
        for f in self.fields:
            v = cfg.get(f.key, f.default)
            w = self.widgets[f.key]
            if f.kind.startswith("path_"): w.setText(str(v or ""))
            elif f.kind == "combo": w.setCurrentText(str(v))
            elif f.kind == "bool": w.setChecked(bool(v))
            elif f.kind == "int": w.setValue(int(v or 0))
            elif f.kind == "float": w.setValue(float(v or 0))
            elif f.kind == "csv": w.setText(", ".join(v))
            elif f.kind == "json": w.setPlainText(json.dumps(v, indent=2) if v else "")
            else: w.setText(str(v or ""))
        self._update_visibility()

    def values(self) -> dict:
        out = {}
        for f in self.fields:
            w = self.widgets[f.key]
            if f.kind.startswith("path_"): v = w.text()
            elif f.kind == "combo": v = w.currentText()
            elif f.kind == "bool": v = w.isChecked()
            elif f.kind == "float": v = w.value()
            elif f.kind == "int": v = (w.value() or None) if f.none_if_zero else w.value()
            elif f.kind == "csv": v = [x.strip() for x in w.text().split(",") if x.strip()]
            elif f.kind == "json":
                txt = w.toPlainText().strip()
                try:
                    v = json.loads(txt) if txt else []
                except ValueError as e:
                    raise ValueError(f"{f.label}: invalid JSON ({e})") from None
            else: v = w.text()
            out[f.key] = v
        return out
