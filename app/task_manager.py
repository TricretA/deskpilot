"""Task + schedule CRUD with validation; keeps the scheduler in sync."""
from __future__ import annotations

from typing import Callable

from app.database import Database
from app.scheduler import SchedulerService
from models.schedule import ScheduleSpec
from models.task import Task


class TaskManager:
    def __init__(self, db: Database, scheduler: SchedulerService | None = None,
                 is_running: Callable[[int], bool] = lambda _id: False):
        self.db, self.scheduler, self.is_running = db, scheduler, is_running
        self._listeners: list[Callable[[], None]] = []

    def add_listener(self, fn: Callable[[], None]) -> None:
        self._listeners.append(fn)

    def _changed(self, task_id: int | None = None) -> None:
        if self.scheduler and task_id is not None:
            self.scheduler.sync_task(task_id)
        for fn in self._listeners:
            fn()

    def create(self, task: Task) -> Task:
        t = self.db.create_task(Task.model_validate(task.model_dump()))
        self._changed(t.id)
        return t

    def update(self, task: Task) -> Task:
        if task.id is None or self.db.get_task(task.id) is None:
            raise ValueError("Task does not exist")
        t = Task.model_validate(task.model_dump())
        self.db.update_task(t)
        self._changed(t.id)
        return t

    def delete(self, task_id: int) -> None:
        if self.is_running(task_id):
            raise ValueError("Task is running; cancel it first")
        if self.scheduler:
            self.scheduler.remove(task_id)
        self.db.delete_task(task_id)
        self._changed()

    def set_enabled(self, task_id: int, enabled: bool) -> None:
        t = self.db.get_task(task_id)
        if t is None:
            raise ValueError("Task does not exist")
        t.enabled = enabled
        self.db.update_task(t)
        self._changed(task_id)

    def get(self, task_id: int) -> Task | None:
        return self.db.get_task(task_id)

    def list(self) -> list[Task]:
        return self.db.list_tasks()

    def set_schedule(self, task_id: int, spec: ScheduleSpec) -> None:
        spec = ScheduleSpec.model_validate(spec.model_dump())
        self.db.set_schedule(task_id, spec)
        self._changed(task_id)

    def clear_schedule(self, task_id: int) -> None:
        self.db.delete_schedule(task_id)
        self._changed(task_id)
