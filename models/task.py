"""Task model and per-type configuration validation."""
from __future__ import annotations

import re
import shlex
from pathlib import PurePath
from typing import Literal
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

TaskType = Literal["file", "script", "browser", "process", "excel", "launch", "download", "textfile", "notify", "chain", "screen"]
TYPE_LABELS = {
    "file": "File automation",
    "script": "Script",
    "browser": "Browser",
    "process": "Process management",
    "excel": "Excel workbook",
    "launch": "Launch app / open file",
    "download": "Download file (URL)",
    "textfile": "Write / append text file",
    "notify": "Desktop reminder",
    "chain": "Task chain (run several tasks)",
    "screen": "Screen automation (mouse + keyboard)",
}


class FileConfig(BaseModel):
    operation: Literal["move", "copy", "rename", "organize", "duplicates", "backup", "monitor", "zip"]
    source: str
    destination: str = ""
    pattern: str = "*"
    recursive: bool = False
    rename_find: str = ""
    rename_replace: str = ""
    overwrite: bool = False
    older_than_days: int = Field(0, ge=0, le=36500)   # 0 = any age

    @model_validator(mode="after")
    def _check(self) -> "FileConfig":
        if not self.source.strip():
            raise ValueError("source folder/file is required")
        if self.operation in ("move", "copy", "backup", "zip") and not self.destination.strip():
            raise ValueError(f"'{self.operation}' needs a destination folder")
        if self.operation == "rename" and not self.rename_find:
            raise ValueError("'rename' needs the text to find")
        return self


class ScriptConfig(BaseModel):
    path: str
    args: str = ""
    cwd: str = ""

    @field_validator("path")
    @classmethod
    def _path(cls, v: str) -> str:
        if PurePath(v).suffix.lower() not in (".py", ".ps1"):
            raise ValueError("only .py and .ps1 scripts are supported")
        return v

    @field_validator("args")
    @classmethod
    def _args(cls, v: str) -> str:
        try:
            shlex.split(v, posix=False)
        except ValueError as e:
            raise ValueError(f"invalid arguments: {e}") from None
        return v


class BrowserStep(BaseModel):
    action: Literal["goto", "click", "fill", "download", "extract"]
    selector: str = ""
    value: str = ""
    url: str = ""

    @model_validator(mode="after")
    def _check(self) -> "BrowserStep":
        a = self.action
        if a == "goto" and not self.url:
            raise ValueError("'goto' needs a url")
        if a in ("click", "fill", "extract") and not self.selector:
            raise ValueError(f"'{a}' needs a selector")
        if a == "download" and not (self.url or self.selector):
            raise ValueError("'download' needs a url or a selector to click")
        if a == "fill":
            if "password" in self.selector.lower():
                raise ValueError("DeskPilot does not fill password fields (no credential handling)")
        return self


class BrowserConfig(BaseModel):
    start_url: str = ""
    allowed_domains: list[str]
    steps: list[BrowserStep] = Field(default_factory=list)
    download_dir: str = ""
    headless: bool = True
    browser: Literal["auto", "chromium", "msedge", "chrome"] = "auto"  # auto: Edge on Windows
    executable_path: str = ""

    @field_validator("allowed_domains")
    @classmethod
    def _domains(cls, v: list[str]) -> list[str]:
        v = [d.strip().lower() for d in v if d.strip()]
        if not v:
            raise ValueError("list at least one allowed domain")
        return v

    @model_validator(mode="after")
    def _check(self) -> "BrowserConfig":
        for u in [self.start_url, *[s.url for s in self.steps]]:
            if u and not self.url_allowed(u):
                raise ValueError(f"URL not on an allowed domain (http/https only): {u}")
        return self

    def url_allowed(self, url: str) -> bool:
        p = urlparse(url)
        host = (p.hostname or "").lower()
        return p.scheme in ("http", "https") and any(
            host == d or host.endswith("." + d) for d in self.allowed_domains
        )


class ProcessConfig(BaseModel):
    action: Literal["list", "terminate"] = "list"
    pid: int | None = Field(None, ge=1)
    name: str = ""
    force: bool = False

    @model_validator(mode="after")
    def _check(self) -> "ProcessConfig":
        if self.action == "terminate" and not (self.pid or self.name.strip()):
            raise ValueError("'terminate' needs a PID or an exact process name")
        return self


