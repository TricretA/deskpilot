import threading
import time

import pytest

from app.application import DeskPilotCore
from models.task import Task


@pytest.fixture
def core(tmp_path):
    c = DeskPilotCore(tmp_path / "home", console_log=False)
    c.start()
    yield c
    c.shutdown()


def wait_for(cond, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.02)
    return False


def make_task(name="t", **kw):
    kw.setdefault("type", "file")
    kw.setdefault("config", {"operation": "duplicates", "source": "/tmp"})
    return Task(name=name, **kw)
