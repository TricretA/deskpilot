"""Real mouse/keyboard control (pyautogui). Imported lazily so DeskPilot starts without a display."""
from __future__ import annotations

import os
from pathlib import Path

from automation.base import AutomationError


class PyAutoGuiBackend:
    """Visible, scripted input: the pointer really glides across the screen and keys are really pressed.

    Safety: pyautogui's fail-safe is ON. Slam the mouse into the top-left corner of the screen to abort
    immediately (DeskPilot also stops on Cancel / Emergency stop / the on-screen STOP button)."""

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

    def size(self): return tuple(self.g.size())
    def position(self): return tuple(self.g.position())
    def move(self, x, y, duration): self.g.moveTo(x, y, duration=duration, tween=self.g.easeInOutQuad)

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
