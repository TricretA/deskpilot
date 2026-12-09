import sys

import pytest

from automation import launch
from automation.base import AutomationError, TimedOut
from models.task import Task
from tests.test_automation import ctx


def ltask(**cfg):
    return Task(name="l", type="launch", config=cfg)


def test_program_wait_captures_output_and_exit_code(tmp_path):
    c = ctx()
    launch.run(ltask(mode="program", path=sys.executable, args='-c "print(41+1)"', wait=True), c)
    assert "42" in c.output()
    with pytest.raises(AutomationError, match="code 3"):
        launch.run(ltask(mode="program", path=sys.executable, args='-c "import sys; sys.exit(3)"', wait=True), ctx())


def test_program_timeout_kills_it():
    with pytest.raises(TimedOut):
        launch.run(ltask(mode="program", path=sys.executable, args='-c "import time; time.sleep(30)"', wait=True),
                   ctx(timeout=1))


def test_no_wait_returns_immediately():
    c = ctx(); launch.run(ltask(mode="program", path=sys.executable, args='-c "pass"'), c)
    assert "Started (PID" in c.output()


def test_scripts_and_wrong_mode_rejected(tmp_path):
    for bad in (dict(path="x.ps1"), dict(path="x.bat", mode="program"), dict(path="a.exe", mode="document")):
        with pytest.raises(Exception):
            ltask(**bad)
    with pytest.raises(AutomationError, match="Not found"):
        launch.run(ltask(mode="document", path=str(tmp_path / "nope.pdf")), ctx())
