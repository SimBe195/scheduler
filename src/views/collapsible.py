"""Small pieces shared by the collapsible side and bottom panels."""

from typing import override

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QFontMetrics, QPainter, QPaintEvent, QResizeEvent
from PySide6.QtWidgets import QLabel, QSizePolicy, QToolButton, QWidget

# Arrows point the way the panel will move.
COLLAPSE_LEFT = "◀"
EXPAND_RIGHT = "▶"
COLLAPSE_DOWN = "▼"
EXPAND_UP = "▲"

_LABEL_MARGIN = 8


class VerticalLabel(QWidget):
    """A label painted rotated, so a title still fits on a collapsed rail."""

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._text = text
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)

    def text(self) -> str:
        return self._text

    def setText(self, text: str) -> None:
        self._text = text
        self.updateGeometry()
        self.update()

    @override
    def sizeHint(self) -> QSize:
        metrics = QFontMetrics(self.font())
        return QSize(metrics.height(), metrics.horizontalAdvance(self._text) + _LABEL_MARGIN)

    @override
    def minimumSizeHint(self) -> QSize:
        return QSize(QFontMetrics(self.font()).height(), 0)

    @override
    def paintEvent(self, _: QPaintEvent) -> None:
        painter = QPainter(self)
        # Rotate about the bottom-left corner so the text reads upwards; the
        # drawing rect is then the widget's size with the axes swapped.
        painter.translate(0, self.height())
        painter.rotate(-90)
        painter.drawText(QRect(0, 0, self.height(), self.width()), Qt.AlignmentFlag.AlignCenter, self._text)


class ElidingLabel(QLabel):
    """A label that shortens its text instead of forcing the layout wider.

    A plain QLabel reports the full text width as its minimum, which would
    stop the panel around it from ever being dragged narrow.
    """

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._full_text = text
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(10)
        super().setText(text)

    def fullText(self) -> str:
        return self._full_text

    @override
    def setText(self, text: str) -> None:
        self._full_text = text
        self._update_elided()

    @override
    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._update_elided()

    def _update_elided(self) -> None:
        metrics = QFontMetrics(self.font())
        elided = metrics.elidedText(self._full_text, Qt.TextElideMode.ElideRight, max(10, self.width()))
        super().setText(elided)
        self.setToolTip(self._full_text if elided != self._full_text else "")


def make_toggle_button(text: str, tooltip: str) -> QToolButton:
    button = QToolButton()
    button.setText(text)
    button.setToolTip(tooltip)
    button.setAutoRaise(True)
    return button
