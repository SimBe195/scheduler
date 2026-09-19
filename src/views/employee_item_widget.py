from html import escape
from typing import override

from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPaintEvent, QResizeEvent, Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QWidget

from ..timespan import format_minutes

_MIN_NAME_WIDTH = 40
# A thin bar along the bottom edge answering "who still needs hours?".
_PROGRESS_HEIGHT = 3
_PROGRESS_INSET = 6


class EmployeeItemWidget(QWidget):
    def __init__(
        self,
        name: str,
        assigned_minutes: int,
        total_minutes: int,
        color: QColor,
        text_color: QColor,
        compact: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("employeeItem")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        self._name = name
        self._text_color = text_color.name()
        self._compact = compact
        self._assigned_minutes = assigned_minutes
        self._total_minutes = total_minutes
        self._ink = QColor(text_color)

        self._name_label = QLabel()
        self._name_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        font = self._name_label.font()
        font.setBold(True)
        self._name_label.setFont(font)
        # Takes whatever width is left and elides, so a narrow panel shows a
        # shortened name rather than a name cut off mid-glyph.
        self._name_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self._name_label.setMinimumWidth(_MIN_NAME_WIDTH)

        self._hours_label = QLabel()
        self._hours_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._hours_label.setText(
            self._coloured(f"{format_minutes(assigned_minutes)} / {format_minutes(total_minutes)} Stunden")
        )
        self._hours_label.setAlignment(Qt.AlignmentFlag.AlignRight)
        self._hours_label.setVisible(not compact)

        hours_text = f"{format_minutes(assigned_minutes)} von {format_minutes(total_minutes)} Stunden"
        self.setToolTip(f"{name}: {hours_text} ({self.progress_percent()} %)")

        layout = QHBoxLayout()
        layout.addWidget(self._name_label, 1)
        layout.addWidget(self._hours_label, 0)
        layout.setContentsMargins(5, 5, 5, 5 + _PROGRESS_HEIGHT + 2)
        self.setLayout(layout)

        self._update_name_label()

        self.setStyleSheet(
            f"""
            #employeeItem {{
                background: {color.name()};
                border: 3px solid transparent;
                border-radius: 6px;
                padding: 2px;
            }}

            #employeeItem[selected="true"] {{
                border: 3px solid palette(highlight);
            }}
            """
        )

    def progress_ratio(self) -> float:
        """Assigned hours as a fraction of the target, clamped to one.

        An employee with no target has nothing to fill, so they read as full
        rather than dividing by zero.
        """
        if self._total_minutes <= 0:
            return 1.0
        return min(1.0, max(0.0, self._assigned_minutes / self._total_minutes))

    def progress_percent(self) -> int:
        if self._total_minutes <= 0:
            return 100
        return round(self._assigned_minutes / self._total_minutes * 100)

    @override
    def paintEvent(self, event: QPaintEvent) -> None:
        # The stylesheet background is drawn by the base class; the bar goes on
        # top of it.
        super().paintEvent(event)

        track = QColor(self._ink)
        track.setAlpha(60)
        fill = QColor(self._ink)
        fill.setAlpha(230)

        width = self.width() - 2 * _PROGRESS_INSET
        if width <= 0:
            return
        top = self.height() - _PROGRESS_HEIGHT - 3

        painter = QPainter(self)
        painter.fillRect(_PROGRESS_INSET, top, width, _PROGRESS_HEIGHT, track)
        filled = int(width * self.progress_ratio())
        if filled > 0:
            painter.fillRect(_PROGRESS_INSET, top, filled, _PROGRESS_HEIGHT, fill)

    def _coloured(self, text: str) -> str:
        return f"<font color='{self._text_color}'>{escape(text)}</font>"

    def set_compact(self, compact: bool) -> None:
        """Drop the hours when there is not enough width for name and hours."""
        if compact == self._compact:
            return
        self._compact = compact
        self._hours_label.setVisible(not compact)
        self._update_name_label()
        self.updateGeometry()

    def is_compact(self) -> bool:
        return self._compact

    @override
    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._update_name_label()

    def _update_name_label(self) -> None:
        metrics = QFontMetrics(self._name_label.font())
        available = max(_MIN_NAME_WIDTH, self._name_label.width())
        elided = metrics.elidedText(self._name, Qt.TextElideMode.ElideRight, available)
        self._name_label.setText(self._coloured(elided))
        if elided != self._name:
            self._name_label.setToolTip(self._name)
        else:
            self._name_label.setToolTip("")
