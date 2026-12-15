"""Screen automation: visibly drives the mouse and keyboard to operate any desktop application.

Every step is something YOU wrote, runs at a fixed, configurable pace (slow enough to watch) and is logged.
The pointer travels a natural curved path (see screen_backend.bezier_path) instead of a straight line; the
pace of each step and the typing speed are set by you. By default every pause is exactly the number you set;
the optional 'pace variation' setting (off by default, capped at +/-60%) makes them a little uneven so a long
build does not look like a metronome. It changes nothing but how the pauses look. It can be stopped at any moment:
Cancel, Emergency stop, the tray icon's 'Stop screen automation', or by throwing the mouse into the top-left
screen corner. It has no idle/keep-awake mode and no feature aimed at defeating activity-monitoring software.
"""
from __future__ import annotations

import random
import subprocess
import time
from pathlib import Path

from automation.base import AutomationError, RunContext, expand_vars, split_args
from automation.excel_automation import read_csv
from models.task import ScreenConfig, ScreenStep, Task

_backend_factory = None   # tests replace this
_rng = random.Random()    # tests replace this to make 'type_variation' deterministic


def get_backend():
    if _backend_factory is not None:
        return _backend_factory()
    from automation.screen_backend import PyAutoGuiBackend
    return PyAutoGuiBackend()


def _sleep(ctx: RunContext, seconds: float) -> None:
    """Cancellable sleep."""
    end = time.monotonic() + seconds
    while True:
        ctx.check()
        left = end - time.monotonic()
        if left <= 0:
            return
        time.sleep(min(0.1, left))


def _vary(base: float, variation: float) -> float:
    """base seconds, uneven by up to +/-variation (a fraction). variation 0 returns base unchanged."""
    if variation <= 0 or base <= 0:
        return base
    return max(0.0, base * (1 + _rng.uniform(-variation, variation)))


def _pause(ctx: RunContext, base: float, cfg: ScreenConfig) -> None:
    if base > 0:
        _sleep(ctx, _vary(base, cfg.type_variation))


def _type(be, text: str, cfg: ScreenConfig, ctx: RunContext) -> None:
    """Types text. With pace variation 0 the backend types it in one go at the fixed interval; otherwise one
    character at a time, each followed by its own slightly different pause (and cancellable between characters)."""
    if cfg.type_variation <= 0:
        be.write(text, cfg.type_interval)
        return
    for ch in text:
        ctx.check()
        be.write(ch, 0)
        _pause(ctx, cfg.type_interval, cfg)


def _launch(step: ScreenStep, ctx: RunContext) -> None:
    from automation.launch import open_document
    p = Path(step.path).expanduser()
    if p.suffix.lower() in (".exe", ".com"):
        if not p.exists():
            raise AutomationError(f"Program not found: {p}")
        subprocess.Popen([str(p), *split_args(step.text)], stdin=subprocess.DEVNULL)
        ctx.say(f"launched {p.name}")
    elif p.exists():
        open_document(p, ctx)
    else:
        raise AutomationError(f"Not found: {p}")


def _type_table(be, step: ScreenStep, cfg: ScreenConfig, ctx: RunContext) -> int:
    """Types a grid of rows using Tab between cells. Moving to the next row does NOT rely on Enter
    returning to the row's starting column after a Tab sequence: that is a specific Excel behaviour
    that not every spreadsheet app replicates, and when it is missing each row lands one column further
    right than the last (a diagonal drift). Instead we explicitly press Left enough times to get back to
    the first column, then Down once - this only assumes ordinary arrow-key cell navigation, which is
    standard in essentially every spreadsheet grid."""
    rows = step.rows or read_csv(step.path)
    cells = 0
    for r, row in enumerate(rows):
        n = len(row)
        for c, v in enumerate(row):
            ctx.check()
            text = "" if v is None else expand_vars(str(v))
            if text:
                _type(be, text, cfg, ctx)
            cells += 1
            if c < n - 1:
                be.press("tab", 1)
            _pause(ctx, cfg.cell_delay, cfg)
        if n > 1:
            be.press("left", n - 1)
        be.press("down", 1)
        _pause(ctx, cfg.row_delay, cfg)
        done = r + 1
        if step.save_every and done % step.save_every == 0 and done < len(rows):
            # checkpoint: Ctrl+S in ready mode (the cursor has just moved, nothing is being edited) so hours of
            # typing survive a crash or a power cut. It does not move the cursor.
            be.hotkey(["ctrl", "s"])
            _sleep(ctx, 3)
            ctx.say(f"  row {done}/{len(rows)} typed - saved (Ctrl+S)")
        elif done % 50 == 0 or done == len(rows):
            ctx.say(f"  row {done}/{len(rows)} typed")
    return cells