class ExcelStep(BaseModel):
    action: Literal["set_cell", "set_range", "formula", "import_csv", "read_range", "add_sheet",
                    "format", "autofit", "run_macro", "save_as", "export_pdf", "append_row",
                    "rename_sheet", "generate_data", "formula_fill", "chart", "conditional_format", "freeze", "set_width"]
    sheet: str = ""
    cell: str = ""                 # A1, or a range such as A1:C3 (read_range / format)
    value: str | int | float | bool | None = None
    values: list[list[str | int | float | bool | None]] = Field(default_factory=list)
    path: str = ""                 # csv to import / file to save to
    macro: str = ""
    bold: bool | None = None
    number_format: str = ""
    fill: str = ""                  # hex colour, e.g. 1F4E78
    font_color: str = ""
    font_size: int | None = Field(None, ge=6, le=72)
    align: Literal["", "left", "center", "right"] = ""
    border: bool | None = None
    wrap: bool | None = None
    merge: bool | None = None
    count: int = Field(0, ge=0, le=100000)   # generate_data / formula_fill: number of rows
    seed: int = 1
    kind: str = ""                  # generate_data: "sales";  chart: bar | line | pie
    title: str = ""                 # chart title
    data_range: str = ""            # chart values incl. header, e.g. B1:B5
    cats_range: str = ""            # chart category labels, e.g. A2:A5
    threshold: float | None = None  # conditional_format: highlight cells greater than this
    width: float | None = Field(None, ge=1, le=255)

    @model_validator(mode="after")
    def _check(self) -> "ExcelStep":
        a = self.action
        need_cell = {"set_cell", "set_range", "formula", "import_csv", "read_range", "format"}
        if a in need_cell and not self.cell:
            raise ValueError(f"'{a}' needs a cell/range (e.g. A1)")
        if a == "set_cell" and self.value is None:
            raise ValueError("'set_cell' needs a value")
        if a == "append_row" and not self.values:
            raise ValueError("'append_row' needs values (one row of cells)")
        if a == "set_range" and not self.values:
            raise ValueError("'set_range' needs values (rows of cells)")
        if a == "formula" and not str(self.value or "").startswith("="):
            raise ValueError("'formula' value must start with '='")
        if a in ("import_csv", "save_as", "export_pdf") and not self.path:
            raise ValueError(f"'{a}' needs a path")
        if a == "run_macro" and not self.macro:
            raise ValueError("'run_macro' needs a macro name")
        if a == "add_sheet" and not self.sheet:
            raise ValueError("'add_sheet' needs a sheet name")
        fmt_any = any([self.bold is not None, self.number_format, self.fill, self.font_color, self.font_size,
                       self.align, self.border is not None, self.wrap is not None, self.merge is not None])
        if a == "format" and not fmt_any:
            raise ValueError("'format' needs at least one of bold, number_format, fill, font_color, font_size, align, border, wrap, merge")
        for col in (self.fill, self.font_color):
            if col and not re.fullmatch(r"[0-9A-Fa-f]{6}", col):
                raise ValueError("colours are 6-digit hex like 1F4E78")
        if a == "rename_sheet" and not str(self.value or "").strip():
            raise ValueError("'rename_sheet' needs the new name in value")
        if a == "generate_data" and (self.kind != "sales" or not self.count or not self.cell):
            raise ValueError("'generate_data' needs cell, count and kind 'sales'")
        if a == "formula_fill" and (not self.count or not self.cell or "{r}" not in str(self.value or "")):
            raise ValueError("'formula_fill' needs cell, count and a value like =D{r}*E{r}")
        if a == "chart" and (self.kind not in ("bar", "line", "pie") or not self.data_range or not self.cell):
            raise ValueError("'chart' needs kind (bar/line/pie), data_range, and cell (where to place it)")
        if a == "conditional_format" and (self.threshold is None or not self.cell):
            raise ValueError("'conditional_format' needs cell (range) and threshold")
        if a == "freeze" and not self.cell:
            raise ValueError("'freeze' needs the first unfrozen cell, e.g. A2")
        if a == "set_width" and (self.width is None or not self.cell):
            raise ValueError("'set_width' needs cell (a column letter like B) and width")
        return self


