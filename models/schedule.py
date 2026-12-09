"""Schedule specification. Datetimes are naive and interpreted in the local timezone."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


class ScheduleSpec(BaseModel):
    kind: Literal["once", "daily", "weekly", "interval"]
    enabled: bool = True
    run_at: datetime | None = None          # once
    time: str = "09:00"                      # daily / weekly (HH:MM)
    weekdays: list[int] = Field(default_factory=list)  # weekly, 0=Monday
    interval_minutes: int = Field(60, ge=1, le=60 * 24 * 365)
    start_date: datetime | None = None
    end_date: datetime | None = None

    @field_validator("time")
    @classmethod
    def _time(cls, v: str) -> str:
        try:
            h, m = v.split(":")
            if not (0 <= int(h) <= 23 and 0 <= int(m) <= 59):
                raise ValueError
        except ValueError:
            raise ValueError("time must be HH:MM (24h)") from None
        return f"{int(h):02d}:{int(m):02d}"

    @model_validator(mode="after")
    def _check(self) -> "ScheduleSpec":
        if self.kind == "once" and self.run_at is None:
            raise ValueError("a one-time schedule needs a run date/time")
        if self.kind == "weekly":
            if not self.weekdays:
                raise ValueError("choose at least one weekday")
            if any(d < 0 or d > 6 for d in self.weekdays):
                raise ValueError("weekdays must be 0 (Mon) to 6 (Sun)")
            self.weekdays = sorted(set(self.weekdays))
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("end date is before start date")
        return self

    def describe(self) -> str:
        if self.kind == "once":
            return f"Once at {self.run_at:%Y-%m-%d %H:%M}"
        if self.kind == "daily":
            return f"Daily at {self.time}"
        if self.kind == "weekly":
            return f"Weekly on {', '.join(WEEKDAYS[d].title() for d in self.weekdays)} at {self.time}"
        m = self.interval_minutes
        if m % 1440 == 0:
            return f"Every {m // 1440} day(s)"
        if m % 60 == 0:
            return f"Every {m // 60} hour(s)"
        return f"Every {m} minute(s)"
