from __future__ import annotations

from PySide6.QtWidgets import QGridLayout, QLabel, QVBoxLayout, QWidget

from app import system_monitor
from models.execution import Status
from ui.components.widgets import Card, fmt_dt, fmt_duration, make_table, page_header, set_row
from ui.styles.theme import color


class DashboardPage(QWidget):
    def __init__(self, core, bridge):
        super().__init__()
        self.setObjectName("page")
        self.core = core
        lay = QVBoxLayout(self); lay.setContentsMargins(24, 20, 24, 20); lay.setSpacing(14)
        lay.addWidget(page_header("Dashboard", "Everything DeskPilot is doing, at a glance."))
        grid = QGridLayout(); grid.setSpacing(12)
        self.c_status = Card("Application status"); self.c_auto = Card("Automation")
        self.c_tasks = Card("Configured tasks"); self.c_ok = Card("Successful executions")
        self.c_fail = Card("Failed executions"); self.c_next = Card("Next scheduled task")
        for i, c in enumerate([self.c_status, self.c_auto, self.c_next, self.c_tasks, self.c_ok, self.c_fail]):
            grid.addWidget(c, i // 3, i % 3)
        lay.addLayout(grid)
        lay.addWidget(QLabel("Recent activity"))
        self.table = make_table(["Task", "Started", "Duration", "Status", "Trigger"])
        lay.addWidget(self.table, 1)
        self.footer = QLabel(""); self.footer.setObjectName("muted"); lay.addWidget(self.footer)
        bridge.execution_event.connect(lambda *_: self.refresh())
        bridge.tasks_changed.connect(self.refresh)
        bridge.settings_changed.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        core, theme = self.core, self.core.settings.get().theme
        s = core.settings.get()
        running = core.engine.running_count()
        tasks = core.tasks.list()
        counts = core.db.counts()
        self.c_status.set("Running", "Scheduler active" if not s.paused else "Scheduler idle (paused)",
                          color(theme, "ok"))
        if s.paused:
            self.c_auto.set("Paused", "No new jobs will start", color(theme, "warn"))
        elif running:
            self.c_auto.set(f"{running} running", "Executing now", color(theme, "accent"))
        else:
            self.c_auto.set("Idle", "Waiting for schedules", color(theme, "ok"))
        enabled = sum(t.enabled for t in tasks)
        self.c_tasks.set(str(len(tasks)), f"{enabled} enabled")
        self.c_ok.set(str(counts.get(Status.SUCCESS, 0)))
        bad = counts.get(Status.FAILED, 0) + counts.get(Status.TIMEOUT, 0)
        self.c_fail.set(str(bad), "failed or timed out", color(theme, "bad") if bad else None)
        nxt = core.scheduler.next_overall()
        if nxt and not s.paused:
            t = core.db.get_task(nxt[0])
            self.c_next.set(nxt[1].strftime("%b %d, %H:%M"), t.name if t else "")
        else:
            self.c_next.set("None", "Paused" if s.paused else "No active schedules")
        rows = core.db.list_executions(limit=10)
        self.table.setRowCount(len(rows))
        for i, e in enumerate(rows):
            set_row(self.table, i, [e.task_name, fmt_dt(e.started_at), fmt_duration(e.duration),
                                    e.status, e.trigger], 3, theme)
        for c, w in enumerate([220, 170, 100, 110]):
            self.table.setColumnWidth(c, w)
        mem, threads = system_monitor.own_usage()
        self.footer.setText(f"DeskPilot uses {mem:.0f} MB RAM, {threads} threads. "
                            f"All data stays on this computer ({core.home}).")
