"""Core container (no Qt): wires storage, scheduler, engine and task manager together."""
from __future__ import annotations

import logging
import shutil
import time
from pathlib import Path

from app.configuration import SettingsStore, data_dir
from app.database import Database
from app.execution_engine import ExecutionEngine, ExecutionRefused
from app.logging_manager import clear_logs, setup_logging
from app.scheduler import SchedulerService
from app.task_manager import TaskManager

log = logging.getLogger("deskpilot.app")


class DeskPilotCore:
    def __init__(self, home: Path | None = None, handlers: dict | None = None,
                 console_log: bool = True):
        self.home = Path(home) if home else data_dir()
        self.home.mkdir(parents=True, exist_ok=True)
        self.settings = SettingsStore(self.home / "settings.json")
        setup_logging(self.home / "logs", self.settings.get().log_retention_days, console_log)
        self.db = Database(self.home / "deskpilot.db")
        self.engine = ExecutionEngine(self.db, self.settings, handlers)
        self.scheduler = SchedulerService(self.db, self._scheduled_fire)
        self.tasks = TaskManager(self.db, self.scheduler, self.engine.is_running)
        self.recovered = 0
        self._console_log = console_log

    def _scheduled_fire(self, task_id: int) -> None:
        try:
            self.engine.submit(task_id, "schedule")
        except ExecutionRefused as e:
            log.warning("Scheduled run of task %s not started: %s", task_id, e)

    def start(self) -> None:
        self.recovered = self.db.recover_interrupted()
        if self.recovered:
            log.warning("Recovered %d execution(s) interrupted by a previous shutdown", self.recovered)
        self.db.prune_executions(self.settings.get().history_retention_days)
        self.scheduler.start()
        log.info("DeskPilot core started (data dir: %s)", self.home)

    def shutdown(self) -> None:
        self.scheduler.shutdown()
        self.engine.shutdown()
        self.db.close()
        log.info("DeskPilot core stopped")

    def reset_all(self) -> dict:
        """Factory reset: stop and cancel everything, delete every task/schedule/execution/saved state,
        clear logs, remove generated example files, and restore default settings. Scripts you wrote
        yourself (under the 'scripts' folder) are left in place, just unapproved."""
        cancelled = self.engine.cancel_all()
        end = time.monotonic() + 5
        while self.engine.running_count() and time.monotonic() < end:
            time.sleep(0.05)
        self.scheduler.shutdown()
        self.db.wipe()
        self.settings.reset()
        removed_logs = clear_logs(self.home / "logs", self.settings.get().log_retention_days, self._console_log)
        examples_dir = self.home / "examples"
        had_examples = examples_dir.exists()
        shutil.rmtree(examples_dir, ignore_errors=True)
        self.scheduler = SchedulerService(self.db, self._scheduled_fire)
        self.scheduler.start()
        self.tasks.scheduler = self.scheduler
        log.warning("Factory reset performed: %d execution(s) cancelled, %d log file(s) removed, "
                    "example files removed: %s", cancelled, removed_logs, had_examples)
        return {"cancelled": cancelled, "logs_removed": removed_logs, "examples_removed": had_examples}
