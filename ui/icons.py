"""App icon drawn in code (no binary asset needed at runtime)."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap, QPolygonF


def make_pixmap(size: int = 256, active: bool = False) -> QPixmap:
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(QColor("#4c8dff")); p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(QRectF(0, 0, size, size), size * 0.22, size * 0.22)
    s = size
    p.setBrush(QColor("white"))
    p.drawPolygon(QPolygonF([QPointF(s * .2, s * .48), QPointF(s * .8, s * .2),
                             QPointF(s * .58, s * .8), QPointF(s * .48, s * .56)]))
    p.setBrush(QColor("#2f6fe4"))
    p.drawPolygon(QPolygonF([QPointF(s * .48, s * .56), QPointF(s * .8, s * .2), QPointF(s * .52, s * .5)]))
    if active:   # small marker on the tray icon while screen automation is controlling the mouse/keyboard
        p.setBrush(QColor("#b3261e")); p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QRectF(s * 0.62, s * 0.62, s * 0.3, s * 0.3))
    p.end()
    return pm


def app_icon(active: bool = False) -> QIcon:
    return QIcon(make_pixmap(active=active))
