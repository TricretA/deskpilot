"""Background execution engine: dedupe, timeouts, cancellation, pause/emergency stop, recovery."""
from __future__ import annotations

import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Callable

from app import security
from app.configuration import SettingsStore
from app.database import Database
from automation import HANDLERS
from automation.base import AutomationError, Cancelled, RunContext, TimedOut
from models.execution import Status

log = logging.getLogger("deskpilot.engine")


class ExecutionRefused(Exception):
    """The run was not started (paused, duplicate, unauthorized, ...)."""


@dataclass
class _Run:
    task_id: int
    exec_id: int
    cancel: threading.Event = field(default_factory=threading.Event)


class ExecutionEngine:
    def __init__(self, db: Database, settings: SettingsStore, handlers: dict | None = None,
                 max_workers: int = 4):
        self.db, self.settings = db, settings
        self.handlers = handlers if handlers is not None else HANDLERS
        self._pool = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="dp-worker")
        self._lock = threading.Lock()
        self._runs: dict[int, _Run] = {}
        self._listeners: list[Callable[[str, dict], None]] = []
        self._closed = False

    # ---- events
    def add_listener(self, fn: Callable[[str, dict], None]) -> None:
        self._listeners.append(fn)

    def _emit(self, event: str, **payload) -> None:
        for fn in self._listeners:
            try:
                fn(event, payload)
            except Exception:
                log.exception("listener failed")

    # ---- state
    def is_running(self, task_id: int) -> bool:
        with self._lock:
            return task_id in self._runs

    def running_count(self) -> int:
        with self._lock:
            return len(self._runs)

    @property
    def paused(self) -> bool:
        return self.settings.get().paused

    # ---- control
    def submit(self, task_id: int, trigger: str = "manual", confirmed: bool = False) -> int:
        if self._closed:
            raise ExecutionRefused("DeskPilot is shutting down")
        task = self.db.get_task(task_id)
        if task is None:
            raise ExecutionRefused("Task no longer exists")
        if self.paused:
            raise ExecutionRefused("Automation is paused (Settings > Resume)")
        if trigger == "schedule" and not task.enabled:
            raise ExecutionRefused("Task is disabled")
        if security.is_destructive(task) and not (task.authorized or confirmed):
            raise ExecutionRefused("Task modifies files/processes and has not been authorized by the user")
        with self._lock:
            if task_id in self._runs:
                raise ExecutionRefused(f"'{task.name}' is already running")
            exec_id = self.db.start_execution(task_id, task.name, trigger)
            run = _Run(task_id, exec_id)
            self._runs[task_id] = run
        log.info("Starting '%s' (%s, execution %s)", task.name, trigger, exec_id)
        self._emit("started", task_id=task_id, exec_id=exec_id, task_name=task.name, task_type=task.type)
        self._pool.submit(self._execute, task, run)
        return exec_id

    def cancel(self, task_id: int) -> bool:
        with self._lock:
            run = self._runs.get(task_id)
        if run:
            run.cancel.set()
        return run is not None

    def cancel_all(self) -> int:
        with self._lock:
            runs = list(self._runs.values())
        for r in runs:
            r.cancel.set()
        return len(runs)

    def pause(self) -> None:
        self.settings.update(paused=True)
        self._emit("pause_changed", paused=True)

    def resume(self) -> None:
        self.settings.update(paused=False)
        self._emit("pause_changed", paused=False)

    def emergency_stop(self) -> int:
        """Block all new jobs and cancel everything that is running."""
        self.settings.update(paused=True)
        n = self.cancel_all()
        log.warning("EMERGENCY STOP: paused automation, cancelling %d running task(s)", n)
        self._emit("pause_changed", paused=True)
        return n

    def shutdown(self, wait: float = 5.0) -> None:
        self._closed = True
        self.cancel_all()
        end = time.monotonic() + wait
        while self.running_count() and time.monotonic() < end:
            time.sleep(0.05)
        self._pool.shutdown(wait=False, cancel_futures=True)

    # ---- worker
    def _execute(self, task, run: _Run) -> None:
        ctx = RunContext(
            cancel=run.cancel, deadline=time.monotonic() + task.timeout_seconds,
            settings=self.settings.get(),
            state_get=self.db.kv_get, state_set=self.db.kv_set,
            task_id=task.id, authorized=task.authorized,
            notify=lambda title, msg: self._emit("notify", title=title, message=msg),
            get_task_by_name=lambda n: next((t for t in self.db.list_tasks() if t.name == n), None),
            handlers=self.handlers,
        )
        status, error = Status.SUCCESS, ""
        try:
            ctx.check()
            self.handlers[task.type](task, ctx)
        except Cancelled:
            status, error = Status.CANCELLED, "Cancelled by user"
        except TimedOut:
            status, error = Status.TIMEOUT, f"Timed out after {task.timeout_seconds}s"
        except AutomationError as e:
            status, error = Status.FAILED, str(e)
        except Exception as e:  # never let a handler kill the worker
            status, error = Status.FAILED, f"{type(e).__name__}: {e}"
            log.exception("Task '%s' crashed", task.name)
        finally:
            try:
                self.db.finish_execution(run.exec_id, status, ctx.output(), error)
            except Exception:
                log.exception("Could not record result of execution %s", run.exec_id)
            with self._lock:
                self._runs.pop(run.task_id, None)
            log.info("Finished '%s': %s %s", task.name, status, error)
            self._emit("finished", task_id=task.id, exec_id=run.exec_id,
                       task_name=task.name, task_type=task.type, status=status)
