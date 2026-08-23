from typing import override

from PySide6.QtGui import QPainter, QPaintEvent, Qt
from PySide6.QtWidgets import QSizePolicy, QWidget

from .schedule_widget import TIME_END, TIME_INTERVAL_MINUTES, TIME_START, ScheduleWidget


class TimeHeaderWidget(QWidget):
    def __init__(self, schedule: ScheduleWidget, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._schedule = schedule
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._height = int(schedule.row_height * 1.4)
        self.setMinimumHeight(self._height)
        self.setMaximumHeight(self._height)

        # The header mirrors the schedule's horizontal geometry. The schedule
        # rebuilds that geometry on resize and whenever its data changes, and
        # announces it here. An event filter was used before, but it also fired
        # during teardown, after this object's attributes were already gone.
        schedule.geometry_changed.connect(self.update)

    @override
    def paintEvent(self, _: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        total_minutes = TIME_START.secsTo(TIME_END) / 60

        current_time = TIME_START
        while current_time <= TIME_END:
            minutes_from_start = TIME_START.secsTo(current_time) / 60
            x_pos = self._schedule.row_label_width + int(minutes_from_start / total_minutes * self._schedule.grid_width)

            painter.drawText(
                x_pos - 25, 0, 50, self._height, Qt.AlignmentFlag.AlignCenter, current_time.toString("HH:mm")
            )
            # Tick mark below the label. This used to draw from _height to
            # _height, i.e. nothing at all.
            painter.drawLine(x_pos, self._height - 4, x_pos, self._height)
            current_time = current_time.addSecs(60 * TIME_INTERVAL_MINUTES)
