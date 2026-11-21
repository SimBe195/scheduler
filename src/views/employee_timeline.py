"""A fixed, clickable overview of one employee's assignments for a day."""

from __future__ import annotations

from typing import TYPE_CHECKING, override

from PySide6.QtCore import QPoint, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QFont, QFontMetrics, QMouseEvent, QPainter, QPainterPath, QPaintEvent
from PySide6.QtWidgets import QWidget

from ..assignment import Assignment
from ..colors import legible_text_color
from ..employee import Employee
from ..task import Task
from ..types import ID
from .painting import rect_for_timespan
from .qt_adapters import to_qcolor
from .schedule_layout import TIME_END, TIME_INTERVAL_MINUTES, TIME_START

if TYPE_CHECKING:
    from .schedule_widget import ScheduleWidget

BAR_INSET = 8
TEXT_INSET = 5
DIVIDER_HEIGHT = 2


class EmployeeTimeline(QWidget):
    task_activated = Signal(ID)

    def __init__(self, schedule: ScheduleWidget, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._schedule = schedule
        self._employee_id: ID | None = None
        self._employee: Employee | None = None
        self._tasks: dict[ID, Task] = {}
        self._assignments: dict[ID, Assignment] = {}
        self.setFixedHeight(schedule.row_height + 2 * BAR_INSET)
        self.setMouseTracking(True)
        schedule.geometry_changed.connect(self.update)

    def set_employee(self, employee_id: ID | None, employee: Employee | None) -> None:
        self._employee_id = employee_id
        self._employee = employee
        self.update()

    def set_tasks(self, tasks: list[tuple[ID, Task]]) -> None:
        self._tasks = dict(tasks)
        self.update()

    def set_assignments(self, assignments: list[tuple[ID, Assignment]]) -> None:
        self._assignments = dict(assignments)
        self.update()

    def _visible_assignments(self) -> list[Assignment]:
        if self._employee is None or self._employee_id is None:
            return []
        return [
            assignment
            for assignment in self._assignments.values()
            if assignment.employee_id == self._employee_id and assignment.task_id in self._tasks
        ]

    def _bar_rect(self, assignment: Assignment) -> QRectF:
        return rect_for_timespan(
            timespan=assignment.timespan,
            day_start=TIME_START,
            day_end=TIME_END,
            start_row=0,
            row_height=self.height() - 2 * BAR_INSET,
            grid_width=self._schedule.grid_width,
            row_label_width=self._schedule.row_label_width,
            top_offset=BAR_INSET,
        )

    def _assignment_at(self, pos: QPoint) -> Assignment | None:
        for assignment in self._visible_assignments():
            if self._bar_rect(assignment).contains(pos):
                return assignment
        return None

    def _label_for(self, task_name: str, width: float, metrics: QFontMetrics) -> str:
        available = max(0, int(width) - 2 * TEXT_INSET)
        if available < metrics.horizontalAdvance("…"):
            return ""
        return metrics.elidedText(task_name, Qt.TextElideMode.ElideRight, available)

    @override
    def paintEvent(self, _: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        palette = self.palette()
        label_width = self._schedule.row_label_width
        grid_width = self._schedule.grid_width

        painter.fillRect(self.rect(), palette.base())
        painter.fillRect(QRect(0, 0, label_width, self.height()), palette.highlight())
        painter.setPen(palette.mid().color())
        total_minutes = TIME_START.minutes_until(TIME_END)
        current_time = TIME_START
        while current_time <= TIME_END:
            x = label_width + int(TIME_START.minutes_until(current_time) / total_minutes * grid_width)
            painter.drawLine(x, 0, x, self.height())
            current_time = current_time.shifted(TIME_INTERVAL_MINUTES)
        painter.fillRect(0, 0, self.width(), DIVIDER_HEIGHT, palette.highlight())
        painter.fillRect(0, self.height() - DIVIDER_HEIGHT, self.width(), DIVIDER_HEIGHT, palette.highlight())

        font = QFont(self.font())
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(palette.highlightedText().color())
        painter.drawText(QRect(0, 0, label_width, self.height()), Qt.AlignmentFlag.AlignCenter, "Übersicht")

        assignments = self._visible_assignments()
        if not assignments:
            message = "Mitarbeiter auswählen" if self._employee is None else "Keine Zuteilungen"
            painter.setPen(palette.mid().color())
            painter.drawText(
                QRect(label_width, 0, grid_width, self.height()), Qt.AlignmentFlag.AlignCenter, message
            )
            return

        assert self._employee is not None
        color = to_qcolor(self._employee.color)
        text_color = to_qcolor(legible_text_color(self._employee.color))
        metrics = QFontMetrics(font)
        for assignment in assignments:
            rect = self._bar_rect(assignment)
            path = QPainterPath()
            path.addRoundedRect(rect, 4, 4)
            painter.fillPath(path, color)
            label = self._label_for(self._tasks[assignment.task_id].name, rect.width(), metrics)
            if label:
                painter.setPen(text_color)
                painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, label)

    @override
    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        assignment = self._assignment_at(event.position().toPoint())
        if assignment is None:
            self.unsetCursor()
            self.setToolTip("")
            return
        task_name = self._tasks[assignment.task_id].name
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(f"{task_name}: {assignment.timespan.start}–{assignment.timespan.end} (Doppelklick)")

    @override
    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        assignment = self._assignment_at(event.position().toPoint())
        if assignment is not None:
            self.task_activated.emit(assignment.task_id)
            event.accept()
