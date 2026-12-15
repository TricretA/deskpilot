import pytest

from automation import screen_automation as sa
from automation.base import AutomationError, Cancelled
from models.task import Task
from tests.test_automation import ctx


class FakeBackend:
    def __init__(self, found_after=0, size=(1920, 1080)):
        self.log, self._size, self.calls, self.found_after = [], size, 0, found_after
        self.win_ok = True

    def size(self): return self._size
    def move(self, x, y, d): self.log.append(("move", x, y, d))
    def click(self, x, y, b, n, d): self.log.append(("click", x, y, b, n))
    def write(self, t, i): self.log.append(("write", t, i))
    def press(self, k, n): self.log.append(("press", k, n))
    def hotkey(self, keys): self.log.append(("hotkey", tuple(keys)))
    def scroll(self, a): self.log.append(("scroll", a))
    def screenshot(self, p): self.log.append(("shot", str(p)))
    def focus_window(self, t): self.log.append(("focus", t)); return self.win_ok
    def locate(self, img, conf):
        self.calls += 1
        return (100, 200) if self.calls > self.found_after else None


@pytest.fixture
def fake(monkeypatch):
    fb = FakeBackend()
    monkeypatch.setattr(sa, "_backend_factory", lambda: fb)
    return fb


def stask(steps, **cfg):
    return Task(name="s", type="screen", config={"steps": steps, "countdown_seconds": 0, "step_delay": 0,
                                                 "cell_delay": 0, "move_duration": 0.5, **cfg})


def test_steps_translate_to_real_input_calls(fake):
    c = ctx()
    sa.run(stask([{"action": "click", "x": 10, "y": 20}, {"action": "type", "text": "hello"},
                  {"action": "hotkey", "keys": "Ctrl+S"}, {"action": "press", "keys": "Enter", "times": 2},
                  {"action": "double_click", "x": 5, "y": 6}, {"action": "right_click"},
                  {"action": "scroll", "amount": -3}, {"action": "move", "x": 1, "y": 2},
                  {"action": "screenshot", "path": "/tmp/x.png"}, {"action": "note", "text": "hi"}],
                 type_interval=0.1), c)
    assert fake.log == [("click", 10, 20, "left", 1), ("write", "hello", 0.1), ("hotkey", ("ctrl", "s")),
                        ("press", "enter", 2), ("click", 5, 6, "left", 2), ("click", None, None, "right", 1),
                        ("scroll", -3), ("move", 1, 2, 0.5), ("shot", str(__import__("pathlib").Path("/tmp/x.png")))]
    assert "NOTE: hi" in c.output()


def test_type_table_uses_tab_between_cells_then_left_and_down_to_start_the_next_row(fake):
    """Regression test: the row break must NOT be a bare Enter. Some spreadsheet apps (unlike Excel) don't
    return the cursor to the row's starting column after Tab+Enter, which causes a diagonal drift. Explicit
    Left-then-Down avoids depending on that app-specific behaviour at all."""
    sa.run(stask([{"action": "type_table", "rows": [["a", 1, "=B1*2"], ["b", 2, None]]}]), ctx())
    keys = [e[:2] for e in fake.log]
    assert keys == [("write", "a"), ("press", "tab"), ("write", "1"), ("press", "tab"), ("write", "=B1*2"),
                    ("press", "left"), ("press", "down"),
                    ("write", "b"), ("press", "tab"), ("write", "2"), ("press", "tab"),
                    ("press", "left"), ("press", "down")]
    lefts = [e for e in fake.log if e[0] == "press" and e[1] == "left"]
    assert all(e[2] == 2 for e in lefts)   # left exactly (columns - 1), whatever the row width


def test_type_table_single_column_skips_the_left_press(fake):
    sa.run(stask([{"action": "type_table", "rows": [["only"], ["one"]]}]), ctx())
    keys = [e[:2] for e in fake.log]
    assert keys == [("write", "only"), ("press", "down"), ("write", "one"), ("press", "down")]


