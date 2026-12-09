"""Thread-safe bridge: core callbacks (any thread) -> Qt signals (delivered on the GUI thread)."""
from PySide6.QtCore import QObject, Signal


class Bridge(QObject):
    execution_event = Signal(str, dict)   # started | finished | pause_changed
    tasks_changed = Signal()
    settings_changed = Signal()

    def __init__(self, core):
        super().__init__()
        core.engine.add_listener(lambda ev, p: self.execution_event.emit(ev, p))
        core.tasks.add_listener(lambda: self.tasks_changed.emit())
