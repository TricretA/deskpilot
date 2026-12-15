from __future__ import annotations

import json

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout,
                               QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QSpinBox,
                               QVBoxLayout, QWidget)
from pydantic import ValidationError

from app import security, system_monitor
from app.execution_engine import ExecutionRefused
from models.task import TYPE_LABELS, Task
from ui import examples
from ui.components.form import ConfigForm
from ui.components.widgets import make_table, page_header, set_row


def _err(e: Exception) -> str:
    if isinstance(e, ValidationError):
        return "\n".join(f"• {'.'.join(str(x) for x in er['loc'])}: {er['msg']}".replace("Value error, ", "")
                         for er in e.errors())
    return str(e)


class TaskDialog(QDialog):
    def __init__(self, parent, task: Task | None = None):
        super().__init__(parent)
        self.setWindowTitle("Edit task" if task else "New task")
        self.setMinimumWidth(560)
        self.task = task
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.example = QComboBox()
        self.example.setToolTip("Fill the form with a ready-made example you can edit")
        self.examples = examples.build_examples()
        self.example.addItem("— choose an example to start from —", None)
        for t, lst in self.examples.items():
            for e in lst:
                self.example.addItem(f"{TYPE_LABELS[t]}: {e['title']}", (t, e))
        if not task:
            form.addRow("Example", self.example)
            self.example.currentIndexChanged.connect(self._load_example)
        self.name = QLineEdit(task.name if task else "")
        self.desc = QLineEdit(task.description if task else "")
        self.type = QComboBox()
        for k, v in TYPE_LABELS.items():
            self.type.addItem(v, k)
        self.timeout = QSpinBox(); self.timeout.setRange(1, 2_592_000); self.timeout.setSuffix(" s")
        self.timeout.setValue(task.timeout_seconds if task else 300)
        self.enabled = QCheckBox("Enabled"); self.enabled.setChecked(task.enabled if task else True)
        self.auth = QCheckBox("Authorize scheduled (unattended) changes")
        self.auth.setChecked(task.authorized if task else False)
        self.auth.setToolTip("Lets scheduled runs move/rename files, end processes or submit forms without asking.\nManual runs always ask for confirmation first.")
        form.addRow("Name", self.name); form.addRow("Description", self.desc)
        form.addRow("Type", self.type); form.addRow("Timeout", self.timeout)
        form.addRow("", self.enabled); form.addRow("", self.auth)
        lay.addLayout(form)
        self.holder = QVBoxLayout(); lay.addLayout(self.holder)
        self.form: ConfigForm | None = None
        self.type.currentIndexChanged.connect(lambda: self._build_form({}))
        if task:
            self.type.setCurrentIndex(self.type.findData(task.type))
            self.type.setEnabled(False)
        self._build_form(task.config if task else {})
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self._save); bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _load_example(self) -> None:
        data = self.example.currentData()
        if not data:
            return
        ttype, e = data
        if e.get("ensure"):
            examples.ensure_files(e["ensure"])
        self.type.setCurrentIndex(self.type.findData(ttype))
        self.name.setText(e["name"]); self.desc.setText(e["description"])
        self.timeout.setValue(e.get("timeout", 300))
        e = {**e, "config": {k: v for k, v in e["config"].items() if k != "timeout"}}
        self.form.set_values(e["config"])
        if e.get("ensure") == "scripts":
            QMessageBox.information(self, "Sample script created",
                                    f"Sample scripts were created in:\n{examples.scripts_dir()}\n\n"
                                    "Before this task can run, approve the script in Settings > Approved scripts.")

    def _build_form(self, cfg: dict) -> None:
        if self.form:
            self.holder.removeWidget(self.form); self.form.deleteLater()
        self.form = ConfigForm(self.type.currentData())
        self.form.set_values(cfg)
        self.holder.addWidget(self.form)

    def _save(self) -> None:
        try:
            self.result_task = Task(
                id=self.task.id if self.task else None, name=self.name.text(),
                description=self.desc.text(), type=self.type.currentData(), config=self.form.values(),
                enabled=self.enabled.isChecked(), timeout_seconds=self.timeout.value(),
                authorized=self.auth.isChecked())
        except (ValidationError, ValueError) as e:
            QMessageBox.warning(self, "Invalid task", _err(e)); return
        self.accept()


class ProcessDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Processes"); self.resize(620, 460)
        lay = QVBoxLayout(self)
        self.table = make_table(["PID", "Name", "Memory (MB)", "User"]); lay.addWidget(self.table)
        row = QHBoxLayout()
        self.info = QLabel(""); self.info.setObjectName("muted"); row.addWidget(self.info, 1)
        r = QPushButton("Refresh"); r.clicked.connect(self.load)
        k = QPushButton("End selected process…"); k.setObjectName("danger"); k.clicked.connect(self.kill)
        row.addWidget(r); row.addWidget(k); lay.addLayout(row)
        self.load()

    def load(self) -> None:
        procs = system_monitor.list_processes(300)
        self.table.setRowCount(len(procs))
        for i, p in enumerate(procs):
            set_row(self.table, i, [str(p.pid), p.name, f"{p.rss_mb:.1f}", p.user])
        mem, thr = system_monitor.own_usage()
        self.info.setText(f"{len(procs)} processes shown (top by memory). DeskPilot: {mem:.0f} MB, {thr} threads.")

    def kill(self) -> None:
        r = self.table.currentRow()
        if r < 0:
            return
        pid, name = int(self.table.item(r, 0).text()), self.table.item(r, 1).text()
        if QMessageBox.question(self, "End process", f"End '{name}' (PID {pid})?\nUnsaved work in it may be lost.") \
                != QMessageBox.StandardButton.Yes:
            return
        try:
            system_monitor.terminate(pid)
        except Exception as e:
            QMessageBox.warning(self, "Could not end process", f"{type(e).__name__}: {e}")
        self.load()


