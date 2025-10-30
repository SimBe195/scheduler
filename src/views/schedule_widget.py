from typing import override
from PySide6.QtCore import QRect, QTime, Qt
from PySide6.QtGui import QFont, QFontMetrics, QPaintEvent, QPainter, QPainterPath, QPalette
from PySide6.QtWidgets import QWidget
from src.employee import Employee, EmployeeId, employee_color
from src.task import Task, TaskId
from src.timespan import Timespan
from src.assignment import Assignment

TIME_START = QTime(8, 0)
TIME_END = QTime(17, 0)
TIME_INTERVAL_MINUTES = 30


class ScheduleWidget(QWidget):
    def __init__(
        self,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._tasks: list[tuple[TaskId, Task]] = []
        self._assignments = []

        self._font = QFont()
        self._font_metrics = QFontMetrics(self._font)
        self._color_palette = QPalette()

        self._row_label_width = 0
        self._row_height = self._font.pointSize() + 12
        self._header_height = int(self._row_height * 1.4)

        self._tasks: list[tuple[TaskId, Task]] = []
        self._assignments: list[Assignment] = []
        self._employees: dict[EmployeeId, Employee] = {}

        self._row_label_width = 20

        self.update()

    @override
    def paintEvent(self, _: QPaintEvent):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        self.draw_headers_and_grid(painter)
        self.draw_assignments(painter)

    def set_tasks(self, tasks: list[tuple[TaskId, Task]]) -> None:
        self._tasks = tasks
        if not self._tasks:
            self._row_label_width = 20
        else:
            self._row_label_width = max(self._font_metrics.horizontalAdvance(task.name) for _, task in self._tasks) + 20
        self.update()

    def set_employees(self, employees: dict[EmployeeId, Employee]) -> None:
        self._employees = employees
        self.update()

    def set_assignments(self, assignments: list[Assignment]) -> None:
        self._assignments = assignments
        self.update()

    @property
    def grid_width(self) -> int:
        return self.width() - self._row_label_width - 30

    def draw_headers_and_grid(self, painter: QPainter):
        painter.save()

        # Task header background
        painter.fillRect(0, self._header_height, self._row_label_width, self.height(), self._color_palette.accent())

        # Grid background
        painter.fillRect(
            self._row_label_width, self._header_height, self.grid_width, self.height(), self._color_palette.base()
        )

        # Task labels and horizontal lines
        font = QFont()
        font.setBold(True)
        painter.setFont(font)
        painter.drawLine(
            self._row_label_width, self._header_height, self._row_label_width + self.grid_width, self._header_height
        )
        for i, (_, task) in enumerate(self._tasks):
            rect = QRect(0, self._header_height + i * self._row_height, self._row_label_width, self._row_height)
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, task.name)

            y_pos = self._header_height + (i + 1) * self._row_height
            painter.drawLine(self._row_label_width, y_pos, self._row_label_width + self.grid_width, y_pos)

            # Empty slots
            for timespan in task.timeslots:
                rect = self._get_rect_for_task_timespan(i, timespan)
                painter.fillRect(rect, self._color_palette.mid())

        # Time labels and vertical lines
        total_minutes = TIME_START.secsTo(TIME_END) / 60

        current_time = TIME_START
        while current_time <= TIME_END:
            minutes_from_start = TIME_START.secsTo(current_time) / 60
            x_pos = self._row_label_width + int(minutes_from_start / total_minutes * self.grid_width)

            painter.drawText(
                x_pos - 25, 0, 50, self._header_height, Qt.AlignmentFlag.AlignCenter, current_time.toString("hh:mm")
            )
            painter.drawLine(x_pos, self._header_height, x_pos, self.height())
            current_time = current_time.addSecs(60 * TIME_INTERVAL_MINUTES)

        painter.restore()

    def draw_assignments(self, painter: QPainter):
        task_id_to_row_map = {id: i for i, (id, _) in enumerate(self._tasks)}

        for assignment in self._assignments:
            task_row = task_id_to_row_map[assignment.task_id]

            rect = self._get_rect_for_task_timespan(task_row, assignment.timespan)

            painter.save()
            rect_path = QPainterPath()
            rect_path.addRoundedRect(rect, 5, 5)
            painter.fillPath(rect_path, employee_color(assignment.employee_id))
            painter.setPen(self._color_palette.text().color())
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, self._employees[assignment.employee_id].name)
            painter.restore()

    def _get_rect_for_task_timespan(self, task_row: int, timespan: Timespan) -> QRect:
        day_minutes = TIME_START.secsTo(TIME_END) / 60
        minutes_from_start = TIME_START.secsTo(timespan.start) / 60
        duration_minutes = timespan.start.secsTo(timespan.end) / 60
        return QRect(
            self._row_label_width + int(minutes_from_start / day_minutes * self.grid_width) + 2,
            self._header_height + task_row * self._row_height + 2,
            int(duration_minutes / day_minutes * self.grid_width) - 4,
            self._row_height - 4,
        )
