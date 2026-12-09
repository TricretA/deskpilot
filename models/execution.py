"""Execution records."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class Status:
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    CANCELLED = "cancelled"
    TIMEOUT = "timeout"
    INTERRUPTED = "interrupted"
    ALL = [RUNNING, SUCCESS, FAILED, CANCELLED, TIMEOUT, INTERRUPTED]


class Execution(BaseModel):
    id: int
    task_id: int | None
    task_name: str
    trigger: str  # manual | schedule
    started_at: float
    ended_at: float | None = None
    status: str
    output: str = ""
    error: str = ""

    @property
    def duration(self) -> float | None:
        return None if self.ended_at is None else max(0.0, self.ended_at - self.started_at)

    @property
    def started_dt(self) -> datetime:
        return datetime.fromtimestamp(self.started_at)

    @property
    def ended_dt(self) -> datetime | None:
        return None if self.ended_at is None else datetime.fromtimestamp(self.ended_at)
