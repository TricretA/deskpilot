import pytest
from pydantic import ValidationError

from models.task import Task
from tests.conftest import make_task


def test_create_update_delete_toggle(core):
    t = core.tasks.create(make_task("one", description="d"))
    assert [x.name for x in core.tasks.list()] == ["one"]
    t.name = "renamed"; t.timeout_seconds = 10
    core.tasks.update(t)
    got = core.tasks.get(t.id)
    assert got.name == "renamed" and got.timeout_seconds == 10
    core.tasks.set_enabled(t.id, False)
    assert core.tasks.get(t.id).enabled is False
    core.tasks.delete(t.id)
    assert core.tasks.list() == []


def test_notifies_listeners(core):
    hits = []
    core.tasks.add_listener(lambda: hits.append(1))
    t = core.tasks.create(make_task("n"))
    core.tasks.delete(t.id)
    assert len(hits) == 2


def test_update_missing_task_raises(core):
    with pytest.raises(ValueError):
        core.tasks.update(Task(id=999, name="x", type="process", config={}))


def test_cannot_delete_running_task(core):
    t = core.tasks.create(make_task("r"))
    core.tasks.is_running = lambda _id: True
    with pytest.raises(ValueError):
        core.tasks.delete(t.id)
