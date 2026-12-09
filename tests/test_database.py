import json
import sqlite3

from app.database import Database
from models.execution import Status
from models.schedule import ScheduleSpec
from tests.conftest import make_task


def test_init_creates_schema(tmp_path):
    db = Database(tmp_path / "x.db")
    names = {r[0] for r in sqlite3.connect(tmp_path / "x.db").execute(
        "select name from sqlite_master where type='table'")}
    assert {"tasks", "schedules", "executions", "kv"} <= names
    db.close()


def test_task_roundtrip_and_cascade(tmp_path):
    db = Database(tmp_path / "x.db")
    t = db.create_task(make_task("a"))
    assert t.id and db.get_task(t.id).config["operation"] == "duplicates"
    db.set_schedule(t.id, ScheduleSpec(kind="daily", time="08:30"))
    assert db.get_schedule(t.id).time == "08:30"
    db.delete_task(t.id)
    assert db.get_task(t.id) is None and db.get_schedule(t.id) is None


def test_history_filters_and_recovery(tmp_path):
    db = Database(tmp_path / "x.db")
    a = db.start_execution(1, "A", "manual")
    db.finish_execution(a, Status.SUCCESS, "ok")
    b = db.start_execution(2, "B", "schedule")
    db.finish_execution(b, Status.FAILED, "", "boom")
    c = db.start_execution(2, "B", "schedule")  # left running = simulated crash
    assert [e.task_name for e in db.list_executions(task_name="B")] == ["B", "B"]
    assert [e.id for e in db.list_executions(status=Status.FAILED)] == [b]
    assert db.list_executions(since=9e12) == []
    assert db.recover_interrupted() == 1
    e = db.get_execution(c)
    assert e.status == Status.INTERRUPTED and e.ended_at and "stopped" in e.error
    assert db.counts()[Status.SUCCESS] == 1


def test_output_truncated_and_backup(tmp_path):
    db = Database(tmp_path / "x.db")
    e = db.start_execution(1, "A", "manual")
    db.finish_execution(e, Status.SUCCESS, "x" * 100000)
    assert len(db.get_execution(e).output) == 20000
    db.backup(tmp_path / "bk.db")
    assert Database(tmp_path / "bk.db").get_execution(e) is not None


def test_prune(tmp_path):
    db = Database(tmp_path / "x.db")
    e = db.start_execution(1, "A", "manual")
    db.finish_execution(e, Status.SUCCESS)
    db._x("UPDATE executions SET started_at=1")
    assert db.prune_executions(30) == 1


def test_wipe_removes_everything_and_resets_ids(tmp_path):
    db = Database(tmp_path / "x.db")
    t = db.create_task(make_task("a"))
    db.set_schedule(t.id, ScheduleSpec(kind="daily", time="08:30"))
    db.start_execution(t.id, "a", "manual")
    db.kv_set("k", "v")
    db.wipe()
    assert db.list_tasks() == [] and db.list_schedules() == {} and db.list_executions() == []
    assert db.kv_get("k") is None
    t2 = db.create_task(make_task("b"))
    assert t2.id == 1          # autoincrement counter was reset too
