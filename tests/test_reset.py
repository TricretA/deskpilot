import time

from app.application import DeskPilotCore
from models.schedule import ScheduleSpec
from tests.conftest import make_task, wait_for


def slow(task, ctx):
    while True:
        time.sleep(0.02)
        ctx.check()


def test_reset_all_wipes_everything_and_leaves_app_usable(tmp_path):
    core = DeskPilotCore(tmp_path, console_log=False, handlers={"file": slow})
    core.start()
    t = core.tasks.create(make_task("a"))
    core.tasks.set_schedule(t.id, ScheduleSpec(kind="daily", time="09:00"))
    core.engine.submit(t.id)
    assert wait_for(lambda: core.engine.is_running(t.id))
    core.settings.update(theme="light", paused=False, log_retention_days=99)
    (core.home / "examples").mkdir(exist_ok=True)
    (core.home / "examples" / "sample.xlsx").write_text("x")

    result = core.reset_all()

    assert result["cancelled"] == 1 and result["examples_removed"] is True
    assert core.tasks.list() == [] and core.db.list_executions() == []
    assert core.settings.get().theme == "dark" and core.settings.get().log_retention_days == 14
    assert not (core.home / "examples").exists()
    assert not core.engine.is_running(t.id)

    # the app still works afterwards: can create and schedule a new task
    t2 = core.tasks.create(make_task("b"))
    core.tasks.set_schedule(t2.id, ScheduleSpec(kind="daily", time="09:00"))
    assert core.scheduler.next_run(t2.id) is not None
    core.shutdown()


def test_reset_keeps_approved_script_files_but_unapproves_them(tmp_path):
    core = DeskPilotCore(tmp_path, console_log=False)
    core.start()
    script = tmp_path / "s.py"
    script.write_text("print(1)")
    from app import security
    core.settings.update(approved_scripts=[security.approve_script(script).model_dump()])
    assert core.settings.get().approved_scripts
    core.reset_all()
    assert core.settings.get().approved_scripts == []
    assert script.exists()          # the file itself was not touched
    core.shutdown()
