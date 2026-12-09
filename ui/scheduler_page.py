from __future__ import annotations

from datetime import datetime, timedelta

from PySide6.QtCore import QDateTime, QTime, Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDateTimeEdit, QDialog, QDialogButtonBox, QFormLayout,
                               QGroupBox, QHBoxLayout, QLabel, QMessageBox, QPushButton, QSpinBox,
                               QTimeEdit, QVBoxLayout, QWidget)
from pydantic import ValidationError

from app.scheduler import compute_next
from models.schedule import WEEKDAYS, ScheduleSpec
from ui.components.widgets import make_table, page_header, set_row


FMT = "yyyy-MM-dd HH:mm"


def _qdt(d: datetime) -> QDateTime:
    return QDateTime(d.year, d.month, d.day, d.hour, d.minute, 0)


def _py(q: QDateTime) -> datetime:
    return q.toPython().replace(second=0, microsecond=0, tzinfo=None)


class ScheduleDialog(QDialog):
    UNITS = [("minutes", 1), ("hours", 60), ("days", 1440)]

    def __init__(self, parent, task_name: str, spec: ScheduleSpec | None):
        super().__init__(parent)
        self.setWindowTitle(f"Schedule: {task_name}"); self.setMinimumWidth(480)
        lay = QVBoxLayout(self); self.form = QFormLayout(); lay.addLayout(self.form)
        self.kind = QComboBox()
        for k, l in [("once", "One time"), ("daily", "Daily"), ("weekly", "Weekly"), ("interval", "Custom interval")]:
            self.kind.addItem(l, k)
        soon = datetime.now().replace(second=0, microsecond=0) + timedelta(hours=1)
        self.run_at = QDateTimeEdit(_qdt(soon)); self.run_at.setCalendarPopup(True); self.run_at.setDisplayFormat(FMT)
        self.time = QTimeEdit(QTime(9, 0))
        self.days = [QCheckBox(d.title()) for d in WEEKDAYS]
        dl = QHBoxLayout(); [dl.addWidget(c) for c in self.days]
        self.days_w = QWidget(); self.days_w.setLayout(dl); dl.setContentsMargins(0, 0, 0, 0)
        self.every = QSpinBox(); self.every.setRange(1, 100000); self.every.setValue(30)
        self.unit = QComboBox(); self.unit.addItems([u for u, _ in self.UNITS])
        il = QHBoxLayout(); il.addWidget(self.every); il.addWidget(self.unit); il.setContentsMargins(0, 0, 0, 0)
        self.every_w = QWidget(); self.every_w.setLayout(il)
        self.form.addRow("Repeat", self.kind); self.form.addRow("Run at", self.run_at)
        self.form.addRow("Time", self.time); self.form.addRow("Days", self.days_w)
        self.form.addRow("Every", self.every_w)
        win = QGroupBox("Active window (optional)"); wl = QFormLayout(win)
        self.use_start = QCheckBox("Start on"); self.start = QDateTimeEdit(_qdt(soon)); self.start.setCalendarPopup(True); self.start.setDisplayFormat(FMT)
        self.use_end = QCheckBox("End on"); self.end = QDateTimeEdit(_qdt(soon + timedelta(days=30))); self.end.setCalendarPopup(True); self.end.setDisplayFormat(FMT)
        wl.addRow(self.use_start, self.start); wl.addRow(self.use_end, self.end)
        lay.addWidget(win)
        self.enabled = QCheckBox("Schedule enabled"); self.enabled.setChecked(True); lay.addWidget(self.enabled)
        self.preview = QLabel(""); self.preview.setObjectName("muted"); lay.addWidget(self.preview)
        self.bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        self.bb.accepted.connect(self._ok); self.bb.rejected.connect(self.reject); lay.addWidget(self.bb)
        if spec: self._load(spec)
        else: self.days[datetime.now().weekday()].setChecked(True)
        for sig in (self.kind.currentIndexChanged, self.run_at.dateTimeChanged, self.time.timeChanged,
                    self.every.valueChanged, self.unit.currentIndexChanged, self.start.dateTimeChanged,
                    self.end.dateTimeChanged, self.use_start.toggled, self.use_end.toggled, self.enabled.toggled,
                    *[c.toggled for c in self.days]):
            sig.connect(self._update)
        self._update()

    def _load(self, s: ScheduleSpec) -> None:
        self.kind.setCurrentIndex(self.kind.findData(s.kind)); self.enabled.setChecked(s.enabled)
        if s.run_at: self.run_at.setDateTime(_qdt(s.run_at))
        h, m = map(int, s.time.split(":")); self.time.setTime(QTime(h, m))
        for i, c in enumerate(self.days): c.setChecked(i in s.weekdays)
        for i in range(len(self.UNITS) - 1, -1, -1):
            if s.interval_minutes % self.UNITS[i][1] == 0:
                self.unit.setCurrentIndex(i); self.every.setValue(s.interval_minutes // self.UNITS[i][1]); break
        if s.start_date: self.use_start.setChecked(True); self.start.setDateTime(_qdt(s.start_date))
        if s.end_date: self.use_end.setChecked(True); self.end.setDateTime(_qdt(s.end_date))

    def spec(self) -> ScheduleSpec:
        k = self.kind.currentData()
        return ScheduleSpec(
            kind=k, enabled=self.enabled.isChecked(), run_at=_py(self.run_at.dateTime()),
            time=self.time.time().toString("HH:mm"),
            weekdays=[i for i, c in enumerate(self.days) if c.isChecked()],
            interval_minutes=self.every.value() * self.UNITS[self.unit.currentIndex()][1],
            start_date=_py(self.start.dateTime()) if self.use_start.isChecked() else None,
            end_date=_py(self.end.dateTime()) if self.use_end.isChecked() else None)

    def _update(self, *_) -> None:
        k = self.kind.currentData()
        for w, show in [(self.run_at, k == "once"), (self.time, k in ("daily", "weekly")),
                        (self.days_w, k == "weekly"), (self.every_w, k == "interval")]:
            self.form.setRowVisible(w, show)
        try:
            nxt = compute_next(self.spec())
            self.preview.setText(f"Next run: {nxt:%A %Y-%m-%d %H:%M}" if nxt else "This schedule will not run again.")
            self.bb.button(QDialogButtonBox.StandardButton.Save).setEnabled(True)
        except ValidationError as e:
            self.preview.setText(e.errors()[0]["msg"].replace("Value error, ", ""))
            self.bb.button(QDialogButtonBox.StandardButton.Save).setEnabled(False)

    def _ok(self) -> None:
        try: self.result_spec = self.spec()
        except ValidationError as e:
            QMessageBox.warning(self, "Invalid schedule", e.errors()[0]["msg"]); return
        self.accept()


class SchedulerPage(QWidget):
    def __init__(self, core, bridge):
        super().__init__()
        self.setObjectName("page"); self.core = core
        lay = QVBoxLayout(self); lay.setContentsMargins(24, 20, 24, 20); lay.setSpacing(12)
        lay.addWidget(page_header("Scheduler", "Times use this computer's local timezone."))
        bar = QHBoxLayout()
        self.b_edit = QPushButton("Edit schedule…"); self.b_edit.setObjectName("primary")
        self.b_toggle = QPushButton("Enable/Disable"); self.b_clear = QPushButton("Remove schedule")
        self.b_test = QPushButton("Test: run in 1 minute"); self.b_test.setToolTip("Schedules this task once, a minute from now, so you can watch the scheduler work")
        self.b_test.clicked.connect(self.test_in_one_minute)
        self.b_edit.clicked.connect(self.edit); self.b_toggle.clicked.connect(self.toggle); self.b_clear.clicked.connect(self.clear)
        for b in (self.b_edit, self.b_toggle, self.b_clear, self.b_test): bar.addWidget(b)
        bar.addStretch(1); lay.addLayout(bar)
        self.table = make_table(["Task", "Schedule", "Next run", "Schedule state"])
        self.table.itemSelectionChanged.connect(self._sel)
        self.table.doubleClicked.connect(lambda *_: self.edit())
        lay.addWidget(self.table, 1)
        bridge.tasks_changed.connect(self.refresh)
        bridge.execution_event.connect(lambda *_: self.refresh())
        bridge.settings_changed.connect(self.refresh)
        self.refresh()

    def _tid(self) -> int | None:
        r = self.table.currentRow()
        return self.table.item(r, 0).data(Qt.ItemDataRole.UserRole) if r >= 0 else None

    def _sel(self) -> None:
        tid = self._tid()
        has = tid is not None and self.core.db.get_schedule(tid) is not None
        self.b_edit.setEnabled(tid is not None); self.b_test.setEnabled(tid is not None); self.b_toggle.setEnabled(has); self.b_clear.setEnabled(has)

    def refresh(self) -> None:
        keep = self._tid()
        tasks = self.core.tasks.list(); scheds = self.core.db.list_schedules()
        paused = self.core.settings.get().paused
        self.table.setRowCount(len(tasks))
        for i, t in enumerate(tasks):
            sp = scheds.get(t.id)
            nxt = self.core.scheduler.next_run(t.id)
            if not sp: state = "Not scheduled"
            elif not sp.enabled: state = "Schedule off"
            elif not t.enabled: state = "Task disabled"
            elif paused: state = "Paused globally"
            elif nxt is None: state = "Finished"
            else: state = "Active"
            set_row(self.table, i, [t.name, sp.describe() if sp else "-",
                                    f"{nxt:%Y-%m-%d %H:%M}" if nxt else "-", state], user_data=t.id)
            if keep == t.id: self.table.selectRow(i)
        for c, w in enumerate([220, 260, 160]): self.table.setColumnWidth(c, w)
        self._sel()

    def edit(self) -> None:
        tid = self._tid()
        if tid is None: return
        t = self.core.tasks.get(tid)
        d = ScheduleDialog(self, t.name, self.core.db.get_schedule(tid))
        if d.exec(): self.core.tasks.set_schedule(tid, d.result_spec)

    def toggle(self) -> None:
        tid = self._tid(); sp = self.core.db.get_schedule(tid) if tid else None
        if sp:
            sp.enabled = not sp.enabled; self.core.tasks.set_schedule(tid, sp)

    def clear(self) -> None:
        tid = self._tid()
        if tid: self.core.tasks.clear_schedule(tid)

    def test_in_one_minute(self) -> None:
        tid = self._tid()
        if tid is None: return
        when = (datetime.now() + timedelta(minutes=1)).replace(microsecond=0)
        if self.core.db.get_schedule(tid) and QMessageBox.question(
                self, "Replace schedule", "This replaces the task's current schedule with a one-time run in 1 minute. Continue?") \
                != QMessageBox.StandardButton.Yes:
            return
        self.core.tasks.set_schedule(tid, ScheduleSpec(kind="once", run_at=when))
        QMessageBox.information(self, "Scheduled", f"The task will run at {when:%H:%M:%S}.\nWatch Dashboard / Execution History (trigger: schedule).")
