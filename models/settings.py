"""Application settings (validated, persisted as JSON)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ApprovedScript(BaseModel):
    path: str
    sha256: str


class AppSettings(BaseModel):
    model_config = ConfigDict(extra="ignore", validate_assignment=True)

    start_with_windows: bool = False
    minimize_to_tray: bool = True
    start_minimized: bool = False
    theme: Literal["dark", "light"] = "dark"
    log_retention_days: int = Field(14, ge=1, le=365)
    history_retention_days: int = Field(90, ge=1, le=3650)
    paused: bool = False
    approved_scripts: list[ApprovedScript] = Field(default_factory=list)