def test_type_table_from_csv(fake, tmp_path):
    p = tmp_path / "d.csv"; p.write_text("x,y\n1,2\n")
    sa.run(stask([{"action": "type_table", "path": str(p)}]), ctx())
    assert [e[1] for e in fake.log if e[0] == "write"] == ["x", "y", "1", "2"]


def test_pacing_is_fixed_not_random(fake, monkeypatch):
    sleeps = []
    monkeypatch.setattr(sa, "_sleep", lambda c, s: sleeps.append(s))
    sa.run(stask([{"action": "note", "text": "a"}] * 4, step_delay=1.5, countdown_seconds=3), ctx())
    assert sleeps == [3, 1.5, 1.5, 1.5, 1.5]            # countdown, then identical pause after every step


def test_cancel_stops_mid_table(fake):
    c = ctx()
    orig = fake.write
    def write(t, i):
        orig(t, i)
        if len([e for e in fake.log if e[0] == "write"]) == 3:
            c.cancel.set()
    fake.write = write
    with pytest.raises(Cancelled):
        sa.run(stask([{"action": "type_table", "rows": [["1", "2", "3", "4"], ["5", "6", "7", "8"]]}]), c)
    assert len([e for e in fake.log if e[0] == "write"]) == 3        # stopped right away


def test_click_image_waits_then_clicks_and_times_out(fake, monkeypatch, tmp_path):
    monkeypatch.setattr(sa.time, "sleep", lambda s: None)
    fake.found_after = 2
    sa.run(stask([{"action": "click_image", "path": "btn.png"}]), ctx())
    assert fake.log[-1][:3] == ("click", 100, 200) and fake.calls == 3
    never = FakeBackend(found_after=10**9)
    monkeypatch.setattr(sa, "_backend_factory", lambda: never)
    t = [0.0]
    monkeypatch.setattr(sa.time, "monotonic", lambda: (t.__setitem__(0, t[0] + 5), t[0])[1])
    with pytest.raises(AutomationError, match="image not found"):
        sa.run(stask([{"action": "click_image", "path": "btn.png", "timeout": 1}]), ctx(timeout=10**9))


def test_offscreen_target_and_missing_window_are_clear_errors(fake):
    with pytest.raises(AutomationError, match="outside"):
        sa.run(stask([{"action": "click", "x": 5000, "y": 10}]), ctx())
    fake.win_ok = False
    with pytest.raises(AutomationError, match="no window"):
        sa.run(stask([{"action": "focus_window", "text": "Nope"}]), ctx())


def test_failsafe_is_reported_as_abort(monkeypatch):
    class FS(Exception): pass
    class B(FakeBackend):
        def failsafe_exception(self): return FS
        def write(self, t, i): raise FS()
    monkeypatch.setattr(sa, "_backend_factory", lambda: B())
    with pytest.raises(AutomationError, match="fail-safe"):
        sa.run(stask([{"action": "type", "text": "x"}]), ctx())


def test_countdown_notifies_user(fake):
    got = []
    c = ctx(); c.notify = lambda t, m: got.append(m)
    sa.run(stask([{"action": "note", "text": "x"}], countdown_seconds=1), c)
    assert got and "hands off" in got[0]


@pytest.mark.parametrize("bad", [{"action": "click", "x": 5}, {"action": "move"}, {"action": "type"},
                                 {"action": "hotkey", "keys": "ctrls"}, {"action": "scroll"}, {"action": "wait"},
                                 {"action": "click_image"}, {"action": "launch"}, {"action": "type_table"}])
def test_invalid_steps_rejected(bad):
    with pytest.raises(Exception):
        stask([bad])


def test_screen_tasks_count_as_needing_authorization():
    from app import security
    assert security.is_destructive(stask([{"action": "note", "text": "x"}]))


