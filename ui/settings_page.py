from __future__ import annotations

from datetime import datetime

from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QGroupBox,
                               QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget, QMessageBox, QPlainTextEdit,
                               QPushButton, QSpinBox, QVBoxLayout, QWidget)
from pydantic import ValidationError

from app import security, startup
from ui import examples
from ui.components.widgets import page_header


class SettingsPage(QWidget):
    def __init__(self, core, bridge, apply_theme):
        super().__init__()
        self.setObjectName("page"); self.core = core; self.bridge = bridge; self.apply_theme = apply_theme
        lay = QVBoxLayout(self); lay.setContentsMargins(24, 20, 24, 20); lay.setSpacing(12)
        lay.addWidget(page_header("Settings"))
        g = QGroupBox("General"); f = QFormLayout(g)
        self.c_start = QCheckBox("Start DeskPilot with Windows")
        if not startup.supported():
            self.c_start.setEnabled(False); self.c_start.setToolTip("Available on Windows only")
        self.c_tray = QCheckBox("Minimize to system tray when closing")
        self.c_min = QCheckBox("Start minimized")
        self.theme = QComboBox(); self.theme.addItems(["dark", "light"])
        self.ret = QSpinBox(); self.ret.setRange(1, 365); self.ret.setSuffix(" days")
        self.hist = QSpinBox(); self.hist.setRange(1, 3650); self.hist.setSuffix(" days")
        for label, w in [("", self.c_start), ("", self.c_tray), ("", self.c_min), ("Theme", self.theme),
                         ("Log retention", self.ret), ("History retention", self.hist)]:
            f.addRow(label, w)
        lay.addWidget(g)
        self.load()
        for w, sig in [(self.c_tray, "toggled"), (self.c_min, "toggled"), (self.theme, "currentTextChanged"),
                       (self.ret, "editingFinished"), (self.hist, "editingFinished")]:
            getattr(w, sig).connect(lambda *_: self.save())
        self.c_start.toggled.connect(self._start_toggled)

        g2 = QGroupBox("Automation control"); h = QHBoxLayout(g2)
        self.b_pause = QPushButton(); self.b_pause.clicked.connect(self.toggle_pause)
        b_stop = QPushButton("Emergency stop"); b_stop.setObjectName("danger"); b_stop.clicked.connect(self.emergency)
        b_bk = QPushButton("Back up database…"); b_bk.clicked.connect(self.backup)
        for b in (self.b_pause, b_stop, b_bk): h.addWidget(b)
        h.addStretch(1); lay.addWidget(g2)

        g3 = QGroupBox("Approved scripts (only these may run; re-approval is required if a file changes)")
        v = QVBoxLayout(g3); self.scripts = QListWidget(); v.addWidget(self.scripts)
        row = QHBoxLayout(); a = QPushButton("Approve script…"); r = QPushButton("Remove selected")
        a.clicked.connect(self.add_script); r.clicked.connect(self.remove_script)
        row.addWidget(a); row.addWidget(r)
        b_sample = QPushButton("Create sample scripts"); b_sample.clicked.connect(self.sample_scripts)
        b_guide = QPushButton("Guide for AI-written scripts…"); b_guide.clicked.connect(self.script_guide)
        row.addWidget(b_sample); row.addWidget(b_guide); row.addStretch(1); v.addLayout(row)
        lay.addWidget(g3)

        g4 = QGroupBox("Danger zone")
        dl = QVBoxLayout(g4)
        dl.addWidget(QLabel("Deletes every task, schedule and execution history, clears the logs, removes "
                            "generated example files, and restores all settings to their defaults. "
                            "Scripts you approved yourself are kept on disk, just unapproved. This cannot be undone."))
        b_reset = QPushButton("Reset DeskPilot (delete everything and start fresh)")
        b_reset.setObjectName("danger"); b_reset.clicked.connect(self.reset_everything)
        dl.addWidget(b_reset)
        lay.addWidget(g4)
        lay.addStretch(1)

        bridge.execution_event.connect(lambda ev, _p: self._pause_label() if ev == "pause_changed" else None)
        self._pause_label(); self._scripts()

    def load(self) -> None:
        s = self.core.settings.get()
        for w, v in [(self.c_start, s.start_with_windows), (self.c_tray, s.minimize_to_tray), (self.c_min, s.start_minimized)]:
            w.blockSignals(True); w.setChecked(v); w.blockSignals(False)
        self.theme.blockSignals(True); self.theme.setCurrentText(s.theme); self.theme.blockSignals(False)
        self.ret.setValue(s.log_retention_days); self.hist.setValue(s.history_retention_days)

    def save(self) -> None:
        try:
            s = self.core.settings.update(minimize_to_tray=self.c_tray.isChecked(), start_minimized=self.c_min.isChecked(),
                                          theme=self.theme.currentText(), log_retention_days=self.ret.value(),
                                          history_retention_days=self.hist.value())
        except ValidationError as e:
            QMessageBox.warning(self, "Invalid setting", str(e)); return
        self.apply_theme(s.theme); self.bridge.settings_changed.emit()

    def _start_toggled(self, on: bool) -> None:
        try:
            startup.set_enabled(on); self.core.settings.update(start_with_windows=on)
        except Exception as e:
            QMessageBox.warning(self, "Start with Windows", str(e))
            self.c_start.blockSignals(True); self.c_start.setChecked(not on); self.c_start.blockSignals(False)

    def _pause_label(self) -> None:
        self.b_pause.setText("Resume automation" if self.core.settings.get().paused else "Pause all automation")

    def toggle_pause(self) -> None:
        (self.core.engine.resume if self.core.settings.get().paused else self.core.engine.pause)()
        self.bridge.settings_changed.emit()

    def emergency(self) -> None:
        n = self.core.engine.emergency_stop()
        self.bridge.settings_changed.emit()
        QMessageBox.information(self, "Emergency stop", f"Automation paused. {n} running task(s) cancelled.\n"
                                "Use 'Resume automation' to continue.")

    def backup(self) -> None:
        p, _ = QFileDialog.getSaveFileName(self, "Back up database", f"deskpilot-backup-{datetime.now():%Y%m%d}.db",
                                           "SQLite database (*.db)")
        if p:
            try:
                self.core.db.backup(p); QMessageBox.information(self, "Backup", f"Saved to {p}")
            except Exception as e:
                QMessageBox.warning(self, "Backup failed", str(e))

    def _scripts(self) -> None:
        self.scripts.clear()
        for a in self.core.settings.get().approved_scripts:
            self.scripts.addItem(f"{a.path}    [sha256 {a.sha256[:12]}…]")

    def add_script(self) -> None:
        p, _ = QFileDialog.getOpenFileName(self, "Choose a script you have reviewed", "", "Scripts (*.py *.ps1)")
        if not p: return
        try:
            a = security.approve_script(p)
        except security.SecurityError as e:
            QMessageBox.warning(self, "Approve script", str(e)); return
        if QMessageBox.question(self, "Approve script", f"Allow DeskPilot to run this script?\n\n{a.path}\n"
                                f"SHA-256: {a.sha256}\n\nOnly approve scripts you wrote or have read.") \
                != QMessageBox.StandardButton.Yes:
            return
        cur = [x for x in self.core.settings.get().approved_scripts if x.path != a.path]
        self.core.settings.update(approved_scripts=[x.model_dump() for x in [*cur, a]]); self._scripts()

    def remove_script(self) -> None:
        r = self.scripts.currentRow()
        if r < 0: return
        cur = self.core.settings.get().approved_scripts
        del cur[r]
        self.core.settings.update(approved_scripts=[x.model_dump() for x in cur]); self._scripts()

    def sample_scripts(self) -> None:
        paths = examples.create_sample_scripts()
        QMessageBox.information(self, "Sample scripts", "Created (or already present):\n\n" + "\n".join(map(str, paths)) +
                                "\n\nRead them, then use 'Approve script...' to allow them.")

    def script_guide(self) -> None:
        d = QDialog(self); d.setWindowTitle("Script guide"); d.resize(680, 560)
        lay = QVBoxLayout(d); box = QPlainTextEdit(); box.setReadOnly(True); box.setPlainText(examples.SCRIPT_GUIDE); lay.addWidget(box)
        row = QHBoxLayout(); c = QPushButton("Copy guide / AI prompt"); c.clicked.connect(lambda: QApplication.clipboard().setText(examples.SCRIPT_GUIDE))
        row.addWidget(c); row.addStretch(1); lay.addLayout(row); d.exec()

    def reset_everything(self) -> None:
        if QMessageBox.warning(self, "Reset DeskPilot",
                               "This permanently deletes every task, schedule and execution history, clears the "
                               "logs, and restores default settings. This cannot be undone.\n\nContinue?",
                               QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                               QMessageBox.StandardButton.Cancel) != QMessageBox.StandardButton.Yes:
            return
        text, ok = QInputDialog.getText(self, "Confirm reset", "Type RESET to confirm:", QLineEdit.EchoMode.Normal, "")
        if not ok or text.strip() != "RESET":
            return
        result = self.core.reset_all()
        self.load(); self._scripts()
        self.bridge.tasks_changed.emit(); self.bridge.settings_changed.emit()
        QMessageBox.information(self, "Reset complete",
                                f"Done. {result['cancelled']} running task(s) were cancelled, "
                                f"{result['logs_removed']} log file(s) removed. DeskPilot is back to its defaults.")
