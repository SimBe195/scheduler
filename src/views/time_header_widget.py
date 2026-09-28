from typing import override

from PySide6.QtGui import QPainter, QPaintEvent, Qt
from PySide6.QtWidgets import QSizePolicy, QWidget

from .schedule_layout import TIME_END, TIME_INTERVAL_MINUTES, TIME_START
from .schedule_widget import ScheduleWidget

# Tick labels are centred in fixed-width boxes.
LABEL_BOX_WIDTH = 50


class TimeHeaderWidget(QWidget):
    def __init__(self, schedule: ScheduleWidget, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._schedule = schedule
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._height = int(schedule.row_height * 1.4)
        self.setMinimumHeight(self._height)
        self.setMaximumHeight(self._height)

        # Keep tick positions aligned with the schedule grid.
        schedule.geometry_changed.connect(self.update)

    @override
    def paintEvent(self, _: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        total_minutes = TIME_START.minutes_until(TIME_END)

        current_time = TIME_START
        while current_time <= TIME_END:
            minutes_from_start = TIME_START.minutes_until(current_time)
            x_pos = self._schedule.row_label_width + int(minutes_from_start / total_minutes * self._schedule.grid_width)

            painter.drawText(
                x_pos - LABEL_BOX_WIDTH // 2,
                0,
                LABEL_BOX_WIDTH,
                self._height,
                Qt.AlignmentFlag.AlignCenter,
                str(current_time),
            )
            painter.drawLine(x_pos, self._height - 4, x_pos, self._height)
            current_time = current_time.shifted(TIME_INTERVAL_MINUTES)
