"""Append to / overwrite a text file (daily logs, notes). {date} {time} {datetime} are expanded."""
from __future__ import annotations

from pathlib import Path

from app import security
from automation.base import RunContext, expand_vars
from models.task import Task, TextFileConfig


def run(task: Task, ctx: RunContext) -> None:
    cfg: TextFileConfig = task.typed_config()
    p = security.assert_safe_path(cfg.path, "file")
    p.parent.mkdir(parents=True, exist_ok=True)
    text = expand_vars(cfg.text)
    with open(p, "a" if cfg.mode == "append" else "w", encoding="utf-8", newline="") as f:
        f.write(text + "\n")
    ctx.say(f"{'Appended to' if cfg.mode == 'append' else 'Wrote'} {p}: {text}")
