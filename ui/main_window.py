from __future__ import annotations

import logging

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (QApplication, QButtonGroup, QHBoxLayout, QLabel, QMainWindow, QMenu, QMessageBox,
                               QPushButton, QStackedWidget, QSystemTrayIcon, QVBoxLayout, QWidget)

from ui.bridge import Bridge
from ui.dashboard import DashboardPage
from ui.history_page import HistoryPage
from ui.icons import app_icon
from ui.scheduler_page import SchedulerPage
from ui.settings_page import SettingsPage
from ui.styles.theme import color, stylesheet
from ui.tasks_page import TasksPage

log = logging.getLogger("deskpilot.ui")


class MainWindow(QMainWindow):
    def __init__(self, core):
        super().__init__()
        self.core = core
        self.bridge = Bridge(core)
        self._quitting = False
        self._screen_task: int | None = None
        self._screen_task_name = ""
        self.setWindowTitle("DeskPilot"); self.setWindowIcon(app_icon()); self.resize(1100, 700)
        self.apply_theme(core.settings.get().theme)

        root = QWidget(); self.setCentralWidget(root)
        h = QHBoxLayout(root); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(0)
        side = QWidget(); side.setObjectName("sidebar"); side.setFixedWidth(190)
        sl = QVBoxLayout(side); sl.setContentsMargins(10, 14, 10, 14); sl.setSpacing(4)
        brand = QLabel("✈  DeskPilot"); brand.setObjectName("brand"); sl.addWidget(brand)
        self.stack = QStackedWidget()
        self.pages = [("Dashboard", DashboardPage(core, self.bridge)), ("Tasks", TasksPage(core, self.bridge)),
                      ("Scheduler", SchedulerPage(core, self.bridge)), ("Execution History", HistoryPage(core, self.bridge)),
                      ("Settings", SettingsPage(core, self.bridge, self.apply_theme))]
        self.group = QButtonGroup(self); self.group.setExclusive(True)
        for i, (name, page) in enumerate(self.pages):
            b = QPushButton(name); b.setObjectName("nav"); b.setCheckable(True); b.setCursor(Qt.CursorShape.PointingHandCursor)
            self.group.addButton(b, i); sl.addWidget(b); self.stack.addWidget(page)
        self.group.idClicked.connect(self.stack.setCurrentIndex)
        self.group.button(0).setChecked(True)
        sl.addStretch(1)
        h.addWidget(side)

        right = QVBoxLayout(); right.setContentsMargins(0, 0, 0, 0); right.setSpacing(0)
        top = QWidget(); tl = QHBoxLayout(top); tl.setContentsMargins(24, 10, 24, 0)
        self.pill = QLabel(); self.pill.setObjectName("pill"); tl.addWidget(self.pill); tl.addStretch(1)
        self.b_pause = QPushButton(); self.b_pause.clicked.connect(self._toggle_pause)
        self.b_stop = QPushButton("Emergency stop"); self.b_stop.setObjectName("danger")
        self.b_stop.clicked.connect(self._emergency)
        tl.addWidget(self.b_pause); tl.addWidget(self.b_stop)
        right.addWidget(top); right.addWidget(self.stack, 1)
        rw = QWidget(); rw.setLayout(right); h.addWidget(rw, 1)

        self.bridge.execution_event.connect(self._on_event)
        self.bridge.settings_changed.connect(self._status)
        self._status()
        self._tray()

    def _stop_screen_task(self) -> None:
        if self._screen_task is not None:
            self.core.engine.cancel(self._screen_task)

    def _on_event(self, ev: str, payload: dict) -> None:
        if ev == "started" and payload.get("task_type") == "screen":
            self._screen_task = payload["task_id"]; self._screen_task_name = payload["task_name"]
            if hasattr(self, "tray"):
                self.tray.setIcon(app_icon(active=True))
                self.tray.showMessage("DeskPilot is operating your screen",
                                      f"Task: {self._screen_task_name}\nRight-click the tray icon to stop it, "
                                      "or move the mouse to the top-left corner of the screen.",
                                      QSystemTrayIcon.MessageIcon.Information, 8000)
        elif ev == "finished" and payload.get("task_id") == self._screen_task:
            self._screen_task = None; self._screen_task_name = ""
            if hasattr(self, "tray"):
                self.tray.setIcon(app_icon(active=False))
        if ev == "notify":
            if hasattr(self, "tray"):
                self.tray.showMessage(payload["title"], payload["message"], QSystemTrayIcon.MessageIcon.Information, 10000)
            else:
                box = QMessageBox(QMessageBox.Icon.Information, payload["title"], payload["message"], parent=self)
                box.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose); box.open()
            self.notifications_shown = getattr(self, "notifications_shown", 0) + 1
        self._status()

    # ---- theming / status
    def apply_theme(self, theme: str) -> None:
        QApplication.instance().setStyleSheet(stylesheet(theme))
        if hasattr(self, "pill"): self._status()

    def _status(self) -> None:
        paused = self.core.settings.get().paused
        n = self.core.engine.running_count()
        theme = self.core.settings.get().theme
        if self._screen_task is not None:
            txt, c = f"● Operating screen: {self._screen_task_name}", "bad"
        elif paused:
            txt, c = "● Paused", "warn"
        elif n:
            txt, c = f"● Running {n} task(s)", "accent"
        else:
            txt, c = "● Active", "ok"
        self.pill.setText(txt); self.pill.setStyleSheet(f"color: {color(theme, c)};")
        self.b_pause.setText("Resume" if paused else "Pause")
        if hasattr(self, "tray"):
            self.tray.setToolTip(f"DeskPilot - {txt[2:]}")
            self.t_pause.setText("Resume automation" if paused else "Pause automation")
            self.t_stop_screen.setEnabled(self._screen_task is not None)

    def _toggle_pause(self) -> None:
        (self.core.engine.resume if self.core.settings.get().paused else self.core.engine.pause)()
        self.bridge.settings_changed.emit()

    def _emergency(self) -> None:
        self.core.engine.emergency_stop(); self.bridge.settings_changed.emit()

    # ---- tray / lifecycle
    def _tray(self, force: bool = False) -> None:
        if not force and not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray = QSystemTrayIcon(app_icon(), self)
        m = QMenu()
        a = QAction("Open DeskPilot", m); a.triggered.connect(self.show_normal)
        self.t_pause = QAction("Pause automation", m); self.t_pause.triggered.connect(self._toggle_pause)
        self.t_stop_screen = QAction("Stop screen automation", m); self.t_stop_screen.setEnabled(False)
        self.t_stop_screen.triggered.connect(self._stop_screen_task)
        s = QAction("Emergency stop", m); s.triggered.connect(self._emergency)
        q = QAction("Quit", m); q.triggered.connect(self.quit_app)
        for x in (a, self.t_pause, self.t_stop_screen, s): m.addAction(x)
        m.addSeparator(); m.addAction(q)
        self.tray.setContextMenu(m)
        self.tray.activated.connect(lambda r: self.show_normal() if r == QSystemTrayIcon.ActivationReason.Trigger else None)
        self.tray.show(); self._status()

    def show_normal(self) -> None:
        self.showNormal(); self.raise_(); self.activateWindow()

    def quit_app(self) -> None:
        n = self.core.engine.running_count()
        if n and QMessageBox.question(self, "Quit DeskPilot", f"{n} task(s) are running and will be cancelled. Quit?") \
                != QMessageBox.StandardButton.Yes:
            return
        self._quitting = True
        QApplication.quit()

    def closeEvent(self, ev) -> None:
        if not self._quitting and self.core.settings.get().minimize_to_tray and hasattr(self, "tray"):
            ev.ignore(); self.hide()
            return
        if not self._quitting:
            self._quitting = True
            n = self.core.engine.running_count()
            if n and QMessageBox.question(self, "Quit DeskPilot", f"{n} task(s) are running and will be cancelled. Quit?") \
                    != QMessageBox.StandardButton.Yes:
                self._quitting = False; ev.ignore(); return
        ev.accept(); QApplication.quit()
