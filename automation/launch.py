"""Open a document with its default application, or start a program (optionally waiting for it)."""
from __future__ import annotations

import os
import shlex
import shutil
import subprocess
from pathlib import Path

from app import security
from automation.base import AutomationError, Cancelled, RunContext, TimedOut, split_args
from automation.script_execution import _kill_tree, _report
from models.task import LaunchConfig, Task


def open_document(path: Path, ctx: RunContext) -> None:
    """Open a file/folder with its default application (e.g. a .xlsx in GridCraft)."""
    if os.name == "nt":
        os.startfile(str(path))  # noqa: S606 - user-configured document, opened by its default app
    else:
        opener = shutil.which("xdg-open") or shutil.which("open")
        if not opener:
            raise AutomationError("No default-application opener available on this system")
        subprocess.Popen([opener, str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    ctx.say(f"Opened with default application: {path}")


def run(task: Task, ctx: RunContext) -> None:
    cfg: LaunchConfig = task.typed_config()
    path = security.assert_safe_path(cfg.path, "path")
    if not path.exists():
        raise AutomationError(f"Not found: {path}")
    if cfg.mode == "document":
        open_document(path, ctx)
        return
    cwd = Path(cfg.cwd).expanduser() if cfg.cwd else path.parent
    if not cwd.is_dir():
        raise AutomationError(f"Working directory not found: {cwd}")
    cmd = [str(path), *split_args(cfg.args)]
    ctx.say(f"$ {' '.join(cmd)}")
    flags = subprocess.CREATE_NO_WINDOW if (os.name == "nt" and cfg.wait) else 0
    try:
        proc = subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.DEVNULL, creationflags=flags,
                                stdout=subprocess.PIPE if cfg.wait else subprocess.DEVNULL,
                                stderr=subprocess.PIPE if cfg.wait else subprocess.DEVNULL,
                                text=True, encoding="utf-8", errors="replace")
    except OSError as e:
        raise AutomationError(f"Could not start program: {e}") from None
    if not cfg.wait:
        ctx.say(f"Started (PID {proc.pid}); not waiting for it to finish.")
        return
    out = err = ""
    try:
        while True:
            try:
                out, err = proc.communicate(timeout=0.2)
                break
            except subprocess.TimeoutExpired:
                ctx.check()
    except (Cancelled, TimedOut):
        _kill_tree(proc)
        out, err = proc.communicate()
        _report(ctx, out, err)
        raise
    _report(ctx, out, err)
    if proc.returncode != 0:
        raise AutomationError(f"Program exited with code {proc.returncode}")
