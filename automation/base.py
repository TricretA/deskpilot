"""Shared types for automation handlers."""
from __future__ import annotations

import os
import shlex
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable

from models.settings import AppSettings


def split_args(text: str) -> list[str]:
    """Split an argument string like a shell would. On Windows shlex keeps the quote characters, so strip
    the outer quotes of each token (subprocess re-quotes correctly when building the command line)."""
    parts = shlex.split(text, posix=(os.name != "nt"))
    if os.name == "nt":
        parts = [p[1:-1] if len(p) >= 2 and p[0] == p[-1] and p[0] in "\"'" else p for p in parts]
    return parts


def expand_vars(text: str) -> str:
    """{date} {time} {datetime} placeholders for text written by tasks."""
    now = datetime.now()
    return (text.replace("{datetime}", now.strftime("%Y-%m-%d %H:%M:%S"))
                .replace("{date}", now.strftime("%Y-%m-%d")).replace("{time}", now.strftime("%H:%M:%S")))


class AutomationError(Exception):
    """A handled, user-meaningful failure."""


class Cancelled(Exception):
    pass


class TimedOut(Exception):
    pass


@dataclass
class RunContext:
    cancel: threading.Event
    deadline: float                      # time.monotonic() deadline
    settings: AppSettings
    state_get: Callable[[str], str | None] = lambda k: None
    state_set: Callable[[str, str], None] = lambda k, v: None
    task_id: int | None = None
    authorized: bool = False
    notify: Callable[[str, str], None] = lambda title, msg: None
    get_task_by_name: Callable[[str], object] = lambda name: None
    handlers: dict | None = None
    _lines: list[str] = field(default_factory=list)

    def check(self) -> None:
        if self.cancel.is_set():
            raise Cancelled()
        if time.monotonic() > self.deadline:
            raise TimedOut()

    def remaining(self) -> float:
        return max(0.0, self.deadline - time.monotonic())

    def say(self, msg: str) -> None:
        self._lines.append(msg)

    def output(self) -> str:
        return "\n".join(self._lines)
