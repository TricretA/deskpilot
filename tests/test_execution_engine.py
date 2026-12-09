import time

import pytest

from app.application import DeskPilotCore
from app.execution_engine import ExecutionRefused
from automation.base import AutomationError
from models.execution import Status
from tests.conftest import make_task, wait_for


def slow(task, ctx):
    ctx.say("started")
    while True:
        time.sleep(0.02)
        ctx.check()


def ok(task, ctx):
    ctx.say("hello")


def boom(task, ctx):
    ctx.say("partial")
    raise RuntimeError("kaboom")


def handled(task, ctx):
    raise AutomationError("nice message")


@pytest.fixture
def eng(tmp_path):
    c = DeskPilotCore(tmp_path, console_log=False,
                      handlers={"file": ok, "script": slow, "process": boom, "browser": handled})
    c.start()
    yield c
    c.shutdown()


def finished(c, eid):
    return wait_for(lambda: c.db.get_execution(eid).status != Status.RUNNING)


def mk(c, type_="file", **kw):
    cfg = {"file": {"operation": "duplicates", "source": "/tmp"},
           "script": {"path": "a.py"}, "process": {}, "browser": {"allowed_domains": ["a.com"]}}[type_]
    return c.tasks.create(make_task("t-" + type_, type=type_, config=cfg, **kw))


def test_success_recorded(eng):
    eid = eng.engine.submit(mk(eng).id)
    assert finished(eng, eid)
    e = eng.db.get_execution(eid)
    assert e.status == Status.SUCCESS and e.output == "hello" and e.duration is not None


def test_exceptions_captured_with_partial_output(eng):
    eid = eng.engine.submit(mk(eng, "process").id)
    assert finished(eng, eid)
    e = eng.db.get_execution(eid)
    assert e.status == Status.FAILED and "kaboom" in e.error and e.output == "partial"
    # worker survives: another run still works
    assert finished(eng, eng.engine.submit(mk(eng).id))


def test_handled_error_message(eng):
    eid = eng.engine.submit(mk(eng, "browser").id)
    assert finished(eng, eid)
    assert eng.db.get_execution(eid).error == "nice message"


def test_duplicate_execution_prevented(eng):
    t = mk(eng, "script")
    eng.engine.submit(t.id)
    with pytest.raises(ExecutionRefused, match="already running"):
        eng.engine.submit(t.id)
    eng.engine.cancel(t.id)
    assert wait_for(lambda: not eng.engine.is_running(t.id))
    eng.engine.submit(t.id)  # allowed again after finish
    eng.engine.cancel(t.id)


def test_cancellation(eng):
    t = mk(eng, "script")
    eid = eng.engine.submit(t.id)
    assert eng.engine.cancel(t.id)
    assert finished(eng, eid)
    assert eng.db.get_execution(eid).status == Status.CANCELLED


def test_timeout(eng):
    t = mk(eng, "script", timeout_seconds=1)
    eid = eng.engine.submit(t.id)
    assert wait_for(lambda: eng.db.get_execution(eid).status != Status.RUNNING, 4)
    assert eng.db.get_execution(eid).status == Status.TIMEOUT


def test_pause_blocks_and_resume_allows(eng):
    t = mk(eng)
    eng.engine.pause()
    with pytest.raises(ExecutionRefused, match="paused"):
        eng.engine.submit(t.id)
    eng.engine.resume()
    assert finished(eng, eng.engine.submit(t.id))


def test_emergency_stop_cancels_running_and_blocks_new(eng):
    t = mk(eng, "script")
    eid = eng.engine.submit(t.id)
    assert eng.engine.emergency_stop() == 1
    assert finished(eng, eid)
    assert eng.db.get_execution(eid).status == Status.CANCELLED
    with pytest.raises(ExecutionRefused):
        eng.engine.submit(mk(eng).id)
    assert eng.settings.get().paused  # persisted


def test_scheduled_trigger_respects_disabled_and_authorization(eng):
    t = mk(eng)
    eng.tasks.set_enabled(t.id, False)
    with pytest.raises(ExecutionRefused, match="disabled"):
        eng.engine.submit(t.id, "schedule")
    mv = eng.tasks.create(make_task("mv", config={"operation": "move", "source": "/a", "destination": "/b"}))
    with pytest.raises(ExecutionRefused, match="authorized"):
        eng.engine.submit(mv.id, "schedule")
    assert finished(eng, eng.engine.submit(mv.id, "manual", confirmed=True))
    mv.authorized = True
    eng.tasks.update(mv)
    assert finished(eng, eng.engine.submit(mv.id, "schedule"))


def test_missing_task_refused(eng):
    with pytest.raises(ExecutionRefused):
        eng.engine.submit(12345)


def test_restart_recovery(tmp_path):
    """Simulate a crash: an execution row stuck in 'running' is recovered on next start."""
    c1 = DeskPilotCore(tmp_path, console_log=False, handlers={"file": slow})
    c1.start()
    t = c1.tasks.create(make_task("crash"))
    eid = c1.db.start_execution(t.id, "crash", "manual")  # as if the process died mid-run
    c1.db.close()
    c2 = DeskPilotCore(tmp_path, console_log=False)
    c2.start()
    assert c2.recovered == 1
    assert c2.db.get_execution(eid).status == Status.INTERRUPTED
    assert not c2.engine.is_running(t.id)
    c2.shutdown()
