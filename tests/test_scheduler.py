from datetime import datetime

from tzlocal import get_localzone

from app.scheduler import SchedulerService, compute_next
from models.schedule import ScheduleSpec
from tests.conftest import make_task

TZ = get_localzone()
NOW = datetime(2026, 3, 4, 10, 0)  # a Wednesday, naive local


def nxt(**kw):
    n = compute_next(ScheduleSpec(**kw), TZ, NOW)
    return n.replace(tzinfo=None) if n else None


def test_once_future_and_past():
    assert nxt(kind="once", run_at="2026-03-05T12:00") == datetime(2026, 3, 5, 12, 0)
    assert nxt(kind="once", run_at="2026-03-01T12:00") is None


def test_daily_rolls_to_tomorrow():
    assert nxt(kind="daily", time="09:00") == datetime(2026, 3, 5, 9, 0)
    assert nxt(kind="daily", time="11:30") == datetime(2026, 3, 4, 11, 30)


def test_weekly():
    assert nxt(kind="weekly", time="08:00", weekdays=[0, 4]) == datetime(2026, 3, 6, 8, 0)  # Fri
    assert nxt(kind="weekly", time="08:00", weekdays=[2]) == datetime(2026, 3, 11, 8, 0)  # next Wed


def test_interval_with_start_and_end():
    s = dict(kind="interval", interval_minutes=30, start_date="2026-03-04T09:00")
    assert nxt(**s) == datetime(2026, 3, 4, 10, 0)
    assert nxt(kind="interval", interval_minutes=30, start_date="2026-03-04T09:00",
               end_date="2026-03-04T09:45") is None  # window already over


def test_start_date_delays_first_run_and_end_date_stops():
    assert nxt(kind="daily", time="09:00", start_date="2026-03-10T00:00") == datetime(2026, 3, 10, 9, 0)
    assert nxt(kind="daily", time="09:00", end_date="2026-03-04T23:59") is None


def test_describe():
    assert ScheduleSpec(kind="weekly", weekdays=[0, 2], time="7:05").describe() == "Weekly on Mon, Wed at 07:05"
    assert ScheduleSpec(kind="interval", interval_minutes=120).describe() == "Every 2 hour(s)"


def test_service_registers_syncs_and_removes(core):
    t = core.tasks.create(make_task("s"))
    core.tasks.set_schedule(t.id, ScheduleSpec(kind="daily", time="09:00"))
    assert core.scheduler.next_run(t.id) is not None
    assert core.scheduler.next_overall()[0] == t.id
    core.tasks.set_enabled(t.id, False)          # disabled task -> job removed
    assert core.scheduler.next_run(t.id) is None
    core.tasks.set_enabled(t.id, True)
    core.tasks.set_schedule(t.id, ScheduleSpec(kind="daily", time="09:00", enabled=False))
    assert core.scheduler.next_run(t.id) is None  # disabled schedule
    core.tasks.set_schedule(t.id, ScheduleSpec(kind="daily", time="09:00"))
    core.tasks.clear_schedule(t.id)
    assert core.scheduler.next_run(t.id) is None


def test_schedules_survive_restart(tmp_path):
    from app.application import DeskPilotCore
    c1 = DeskPilotCore(tmp_path, console_log=False); c1.start()
    t = c1.tasks.create(make_task("r"))
    c1.tasks.set_schedule(t.id, ScheduleSpec(kind="daily", time="09:00"))
    c1.shutdown()
    c2 = DeskPilotCore(tmp_path, console_log=False); c2.start()
    assert c2.scheduler.next_run(t.id) is not None
    c2.shutdown()


def test_recurring_job_actually_fires(tmp_path):
    """Real APScheduler run: a 1-minute interval is too slow, so use a one-time job 1s ahead."""
    import time
    from datetime import timedelta
    from app.application import DeskPilotCore
    from tests.conftest import wait_for
    c = DeskPilotCore(tmp_path, handlers={"file": lambda t, ctx: ctx.say("ran")}, console_log=False)
    c.start()
    t = c.tasks.create(make_task("fire"))
    c.tasks.set_schedule(t.id, ScheduleSpec(kind="once", run_at=datetime.now() + timedelta(seconds=1)))
    assert wait_for(lambda: any(e.status == "success" for e in c.db.list_executions()), 6)
    assert c.db.list_executions()[0].trigger == "schedule"
    c.shutdown()
