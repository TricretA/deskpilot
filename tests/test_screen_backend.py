"""Tests for the real-input backend: the curved mouse path (pure, no display needed) and its use of pyautogui."""
import math
import random
import time
import types

import pytest

from automation.base import AutomationError
from automation.screen_backend import bezier_path


def test_path_lands_exactly_on_target():
    rng = random.Random(1)
    pts = bezier_path(0, 0, 500, 300, 24, rng)
    assert pts[-1] == (500, 300)
    assert len(pts) == 24


def test_path_is_curved_not_a_straight_line():
    rng = random.Random(2)
    pts = bezier_path(0, 0, 400, 0, 20, rng)
    # a straight horizontal line would keep every y at 0; a bowed curve does not
    assert any(y != 0 for _, y in pts)


def test_path_shape_varies_between_calls_but_is_reproducible_with_a_seed():
    a = bezier_path(10, 10, 600, 400, 30, random.Random(42))
    b = bezier_path(10, 10, 600, 400, 30, random.Random(42))
    c = bezier_path(10, 10, 600, 400, 30, random.Random(43))
    assert a == b            # same seed -> identical path (testable, no flakiness)
    assert a != c            # different seed -> a different bow


def test_short_hop_and_degenerate_cases():
    rng = random.Random(1)
    assert bezier_path(5, 5, 5, 5, 10, rng) == [(5, 5)]      # zero distance
    assert bezier_path(0, 0, 1, 0, 10, rng) == [(1, 0)]      # sub-threshold distance
    assert bezier_path(0, 0, 100, 0, 1, rng) == [(100, 0)]   # too few steps to bother curving


class FakeG:
    """Stand-in for the pyautogui module."""
    FailSafeException = RuntimeError

    def __init__(self):
        self.calls = []
        self._pos = (0, 0)

    def size(self): return (1920, 1080)
    def position(self): return self._pos
    def moveTo(self, x, y, **kw): self._pos = (x, y); self.calls.append(("moveTo", x, y))


@pytest.fixture
def backend(monkeypatch):
    import automation.screen_backend as sb
    monkeypatch.setitem(__import__("sys").modules, "mouseinfo", None)
    fake = FakeG()
    monkeypatch.setitem(__import__("sys").modules, "pyautogui", fake)
    be = sb.PyAutoGuiBackend()
    be._rng = random.Random(7)   # deterministic for the test
    return be, fake


def test_backend_move_follows_a_curved_multi_point_path_and_arrives_on_time(backend, monkeypatch):
    be, fake = backend
    monkeypatch.setattr(time, "sleep", lambda s: None)
    be.move(300, 0, 0.5)
    moves = [(x, y) for _, x, y in fake.calls]
    assert len(moves) >= 6                 # several intermediate points, not one jump
    assert moves[-1] == (300, 0)            # still lands exactly on target
    assert any(y != 0 for _, y in moves)    # path bowed away from the straight line


def test_pyautogui_missing_optional_dependency_gives_a_clear_error(monkeypatch):
    import sys
    import automation.screen_backend as sb
    monkeypatch.setitem(sys.modules, "pyautogui", None)
    monkeypatch.delitem(sys.modules, "mouseinfo", raising=False)
    with pytest.raises(AutomationError):
        sb.PyAutoGuiBackend()