class ExcelConfig(BaseModel):
    workbook: str
    create_if_missing: bool = False
    backend: Literal["file", "excel", "auto", "openpyxl"] = "file"  # file: edits .xlsx directly (GridCraft, LibreOffice, Excel files); excel: real Microsoft Excel via COM; auto: try Excel, fall back to file
    visible: bool = False                                     # show Excel's window while it works
    save_on_finish: bool = True
    open_after: bool = False                                  # open the saved workbook in its default app
    steps: list[ExcelStep] = Field(default_factory=list)

    @field_validator("workbook")
    @classmethod
    def _wb(cls, v: str) -> str:
        if PurePath(v).suffix.lower() not in (".xlsx", ".xlsm", ".xls"):
            raise ValueError("workbook must be .xlsx, .xlsm or .xls")
        return v


class LaunchConfig(BaseModel):
    mode: Literal["program", "document"] = "document"   # document = open with its default app
    path: str
    args: str = ""
    cwd: str = ""
    wait: bool = False        # program mode: wait for exit and capture output (bounded by the timeout)

    @model_validator(mode="after")
    def _check(self) -> "LaunchConfig":
        if not self.path.strip():
            raise ValueError("path is required")
        ext = PurePath(self.path).suffix.lower()
        if ext in (".py", ".ps1", ".bat", ".cmd", ".vbs", ".js", ".wsf", ".sh"):
            raise ValueError("scripts must use the 'Script' task type (approval + hash check)")
        if self.mode == "document" and ext in (".exe", ".com", ".msi", ".scr", ".lnk"):
            raise ValueError("use mode 'program' to start an executable")
        return self


class DownloadConfig(BaseModel):
    url: str
    destination: str
    filename: str = ""
    overwrite: bool = False
    max_mb: int = Field(500, ge=1, le=20000)

    @field_validator("url")
    @classmethod
    def _url(cls, v: str) -> str:
        if urlparse(v).scheme not in ("http", "https") or not urlparse(v).hostname:
            raise ValueError("url must start with http:// or https://")
        return v


class TextFileConfig(BaseModel):
    path: str
    text: str
    mode: Literal["append", "overwrite"] = "append"   # supports {date} {time} {datetime}

    @field_validator("path", "text")
    @classmethod
    def _nonempty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("required")
        return v


