"""Task model and per-type configuration validation."""
from __future__ import annotations

import shlex
from pathlib import PurePath
from typing import Literal
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

TaskType = Literal["file", "script", "browser", "process", "excel", "launch", "download", "textfile", "notify", "chain"]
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
                    "format", "autofit", "run_macro", "save_as", "export_pdf", "append_row"]
    sheet: str = ""
    cell: str = ""                 # A1, or a range such as A1:C3 (read_range / format)
    value: str | int | float | bool | None = None
    values: list[list[str | int | float | bool | None]] = Field(default_factory=list)
    path: str = ""                 # csv to import / file to save to
    macro: str = ""
    bold: bool | None = None
    number_format: str = ""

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
        if a == "format" and self.bold is None and not self.number_format:
            raise ValueError("'format' needs bold and/or number_format")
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


CONFIG_MODELS: dict[str, type[BaseModel]] = {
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
    timeout_seconds: int = Field(300, ge=1, le=86400)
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
