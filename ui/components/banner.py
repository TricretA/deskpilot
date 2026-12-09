"""Always-on-top STOP banner shown while a screen-automation task controls the mouse and keyboard."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication, QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget


class ScreenBanner(QWidget):
    def __init__(self, on_stop):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                         Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setStyleSheet("QWidget{background:#b3261e;color:white;font-weight:600;} "
                           "QPushButton{background:white;color:#b3261e;border:none;border-radius:6px;padding:4px 14px;}")
        lay = QHBoxLayout(self); lay.setContentsMargins(14, 6, 8, 6)
        self.label = QLabel(); lay.addWidget(self.label)
        b = QPushButton("STOP"); b.clicked.connect(on_stop); lay.addWidget(b)

    def show_for(self, task_name: str) -> None:
        self.label.setText(f"DeskPilot is controlling the mouse & keyboard: {task_name}   (top-left corner also aborts)")
        self.adjustSize()
        scr = QGuiApplication.primaryScreen().availableGeometry()
        self.move(scr.center().x() - self.width() // 2, scr.top() + 4)
        self.show(); self.raise_()


class MousePositionDialog(QDialog):
    """Shows live pointer coordinates in the same coordinate space the automation uses."""

    def __init__(self, parent=None):
        super().__init__(parent)
        from PySide6.QtCore import QTimer
        self.setWindowTitle("Mouse position helper"); self.setMinimumWidth(380)
        lay = QVBoxLayout(self)
        self.big = QLabel("x: -   y: -"); self.big.setStyleSheet("font-size:26px;font-weight:600;"); lay.addWidget(self.big)
        self.info = QLabel(""); self.info.setObjectName("muted"); lay.addWidget(self.info)
        lay.addWidget(QLabel("Hover over the target, then use 'Copy in 3 s' and keep the pointer still."))
        row = QHBoxLayout(); self.copy_btn = QPushButton("Copy x,y in 3 s"); self.copy_btn.clicked.connect(self._countdown)
        row.addWidget(self.copy_btn); row.addStretch(1); lay.addLayout(row)
        try:
            from automation.screen_backend import PyAutoGuiBackend
            self.be = PyAutoGuiBackend(); w, h = self.be.size(); self.info.setText(f"Screen {w}x{h}")
        except Exception as e:  # noqa: BLE001
            self.be = None; self.info.setText(f"Screen control unavailable: {e}")
        self.n = 0
        self.timer = QTimer(self); self.timer.timeout.connect(self._tick); self.timer.start(100)   # only while this dialog is open
        self.finished.connect(lambda *_: self.timer.stop())

    def current(self):
        return self.be.position() if self.be else (0, 0)

    def _tick(self):
        x, y = self.current(); self.big.setText(f"x: {x}   y: {y}")

    def _countdown(self):
        self.n = 3; self._step()

    def _step(self):
        from PySide6.QtCore import QTimer
        if self.n:
            self.copy_btn.setText(f"Copying in {self.n}…"); self.n -= 1; QTimer.singleShot(1000, self._step)
        else:
            x, y = self.current(); QApplication.clipboard().setText(f"{x},{y}")
            self.copy_btn.setText("Copy x,y in 3 s"); self.info.setText(f"Copied {x},{y} to the clipboard")