def run(task: Task, ctx: RunContext) -> None:
    cfg: ScreenConfig = task.typed_config()
    be = get_backend()
    abort = getattr(be, "failsafe_exception", lambda: ())()
    w, h = be.size()
    ctx.say(f"Screen {w}x{h}. Fail-safe: move the mouse to the top-left corner to abort.")
    if cfg.countdown_seconds:
        ctx.notify("DeskPilot screen automation",
                   f"Starting in {cfg.countdown_seconds}s. Take your hands off the mouse and keyboard. "
                   "Tray icon > Stop screen automation, or the top-left screen corner, aborts it.")
        _sleep(ctx, cfg.countdown_seconds)
    try:
        for i, s in enumerate(cfg.steps, 1):
            ctx.check()
            a = s.action
            if s.x is not None and (s.x >= w or s.y >= h):
                raise AutomationError(f"Step {i}: position ({s.x},{s.y}) is outside the {w}x{h} screen")
            if a == "launch":
                _launch(s, ctx)
            elif a == "wait":
                _sleep(ctx, s.seconds); ctx.say(f"{i}. waited {s.seconds}s")
            elif a == "focus_window":
                if not be.focus_window(s.text):
                    raise AutomationError(f"Step {i}: no window with title containing '{s.text}'")
                ctx.say(f"{i}. focused window '{s.text}'")
            elif a == "move":
                be.move(s.x, s.y, cfg.move_duration); ctx.say(f"{i}. moved to ({s.x},{s.y})")
            elif a in ("click", "double_click", "right_click"):
                be.click(s.x, s.y, "right" if a == "right_click" else "left", 2 if a == "double_click" else s.times,
                         cfg.move_duration)
                ctx.say(f"{i}. {a} at {'(%d,%d)' % (s.x, s.y) if s.x is not None else 'current position'}")
            elif a == "click_image":
                end = time.monotonic() + s.timeout
                pos = None
                while pos is None:
                    ctx.check()
                    pos = be.locate(str(Path(s.path).expanduser()), s.confidence)
                    if pos is None:
                        if time.monotonic() > end:
                            raise AutomationError(f"Step {i}: image not found on screen within {s.timeout:g}s: {s.path}")
                        time.sleep(0.4)
                be.click(pos[0], pos[1], "left", s.times, cfg.move_duration)
                ctx.say(f"{i}. clicked image at {pos}")
            elif a == "type":
                text = expand_vars(s.text)
                _type(be, text, cfg, ctx); ctx.say(f"{i}. typed {len(text)} character(s)")
            elif a == "type_table":
                ctx.say(f"{i}. typing table...")
                n = _type_table(be, s, cfg, ctx); ctx.say(f"{i}. typed {n} cell(s)")
            elif a == "press":
                be.press(s.keys.lower(), s.times); ctx.say(f"{i}. pressed {s.keys} x{s.times}")
            elif a == "hotkey":
                for _ in range(s.times):
                    ctx.check(); be.hotkey([k.strip().lower() for k in s.keys.split("+")]); _sleep(ctx, 0.15)
                ctx.say(f"{i}. hotkey {s.keys} x{s.times}")
            elif a == "scroll":
                be.scroll(s.amount); ctx.say(f"{i}. scrolled")
            elif a == "screenshot":
                be.screenshot(Path(expand_vars(s.path)).expanduser()); ctx.say(f"{i}. screenshot -> {s.path}")
            elif a == "note":
                ctx.say(f"{i}. NOTE: {s.text}")
            if a != "wait":
                _sleep(ctx, cfg.step_delay)
    except Exception as e:
        if abort and isinstance(e, abort):
            raise AutomationError("Aborted by fail-safe (mouse moved to the top-left corner)") from None
        raise
