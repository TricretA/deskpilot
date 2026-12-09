"""APScheduler wrapper. Schedules live in SQLite and are re-registered on every start."""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Callable

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.base import BaseTrigger
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.date import DateTrigger
from apscheduler.triggers.interval import IntervalTrigger
from tzlocal import get_localzone

from models.schedule import WEEKDAYS, ScheduleSpec

log = logging.getLogger("deskpilot.scheduler")


def build_trigger(spec: ScheduleSpec, tz) -> BaseTrigger:
    kw = dict(timezone=tz)
    if spec.kind == "once":
        return DateTrigger(run_date=spec.run_at, **kw)
    if spec.kind == "interval":
        return IntervalTrigger(minutes=spec.interval_minutes, start_date=spec.start_date,
                               end_date=spec.end_date, **kw)
    h, m = (int(x) for x in spec.time.split(":"))
    dow = ",".join(WEEKDAYS[d] for d in spec.weekdays) if spec.kind == "weekly" else None
    return CronTrigger(day_of_week=dow, hour=h, minute=m, start_date=spec.start_date,
                       end_date=spec.end_date, **kw)


def compute_next(spec: ScheduleSpec, tz=None, now: datetime | None = None) -> datetime | None:
    """Next fire time (timezone-aware, local) or None."""
    tz = tz or get_localzone()
    now = now.replace(tzinfo=tz) if now and now.tzinfo is None else (now or datetime.now(tz))
    trig = build_trigger(spec, tz)
    if spec.kind == "once":  # DateTrigger ignores 'now'
        return trig.run_date if trig.run_date >= now else None
    return trig.get_next_fire_time(None, now)


class SchedulerService:
    def __init__(self, db, fire: Callable[[int], None], tz=None):
        self.db = db
        self.fire = fire
        self.tz = tz or get_localzone()
        self._sched = BackgroundScheduler(timezone=self.tz, job_defaults={
            "coalesce": True, "max_instances": 1, "misfire_grace_time": 300})

    @staticmethod
    def _job_id(task_id: int) -> str:
        return f"task-{task_id}"

    def start(self) -> None:
        self.reload_all()
        self._sched.start()

    def shutdown(self) -> None:
        if self._sched.running:
            self._sched.shutdown(wait=False)

    def reload_all(self) -> None:
        for job in self._sched.get_jobs():
            job.remove()
        enabled = {t.id for t in self.db.list_tasks() if t.enabled}
        for tid, spec in self.db.list_schedules().items():
            if tid in enabled and spec.enabled:
                self._add(tid, spec)

    def sync_task(self, task_id: int) -> None:
        self.remove(task_id)
        task, spec = self.db.get_task(task_id), self.db.get_schedule(task_id)
        if task and task.enabled and spec and spec.enabled:
            self._add(task_id, spec)

    def remove(self, task_id: int) -> None:
        if self._sched.get_job(self._job_id(task_id)):
            self._sched.remove_job(self._job_id(task_id))

    def _add(self, task_id: int, spec: ScheduleSpec) -> None:
        trig = build_trigger(spec, self.tz)
        self._sched.add_job(self.fire, trig, args=[task_id], id=self._job_id(task_id),
                            replace_existing=True)

    def next_run(self, task_id: int) -> datetime | None:
        job = self._sched.get_job(self._job_id(task_id))
        if job is None:
            return None
        nrt = getattr(job, "next_run_time", None)
        if nrt is not None:
            return nrt
        spec = self.db.get_schedule(task_id)
        return compute_next(spec, self.tz) if spec else None

    def next_overall(self) -> tuple[int, datetime] | None:
        best = None
        for job in self._sched.get_jobs():
            tid = int(job.id.split("-")[1])
            nxt = self.next_run(tid)
            if nxt and (best is None or nxt < best[1]):
                best = (tid, nxt)
        return best