class TasksPage(QWidget):
    def __init__(self, core, bridge):
        super().__init__()
        self.setObjectName("page"); self.core = core
        lay = QVBoxLayout(self); lay.setContentsMargins(24, 20, 24, 20); lay.setSpacing(12)
        lay.addWidget(page_header("Tasks", "Define what DeskPilot automates. Nothing runs unless you configure it."))
        bar = QHBoxLayout()
        self.btns: dict[str, QPushButton] = {}
        for key, label, fn in [("new", "New task", self.new), ("edit", "Edit", self.edit),
                               ("delete", "Delete", self.delete), ("toggle", "Enable/Disable", self.toggle),
                               ("run", "Run now", self.run), ("cancel", "Cancel run", self.cancel),
                               ("inspect", "Inspect", self.inspect), ("procs", "Processes…", self.procs),
                               ("mouse", "Mouse position…", self.mouse)]:
            b = QPushButton(label); b.clicked.connect(fn); bar.addWidget(b); self.btns[key] = b
        self.btns["new"].setObjectName("primary")
        bar.addStretch(1); lay.addLayout(bar)
        self.table = make_table(["Name", "Type", "State", "Schedule", "Description"])
        self.table.itemSelectionChanged.connect(self._sel)
        self.table.doubleClicked.connect(lambda *_: self.edit())
        lay.addWidget(self.table, 1)
        bridge.tasks_changed.connect(self.refresh)
        bridge.execution_event.connect(lambda *_: self.refresh())
        self.refresh()

    def _selected(self) -> Task | None:
        r = self.table.currentRow()
        return self.core.tasks.get(self.table.item(r, 0).data(Qt.ItemDataRole.UserRole)) if r >= 0 else None

    def _sel(self) -> None:
        t = self._selected()
        for k in ("edit", "delete", "toggle", "run", "inspect"):
            self.btns[k].setEnabled(t is not None)
        self.btns["cancel"].setEnabled(bool(t and self.core.engine.is_running(t.id)))
        if t:
            self.btns["toggle"].setText("Disable" if t.enabled else "Enable")

    def refresh(self) -> None:
        keep = self._selected()
        tasks = self.core.tasks.list(); scheds = self.core.db.list_schedules()
        theme = self.core.settings.get().theme
        self.table.setRowCount(len(tasks))
        for i, t in enumerate(tasks):
            state = "Running" if self.core.engine.is_running(t.id) else ("Enabled" if t.enabled else "Disabled")
            sp = scheds.get(t.id)
            set_row(self.table, i, [t.name, TYPE_LABELS[t.type], state,
                                    (sp.describe() + ("" if sp.enabled else " (off)")) if sp else "-",
                                    t.description], user_data=t.id)
            if keep and keep.id == t.id:
                self.table.selectRow(i)
        for c, w in enumerate([200, 140, 90, 220]):
            self.table.setColumnWidth(c, w)
        self._sel()

    def new(self) -> None:
        d = TaskDialog(self)
        if d.exec():
            self._guard(lambda: self.core.tasks.create(d.result_task))

    def edit(self) -> None:
        t = self._selected()
        if not t: return
        d = TaskDialog(self, t)
        if d.exec():
            self._guard(lambda: self.core.tasks.update(d.result_task))

    def _guard(self, fn) -> None:
        try:
            fn()
        except Exception as e:
            QMessageBox.warning(self, "DeskPilot", _err(e))

    def delete(self) -> None:
        t = self._selected()
        if t and QMessageBox.question(self, "Delete task", f"Delete '{t.name}' and its schedule?\n"
                                      "Execution history is kept.") == QMessageBox.StandardButton.Yes:
            self._guard(lambda: self.core.tasks.delete(t.id))

    def toggle(self) -> None:
        t = self._selected()
        if t: self._guard(lambda: self.core.tasks.set_enabled(t.id, not t.enabled))

    def run(self) -> None:
        t = self._selected()
        if not t: return
        confirmed = False
        if security.is_destructive(t):
            if QMessageBox.question(self, "Run task", f"'{t.name}' will modify files or processes "
                                    f"({t.config.get('operation') or t.config.get('action') or 'form fill'}).\n\nRun it now?") \
                    != QMessageBox.StandardButton.Yes:
                return
            confirmed = True
        try:
            self.core.engine.submit(t.id, "manual", confirmed)
        except ExecutionRefused as e:
            QMessageBox.information(self, "Not started", str(e))

    def cancel(self) -> None:
        t = self._selected()
        if t: self.core.engine.cancel(t.id)

    def inspect(self) -> None:
        t = self._selected()
        if not t: return
        d = QDialog(self); d.setWindowTitle(f"Task: {t.name}"); d.resize(560, 420)
        l = QVBoxLayout(d); box = QPlainTextEdit(); box.setReadOnly(True)
        sp = self.core.db.get_schedule(t.id)
        box.setPlainText(json.dumps({**t.model_dump(), "schedule": sp.model_dump(mode="json") if sp else None},
                                    indent=2))
        l.addWidget(box); d.exec()

    def procs(self) -> None:
        ProcessDialog(self).exec()

    def mouse(self) -> None:
        from ui.components.banner import MousePositionDialog
        MousePositionDialog(self).exec()
