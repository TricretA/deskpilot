"""Real mouse/keyboard control (pyautogui). Imported lazily so DeskPilot starts without a display."""
from __future__ import annotations

import math
import os
import random
import time
from pathlib import Path

from automation.base import AutomationError


def bezier_path(x0: float, y0: float, x1: float, y1: float, steps: int, rng: random.Random) -> list[tuple[int, int]]:
    """Points along a single curved path from (x0,y0) to (x1,y1): a smooth, bowed line like a hand
    guiding a mouse, rather than a ruler-straight one. Pure and deterministic given a seeded Random,
    so it is unit-testable without a display; `rng` makes the bow's side and size vary from move to move."""
    dist = math.hypot(x1 - x0, y1 - y0)
    if dist < 2 or steps < 2:
        return [(round(x1), round(y1))]
    mx, my = (x0 + x1) / 2, (y0 + y1) / 2
    perp_x, perp_y = -(y1 - y0), (x1 - x0)
    norm = math.hypot(perp_x, perp_y) or 1.0
    bow = rng.uniform(0.08, 0.22) * dist * rng.choice((-1, 1))
    cx, cy = mx + perp_x / norm * bow, my + perp_y / norm * bow
    pts = []
    for i in range(1, steps + 1):
        t = i / steps
        ix = (1 - t) ** 2 * x0 + 2 * (1 - t) * t * cx + t ** 2 * x1
        iy = (1 - t) ** 2 * y0 + 2 * (1 - t) * t * cy + t ** 2 * y1
        pts.append((round(ix), round(iy)))
    pts[-1] = (round(x1), round(y1))   # always land exactly on target, whatever rounding did along the way
    return pts


class PyAutoGuiBackend:
    """Visible, scripted input: the pointer really glides across the screen on a natural curved path, and
    keys are really pressed.

    Safety: pyautogui's fail-safe is ON. Slam the mouse into the top-left corner of the screen to abort
    immediately (DeskPilot also stops on Cancel / Emergency stop / the tray's 'Stop screen automation')."""

    def __init__(self):
        import sys
        sys.modules.setdefault("mouseinfo", None)   # pyautogui's optional GUI helper calls sys.exit() without tkinter
        try:
            import pyautogui
        except SystemExit:
            raise AutomationError("pyautogui could not start (missing optional GUI dependency)") from None
        except ImportError:
            raise AutomationError("Screen automation needs the 'pyautogui' package (included in the Windows release)") from None
        except Exception as e:  # e.g. no display
            raise AutomationError(f"No screen available for automation: {e}") from None
        self.g = pyautogui
        pyautogui.FAILSAFE = True
        pyautogui.PAUSE = 0          # DeskPilot controls all pacing itself
        self._rng = random.Random()  # unseeded: the curve's shape varies naturally from one move to the next

    def size(self): return tuple(self.g.size())
    def position(self): return tuple(self.g.position())

    def move(self, x, y, duration):
        x0, y0 = self.position()
        dist = math.hypot(x - x0, y - y0)
        steps = max(6, min(50, int(dist / 15) + 6))
        pts = bezier_path(x0, y0, x, y, steps, self._rng)
        per_step = duration / max(1, len(pts))
        start = time.monotonic()
        for i, (ix, iy) in enumerate(pts, 1):
            self.g.moveTo(ix, iy)
            target = start + per_step * i
            remaining = target - time.monotonic()
            if remaining > 0:
                time.sleep(remaining)

    def click(self, x, y, button, clicks, duration):
        if x is not None:
            self.move(x, y, duration)
        self.g.click(button=button, clicks=clicks, interval=0.12)

    def write(self, text, interval): self.g.write(text, interval=interval)
    def press(self, key, presses): self.g.press(key, presses=presses, interval=0.1)
    def hotkey(self, keys): self.g.hotkey(*keys)
    def scroll(self, amount): self.g.scroll(amount)

    def locate(self, image, confidence):
        try:
            try:
                box = self.g.locateCenterOnScreen(image, confidence=confidence)
            except NotImplementedError:             # no OpenCV installed: exact-match search
                box = self.g.locateCenterOnScreen(image)
        except self.g.ImageNotFoundException:
            return None
        return None if box is None else (int(box.x), int(box.y))

    def screenshot(self, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.g.screenshot(str(path))

    def focus_window(self, title) -> bool:
        if os.name != "nt":
            raise AutomationError("focus_window is only supported on Windows")
        import pygetwindow
        wins = [w for w in pygetwindow.getWindowsWithTitle(title) if w.title]
        if not wins:
            return False
        w = wins[0]
        if w.isMinimized:
            w.restore()
        w.activate()
        return True

    def failsafe_exception(self):
        return self.g.FailSafeException
