from __future__ import annotations

from datetime import datetime, time, timedelta

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDateEdit, QHBoxLayout, QLabel, QPlainTextEdit,
                               QPushButton, QVBoxLayout, QWidget)

from models.execution import Status
from ui.components.widgets import fmt_dt, fmt_duration, make_table, page_header, set_row


class HistoryPage(QWidget):
    def __init__(self, core, bridge):
        super().__init__()
        self.setObjectName("page"); self.core = core
        lay = QVBoxLayout(self); lay.setContentsMargins(24, 20, 24, 20); lay.setSpacing(12)
        lay.addWidget(page_header("Execution History", "Every run is recorded, including failures."))
        bar = QHBoxLayout()
        self.task = QComboBox(); self.task.setMinimumWidth(180)
        self.status = QComboBox(); self.status.addItem("All statuses", None)
        for s in Status.ALL: self.status.addItem(s.title(), s)
        self.use_from = QCheckBox("From"); self.d_from = QDateEdit(QDate.currentDate().addDays(-7)); self.d_from.setCalendarPopup(True)
        self.use_to = QCheckBox("To"); self.d_to = QDateEdit(QDate.currentDate()); self.d_to.setCalendarPopup(True)
        reset = QPushButton("Reset filters"); reset.clicked.connect(self.reset)
        for w in (QLabel("Task"), self.task, QLabel("Status"), self.status, self.use_from, self.d_from,
                  self.use_to, self.d_to, reset): bar.addWidget(w)
        bar.addStretch(1); lay.addLayout(bar)
        self.table = make_table(["Task", "Started", "Ended", "Duration", "Status", "Trigger"])
        self.table.itemSelectionChanged.connect(self._detail)
        lay.addWidget(self.table, 3)
        self.detail = QPlainTextEdit(); self.detail.setReadOnly(True)
        self.detail.setPlaceholderText("Select a run to see its output and error details.")
        lay.addWidget(self.detail, 2)
        self.count = QLabel(""); self.count.setObjectName("muted"); lay.addWidget(self.count)
        for sig in (self.task.currentIndexChanged, self.status.currentIndexChanged, self.use_from.toggled,
                    self.use_to.toggled, self.d_from.dateChanged, self.d_to.dateChanged):
            sig.connect(lambda *_: self.refresh(False))
        bridge.execution_event.connect(lambda *_: self.refresh())
        self.refresh()

    def reset(self) -> None:
        self.task.setCurrentIndex(0); self.status.setCurrentIndex(0)
        self.use_from.setChecked(False); self.use_to.setChecked(False)

    def _reload_tasks(self) -> None:
        names = self.core.db.execution_task_names()
        cur = self.task.currentData()
        self.task.blockSignals(True); self.task.clear(); self.task.addItem("All tasks", None)
        for n in names: self.task.addItem(n, n)
        i = self.task.findData(cur); self.task.setCurrentIndex(max(0, i)); self.task.blockSignals(False)

    def refresh(self, reload_names: bool = True) -> None:
        if reload_names: self._reload_tasks()
        since = datetime.combine(self.d_from.date().toPython(), time.min).timestamp() if self.use_from.isChecked() else None
        until = (datetime.combine(self.d_to.date().toPython(), time.min) + timedelta(days=1)).timestamp() \
            if self.use_to.isChecked() else None
        rows = self.core.db.list_executions(self.task.currentData(), self.status.currentData(), since, until, 500)
        theme = self.core.settings.get().theme
        self.table.setRowCount(len(rows))
        for i, e in enumerate(rows):
            set_row(self.table, i, [e.task_name, fmt_dt(e.started_at), fmt_dt(e.ended_at), fmt_duration(e.duration),
                                    e.status, e.trigger], 4, theme, user_data=e.id)
        for c, w in enumerate([200, 160, 160, 90, 100]): self.table.setColumnWidth(c, w)
        self.count.setText(f"{len(rows)} execution(s) shown (max 500)")
        self._detail()

    def _detail(self) -> None:
        r = self.table.currentRow()
        if r < 0: self.detail.clear(); return
        e = self.core.db.get_execution(self.table.item(r, 0).data(Qt.ItemDataRole.UserRole))
        if not e: return
        text = f"{e.task_name}  [{e.status}]  trigger: {e.trigger}\n"
        if e.error: text += f"\nERROR: {e.error}\n"
        text += f"\n{e.output or '(no output)'}"
        self.detail.setPlainText(text)
