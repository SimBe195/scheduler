from typing import override
from PySide6.QtCore import QPoint, QRect, QTime, Qt, Signal
from PySide6.QtGui import (
    QContextMenuEvent,
    QFont,
    QFontMetrics,
    QMouseEvent,
    QPaintEvent,
    QPainter,
    QPainterPath,
    QPalette,
)
from PySide6.QtWidgets import QMenu, QWidget
from src.employee import Employee, employee_color
from src.task import Task
from src.timespan import Timespan
from src.assignment import Assignment
from src.types import ID

TIME_START = QTime(8, 0)
TIME_END = QTime(17, 0)
TIME_INTERVAL_MINUTES = 30


class ScheduleWidget(QWidget):

    assignment_created = Signal(ID, ID, QTime, QTime)
    assignment_deleted = Signal(ID)

    def __init__(
        self,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._font = QFont()
        self._font_metrics = QFontMetrics(self._font)
        self._color_palette = QPalette()

        self._row_label_width = 0
        self._row_height = self._font.pointSize() + 12
        self._header_height = int(self._row_height * 1.4)

        self._tasks: list[tuple[ID, Task]] = []
        self._assignments: list[tuple[ID, Assignment]] = []
        self._employees: list[tuple[ID, Employee]] = []

        self.task_id_to_row_map: dict[ID, int] = {}

        self._current_employee_id = -1

        self._row_label_width = 20

        self._is_dragging = False
        self._drag_start_pos = QPoint(0, 0)
        self._drag_task_row: int = 0
        self._ghost_rect: QRect | None = None

        self.update()

    def set_current_employee_id(self, employee_id: ID) -> None:
        self._current_employee_id = employee_id

    @override
    def paintEvent(self, _: QPaintEvent):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        self.draw_headers_and_grid(painter)
        self.draw_assignments(painter)

        if self._ghost_rect and self._current_employee_id != -1:
            painter.save()
            color = employee_color(self._current_employee_id)
            color.setAlpha(150)
            painter.fillRect(self._ghost_rect, color)
            painter.restore()

    @override
    def mousePressEvent(self, event: QMouseEvent) -> None:
        if self._current_employee_id == -1:
            return
        if (
            event.button() == Qt.MouseButton.LeftButton
            and event.pos().x() >= self._row_label_width
            and event.pos().y() >= self._header_height
        ):

            row = int((event.pos().y() - self._header_height) / self._row_height)
            if row < len(self._tasks):
                self._is_dragging = True
                self._drag_start_pos = event.pos()
                self._drag_task_row = row
                event.accept()

    @override
    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._current_employee_id == -1:
            return
        if not self._is_dragging:
            return

        start_time = self._time_from_x(self._drag_start_pos.x())
        current_time = self._time_from_x(event.pos().x())

        snapped_start = self._snap_time(start_time)
        snapped_end = self._snap_time(current_time)

        if snapped_end == snapped_start:
            return

        if snapped_start > snapped_end:
            snapped_start, snapped_end = snapped_end, snapped_start

        cropped_timespan = self._crop_to_task_timespan(
            timespan=Timespan(snapped_start, snapped_end), task=self._tasks[self._drag_task_row][1]
        )
        if cropped_timespan:
            self._ghost_rect = self._get_rect_for_task_timespan(task_row=self._drag_task_row, timespan=cropped_timespan)
        else:
            self._ghost_rect = None

        self.update()
        event.accept()

    @override
    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._current_employee_id == -1:
            return
        if not self._is_dragging:
            return

        start_time = self._time_from_x(self._drag_start_pos.x())
        current_time = self._time_from_x(event.pos().x())

        snapped_start = self._snap_time(start_time)
        snapped_end = self._snap_time(current_time)

        if snapped_end == snapped_start:
            return

        if snapped_start > snapped_end:
            snapped_start, snapped_end = snapped_end, snapped_start

        task_id, task = self._tasks[self._drag_task_row]

        cropped_timespan = self._crop_to_task_timespan(timespan=Timespan(snapped_start, snapped_end), task=task)

        if cropped_timespan is not None:
            self.assignment_created.emit(
                task_id, self._current_employee_id, cropped_timespan.start, cropped_timespan.end
            )

        self._is_dragging = False
        self._ghost_rect = None

    @override
    def contextMenuEvent(self, event: QContextMenuEvent) -> None:
        assignment_id = self._assignment_at_point(event.pos())
        if assignment_id is None:
            super().contextMenuEvent(event)
            return

        menu = QMenu(self)
        delete_action = menu.addAction("Löschen")
        delete_action.triggered.connect(lambda: self.assignment_deleted.emit(assignment_id))
        menu.exec(event.globalPos())
        event.accept()

    def _time_from_x(self, x: int) -> QTime:
        day_minutes = TIME_START.secsTo(TIME_END) / 60
        x_in_grid = max(0, x - self._row_label_width)

        percent_along = min(1.0, x_in_grid / self.grid_width)
        minutes_from_start = day_minutes * percent_along

        return TIME_START.addSecs(int(minutes_from_start * 60))

    def _snap_time(self, time: QTime) -> QTime:
        total_minutes = time.hour() * 60 + time.minute()
        snapped_minutes = round(total_minutes / 15) * 15

        return QTime(snapped_minutes // 60, snapped_minutes % 60)

    def _crop_to_task_timespan(self, timespan: Timespan, task: Task) -> Timespan | None:
        start = timespan.start
        end = timespan.end
        best_fitting_task_timespan = max(task.timespans, key=lambda span: span.overlap_minutes(timespan))

        if best_fitting_task_timespan.overlap_minutes(timespan) < 15:
            return None

        cropped_start = max(start, best_fitting_task_timespan.start)
        cropped_end = min(end, best_fitting_task_timespan.end)

        return Timespan(cropped_start, cropped_end)

    def _assignment_at_point(self, pos: QPoint) -> ID | None:
        for id, assignment in self._assignments:
            task_row = self.task_id_to_row_map[assignment.task_id]
            rect = self._get_rect_for_task_timespan(task_row=task_row, timespan=assignment.timespan)
            if rect.contains(pos):
                return id

        return None

    def set_tasks(self, tasks: list[tuple[ID, Task]]) -> None:
        self._tasks = tasks
        if not self._tasks:
            self._row_label_width = 20
        else:
            self._row_label_width = max(self._font_metrics.horizontalAdvance(task.name) for _, task in self._tasks) + 20
        self.task_id_to_row_map = {id: i for i, (id, _) in enumerate(self._tasks)}
        self.update()

    def set_employees(self, employees: list[tuple[ID, Employee]]) -> None:
        self._employees = employees
        self.update()

    def set_assignments(self, assignments: list[tuple[ID, Assignment]]) -> None:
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
            for timespan in task.timespans:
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
        for _, assignment in self._assignments:
            task_row = self.task_id_to_row_map[assignment.task_id]

            rect = self._get_rect_for_task_timespan(task_row, assignment.timespan)

            painter.save()
            rect_path = QPainterPath()
            rect_path.addRoundedRect(rect, 5, 5)
            painter.fillPath(rect_path, employee_color(assignment.employee_id))
            painter.setPen(self._color_palette.text().color())
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, self._employees[assignment.employee_id][1].name)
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
