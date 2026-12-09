"""Process listing / explicit termination (only what the task configuration names)."""
from __future__ import annotations

from app import system_monitor
from automation.base import AutomationError, RunContext
from models.task import ProcessConfig, Task


def run(task: Task, ctx: RunContext) -> None:
    cfg: ProcessConfig = task.typed_config()
    if cfg.action == "list":
        for p in system_monitor.list_processes(25):
            ctx.say(f"{p.pid:>7}  {p.rss_mb:8.1f} MB  {p.name}")
        return
    try:
        done = system_monitor.terminate(cfg.pid, cfg.name, cfg.force)
    except (ValueError, PermissionError, TimeoutError, OSError) as e:
        raise AutomationError(str(e)) from None
    except Exception as e:  # psutil.NoSuchProcess / AccessDenied
        raise AutomationError(f"{type(e).__name__}: {e}") from None
    ctx.say(f"Terminated process id(s): {', '.join(map(str, done))}")
