"""Shared types for automation handlers."""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Callable

from models.settings import AppSettings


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