class NotifyConfig(BaseModel):
    title: str = "DeskPilot"
    message: str

    @field_validator("message")
    @classmethod
    def _m(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("message is required")
        return v


class ChainConfig(BaseModel):
    tasks: list[str]                 # names of existing tasks, run in order
    stop_on_failure: bool = True

    @field_validator("tasks")
    @classmethod
    def _t(cls, v: list[str]) -> list[str]:
        v = [x.strip() for x in v if x.strip()]
        if not v:
            raise ValueError("list at least one task name")
        return v


class ScreenStep(BaseModel):
    action: Literal["launch", "wait", "focus_window", "move", "click", "double_click", "right_click", "click_image",
                    "type", "type_table", "press", "hotkey", "scroll", "screenshot", "note"]
    x: int | None = Field(None, ge=0, le=20000)
    y: int | None = Field(None, ge=0, le=20000)
    text: str = ""                  # type / focus_window title / note / launch args
    keys: str = ""                  # press: "enter"   hotkey: "ctrl+s"
    times: int = Field(1, ge=1, le=500)
    amount: int = Field(0, ge=-5000, le=5000)      # scroll: positive = up, negative = down
    seconds: float = Field(0, ge=0, le=3600)
    path: str = ""                  # launch target / click_image template / screenshot output / type_table csv
    rows: list[list[str | int | float | None]] = Field(default_factory=list)
    timeout: float = Field(15, ge=0.5, le=600)       # click_image: how long to wait for the picture
    confidence: float = Field(0.9, ge=0.1, le=1.0)
    save_every: int = Field(0, ge=0, le=100000)      # type_table: press Ctrl+S after every N rows (0 = never)

    @model_validator(mode="after")
    def _check(self) -> "ScreenStep":
        a = self.action
        if a == "launch" and not self.path:
            raise ValueError("'launch' needs a program or file path")
        if a == "wait" and self.seconds <= 0:
            raise ValueError("'wait' needs seconds > 0")
        if a == "focus_window" and not self.text:
            raise ValueError("'focus_window' needs part of the window title in 'text'")
        if a in ("move",) and (self.x is None or self.y is None):
            raise ValueError("'move' needs x and y")
        if (self.x is None) != (self.y is None):
            raise ValueError("give both x and y, or neither")
        if a == "click_image" and not self.path:
            raise ValueError("'click_image' needs the path of a PNG of the button/icon")
        if a == "type" and not self.text:
            raise ValueError("'type' needs text")
        if a == "type_table" and not (self.rows or self.path):
            raise ValueError("'type_table' needs rows or a CSV path")
        if a == "press" and not self.keys:
            raise ValueError("'press' needs a key name, e.g. enter, tab, down")
        if a == "hotkey" and "+" not in self.keys and len(self.keys) > 1:
            raise ValueError("'hotkey' needs keys joined with +, e.g. ctrl+s")
        if a == "hotkey" and not self.keys:
            raise ValueError("'hotkey' needs keys, e.g. ctrl+s")
        if a == "scroll" and self.amount == 0:
            raise ValueError("'scroll' needs a non-zero amount (negative = down)")
        if a == "screenshot" and not self.path:
            raise ValueError("'screenshot' needs an output path (.png)")
        return self


class ScreenConfig(BaseModel):
    steps: list[ScreenStep]
    countdown_seconds: int = Field(5, ge=0, le=120)     # time to take your hands off before anything moves
    step_delay: float = Field(0.8, ge=0, le=60)         # pause after every step (fixed, so you can follow along)
    move_duration: float = Field(0.7, ge=0, le=10)      # seconds the pointer takes to glide to a target
    type_interval: float = Field(0.08, ge=0, le=2)      # seconds between typed characters
    cell_delay: float = Field(0.35, ge=0, le=30)        # type_table: pause between cells
    row_delay: float = Field(0.0, ge=0, le=60)          # type_table: extra pause after finishing each row
    # 0 = every pause is exactly the value you set. Above 0, each typed character / cell / row pause varies by up
    # to that fraction around your value (0.3 = +/-30%), because nobody types at a metronome. Cosmetic only.
    type_variation: float = Field(0.0, ge=0, le=0.6)

    @field_validator("steps")
    @classmethod
    def _steps(cls, v):
        if not v:
            raise ValueError("add at least one step")
        if len(v) > 2000:
            raise ValueError("too many steps (max 2000)")
        return v


CONFIG_MODELS: dict[str, type[BaseModel]] = {
    "screen": ScreenConfig,
    "download": DownloadConfig,
    "textfile": TextFileConfig,
    "notify": NotifyConfig,
    "chain": ChainConfig,
    "excel": ExcelConfig,
    "launch": LaunchConfig,
    "file": FileConfig,
    "script": ScriptConfig,
    "browser": BrowserConfig,
    "process": ProcessConfig,
}


class Task(BaseModel):
    model_config = ConfigDict(validate_assignment=False)

    id: int | None = None
    name: str = Field(min_length=1, max_length=100)
    description: str = ""
    type: TaskType
    config: dict = Field(default_factory=dict)
    enabled: bool = True
    timeout_seconds: int = Field(300, ge=1, le=2_592_000)   # up to 30 days: huge on-screen builds run for many hours
    # Explicit user authorization for unattended destructive actions (moves, renames,
    # process termination, form submission). Without it, only confirmed manual runs may do them.
    authorized: bool = False

    @field_validator("name")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("name is required")
        return v

    @model_validator(mode="after")
    def _validate_config(self) -> "Task":
        self.config = CONFIG_MODELS[self.type].model_validate(self.config).model_dump()
        return self

    def typed_config(self):
        return CONFIG_MODELS[self.type].model_validate(self.config)
