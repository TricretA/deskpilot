"""Data directory and validated, atomically-written settings storage."""
from __future__ import annotations

import json
import logging
import os
import threading
from pathlib import Path

from pydantic import ValidationError

from models.settings import AppSettings

log = logging.getLogger("deskpilot.config")


def data_dir() -> Path:
    env = os.environ.get("DESKPILOT_HOME")
    if env:
        p = Path(env)
    elif os.name == "nt":
        p = Path(os.environ.get("APPDATA", str(Path.home()))) / "DeskPilot"
    else:
        p = Path.home() / ".local" / "share" / "DeskPilot"
    p.mkdir(parents=True, exist_ok=True)
    return p


class SettingsStore:
    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = threading.RLock()
        self._settings = self._load()

    def _load(self) -> AppSettings:
        if not self.path.exists():
            return AppSettings()
        try:
            return AppSettings.model_validate(json.loads(self.path.read_text("utf-8")))
        except (ValueError, ValidationError, OSError) as e:
            bad = self.path.with_suffix(".invalid.json")
            try:
                os.replace(self.path, bad)
            except OSError:
                pass
            log.error("Settings file invalid (%s); backed up to %s, using defaults", e, bad)
            return AppSettings()

    def get(self) -> AppSettings:
        with self._lock:
            return self._settings.model_copy(deep=True)

    def reset(self) -> AppSettings:
        """Back to factory defaults (also forgets approved scripts)."""
        with self._lock:
            new = AppSettings()
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(new.model_dump_json(indent=2), "utf-8")
            os.replace(tmp, self.path)
            self._settings = new
            return new.model_copy(deep=True)

    def update(self, **changes) -> AppSettings:
        """Validate and persist. Raises pydantic.ValidationError on bad values."""
        with self._lock:
            merged = {**self._settings.model_dump(), **changes}
            new = AppSettings.model_validate(merged)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(new.model_dump_json(indent=2), "utf-8")
            os.replace(tmp, self.path)
            self._settings = new
            return new.model_copy(deep=True)
