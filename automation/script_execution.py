"""Run user-approved Python / PowerShell scripts with timeout, cancellation and output capture."""
from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import psutil

from app import security
from automation.base import AutomationError, Cancelled, RunContext, TimedOut
from models.task import ScriptConfig, Task


def _interpreter(script: Path) -> list[str]:
    if script.suffix.lower() == ".py":
        exe = shutil.which("python") or shutil.which("python3") or shutil.which("py")
        if getattr(sys, "frozen", False):
            if not exe:
                raise AutomationError("No Python interpreter found on PATH (needed for .py scripts)")
        else:
            exe = sys.executable
        return [exe, "-u", str(script)]
    exe = shutil.which("powershell") or shutil.which("pwsh")
    if not exe:
        raise AutomationError("PowerShell was not found on this system")
    # Execution policy is bypassed for this single process only, and only for scripts the user
    # approved by SHA-256 in Settings.
    return [exe, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(script)]


def _kill_tree(proc: subprocess.Popen) -> None:
    try:
        parent = psutil.Process(proc.pid)
        for c in parent.children(recursive=True):
            c.kill()
        parent.kill()
    except psutil.NoSuchProcess:
        pass


def run(task: Task, ctx: RunContext) -> None:
    cfg: ScriptConfig = task.typed_config()
    try:
        script = security.check_script_approved(cfg.path, ctx.settings)
    except security.SecurityError as e:
        raise AutomationError(str(e)) from None
    cwd = Path(cfg.cwd).expanduser() if cfg.cwd else script.parent
    if not cwd.is_dir():
        raise AutomationError(f"Working directory not found: {cwd}")
    cmd = _interpreter(script) + shlex.split(cfg.args, posix=(os.name != "nt"))
    ctx.say(f"$ {' '.join(cmd)}  (cwd={cwd})")
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    proc = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            stdin=subprocess.DEVNULL, text=True, encoding="utf-8",
                            errors="replace", creationflags=flags,
                            env={**os.environ, "PYTHONIOENCODING": "utf-8"})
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
        raise AutomationError(f"Script exited with code {proc.returncode}")


def _report(ctx: RunContext, out: str, err: str) -> None:
    if out.strip():
        ctx.say("--- stdout ---\n" + out.rstrip())
    if err.strip():
        ctx.say("--- stderr ---\n" + err.rstrip())
