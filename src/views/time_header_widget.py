from PySide6.QtCore import QEvent
from PySide6.QtGui import QPaintEvent, QPainter, Qt
from PySide6.QtWidgets import QSizePolicy, QWidget

from .schedule_widget import ScheduleWidget, TIME_START, TIME_END, TIME_INTERVAL_MINUTES


class TimeHeaderWidget(QWidget):
    def __init__(self, schedule: ScheduleWidget, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._schedule = schedule
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._height = int(schedule.row_height * 1.4)
        self.setMinimumHeight(self._height)
        self.setMaximumHeight(self._height)

        schedule.installEventFilter(self)

    def eventFilter(self, obj, event) -> bool:
        if obj is self._schedule:
            self.update()
        return super().eventFilter(obj, event)

    def paintEvent(self, _: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Time labels and vertical lines
        total_minutes = TIME_START.secsTo(TIME_END) / 60

        current_time = TIME_START
        while current_time <= TIME_END:
            minutes_from_start = TIME_START.secsTo(current_time) / 60
            x_pos = self._schedule.row_label_width + int(minutes_from_start / total_minutes * self._schedule.grid_width)

            painter.drawText(
                x_pos - 25, 0, 50, self._height, Qt.AlignmentFlag.AlignCenter, current_time.toString("hh:mm")
            )
            painter.drawLine(x_pos, self._height, x_pos, self._height)
            current_time = current_time.addSecs(60 * TIME_INTERVAL_MINUTES)