# ---------------------------------------------------------------- pace variation, row delay, checkpoints
def test_variation_zero_keeps_exact_pacing_and_whole_string_typing(fake, monkeypatch):
    sleeps = []
    monkeypatch.setattr(sa, "_sleep", lambda c, s: sleeps.append(s))
    sa.run(stask([{"action": "type", "text": "hello"}], type_interval=0.1, step_delay=0.5), ctx())
    assert fake.log == [("write", "hello", 0.1)] and sleeps == [0.5]


def test_variation_types_one_character_at_a_time_with_uneven_but_bounded_pauses(fake, monkeypatch):
    import random
    sleeps = []
    monkeypatch.setattr(sa, "_sleep", lambda c, s: sleeps.append(s))
    monkeypatch.setattr(sa, "_rng", random.Random(7))
    sa.run(stask([{"action": "type", "text": "abcdefghij"}], type_interval=0.2, step_delay=0,
                 type_variation=0.3), ctx())
    assert fake.log == [("write", ch, 0) for ch in "abcdefghij"]
    gaps = sleeps[:10]
    assert len(set(gaps)) > 1                                    # not a metronome
    assert all(0.2 * 0.7 - 1e-9 <= g <= 0.2 * 1.3 + 1e-9 for g in gaps)       # never beyond +/-30%


def test_variation_stays_cancellable_between_characters(fake):
    c = ctx()
    orig = fake.write
    def write(t, i):
        orig(t, i)
        if len(fake.log) == 4:
            c.cancel.set()
    fake.write = write
    with pytest.raises(Cancelled):
        sa.run(stask([{"action": "type", "text": "abcdefghij"}], type_interval=0.01, type_variation=0.5), c)
    assert len(fake.log) == 4


def test_row_delay_applies_after_every_row(fake, monkeypatch):
    sleeps = []
    monkeypatch.setattr(sa, "_sleep", lambda c, s: sleeps.append(s))
    sa.run(stask([{"action": "type_table", "rows": [["a"], ["b"], ["c"]]}], row_delay=2.5, step_delay=0), ctx())
    assert sleeps.count(2.5) == 3


def test_save_every_presses_ctrl_s_between_row_groups_but_not_after_the_last_row(fake, monkeypatch):
    monkeypatch.setattr(sa, "_sleep", lambda c, s: None)
    c = ctx()
    sa.run(stask([{"action": "type_table", "rows": [[str(i), "x"] for i in range(5)], "save_every": 2}]), c)
    saves = [i for i, e in enumerate(fake.log) if e == ("hotkey", ("ctrl", "s"))]
    rows_before = [len([e for e in fake.log[:i] if e == ("press", "down", 1)]) for i in saves]
    assert rows_before == [2, 4]                                  # after row 2 and row 4, not after the last (5)
    assert "saved (Ctrl+S)" in c.output()


def test_progress_is_logged_sparsely_for_huge_tables(fake, monkeypatch):
    monkeypatch.setattr(sa, "_sleep", lambda c, s: None)
    c = ctx()
    sa.run(stask([{"action": "type_table", "rows": [["x"]] * 120}]), c)
    lines = [l for l in c.output().splitlines() if l.strip().startswith("row ")]
    assert [l.strip().split()[1] for l in lines] == ["50/120", "100/120", "120/120"]


def test_long_runs_are_allowed_but_not_unbounded():
    Task(name="long", type="process", config={}, timeout_seconds=30 * 86400)          # 30 days
    with pytest.raises(Exception):
        Task(name="long", type="process", config={}, timeout_seconds=31 * 86400)


def test_new_timing_fields_have_safe_bounds():
    for bad in ({"type_variation": 0.9}, {"type_variation": -0.1}, {"row_delay": -1}):
        with pytest.raises(Exception):
            stask([{"action": "note", "text": "x"}], **bad)
    t = stask([{"action": "note", "text": "x"}])
    assert t.typed_config().type_variation == 0 and t.typed_config().row_delay == 0       # old tasks unchanged
