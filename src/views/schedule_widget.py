from typing import override

from PySide6.QtCore import QPoint, QRect, QRectF, QSize, Qt, QTime, Signal
from PySide6.QtGui import (
    QColor,
    QContextMenuEvent,
    QFont,
    QFontMetrics,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPalette,
    QResizeEvent,
)
from PySide6.QtWidgets import QDialog, QMenu, QScrollArea, QSizePolicy, QWidget

from ..assignment import Assignment
from ..colors import legible_text_color
from ..employee import Employee
from ..painting import draw_note_label, rect_for_timespan
from ..task import Task
from ..timespan import STEP_MINUTES, GroupTimespan, Timespan, snap_to_step
from ..types import ID
from .edit_assignment_dialog import EditAssignmentDialog

TIME_START = QTime(7, 30)
TIME_END = QTime(17, 0)
TIME_INTERVAL_MINUTES = 30


class ScheduleWidget(QWidget):
    # Emitted when the row/label geometry changed, so the time header can
    # follow without having to repaint on every single event.
    geometry_changed = Signal()
    assignment_created = Signal(Assignment)
    assignment_edited = Signal(ID, Assignment)
    assignment_deleted = Signal(ID)
    tasks_reordered = Signal(list)

    def __init__(
        self,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)

        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

        self._font = QFont()
        self._font_metrics = QFontMetrics(self._font)
        self.color_palette = QPalette()

        self.row_label_width = 20
        self.row_height = self._font.pointSize() + 12

        self._tasks: dict[ID, Task] = {}
        self._task_order: list[ID] = []
        self._assignments: dict[ID, Assignment] = {}
        self._employees: dict[ID, Employee] = {}

        self._row_task_ids: list[ID] = []
        self._task_id_to_start_row: dict[ID, int] = {}
        self._task_id_to_light_rows: dict[ID, list[int]] = {}
        self._task_id_to_mid_rows: dict[ID, list[int]] = {}
        self._task_id_to_total_rows: dict[ID, int] = {}

        self._assignment_regions: dict[ID, QRectF] = {}

        self._current_employee_id = -1

        self._is_dragging = False
        self._drag_start_pos = QPoint(0, 0)
        self._drag_row: int = 0
        self._drag_task_id: ID = 0
        self._ghost_rect: QRectF | None = None

        self._is_reordering = False
        self._reorder_task_id: ID = 0
        self._reorder_insert_index: int | None = None
        self._reorder_indicator_y: float | None = None

        self._scroll_area: QScrollArea | None = None
        self._auto_scroll_margin = 20
        self._auto_scroll_step = 10

        self.update()

    @override
    def sizeHint(self) -> QSize:
        return QSize(self.row_label_width + 1000, self._content_height())

    @override
    def minimumSizeHint(self) -> QSize:
        return QSize(self.row_label_width + 300, self._content_height())

    @override
    def resizeEvent(self, event: QResizeEvent) -> None:
        # The cached bar rectangles are in pixels, so they have to be rebuilt
        # when the width changes. This is the widget's own geometry only - it
        # deliberately does not refresh the model views for every other day.
        super().resizeEvent(event)
        self._update_geometry()

    @override
    def paintEvent(self, _: QPaintEvent):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        self.draw_headers_and_grid(painter)
        self.draw_assignments(painter)

        if self._ghost_rect and self._current_employee_id != -1:
            painter.save()
            color = QColor(self._employees[self._current_employee_id].color)
            color.setAlpha(150)
            painter.fillRect(self._ghost_rect, color)
            painter.restore()

        if self._is_reordering and self._reorder_indicator_y is not None:
            painter.save()
            pen = painter.pen()
            pen.setWidth(3)
            pen.setColor(self.color_palette.highlight().color())
            painter.setPen(pen)
            y = int(self._reorder_indicator_y)
            painter.drawLine(0, y, self.row_label_width + self.grid_width, y)
            painter.restore()

    @override
    def mousePressEvent(self, event: QMouseEvent) -> None:
        if (
            event.button() == Qt.MouseButton.LeftButton
            and event.pos().x() < self.row_label_width
        ):
            if not self._row_task_ids:
                return
            row = int(event.pos().y() / self.row_height)
            if row < len(self._row_task_ids):
                self._is_reordering = True
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
                self._reorder_task_id = self._row_task_ids[row]
                self._reorder_insert_index = None
                self._reorder_indicator_y = None
                event.accept()
                return

        if self._current_employee_id == -1:
            return
        if (
            event.button() == Qt.MouseButton.LeftButton
            and event.pos().x() >= self.row_label_width
        ):
            row = int(event.pos().y() / self.row_height)
            if row < len(self._row_task_ids):
                self._is_dragging = True
                self._drag_start_pos = event.pos()
                self._drag_row = row
                self._drag_task_id = self._row_task_ids[row]
                event.accept()

    @override
    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if not self._is_reordering and not self._is_dragging:
            if event.pos().x() < self.row_label_width and self._row_task_ids:
                self.setCursor(Qt.CursorShape.OpenHandCursor)
            else:
                self.unsetCursor()

        if self._is_reordering:
            self._auto_scroll_for_reorder(event.pos())
            if not self._row_task_ids or not self._task_order:
                return
            row = int(event.pos().y() / self.row_height)
            row = max(0, min(row, len(self._row_task_ids) - 1))
            target_task_id = self._row_task_ids[row]
            target_index = self._task_order.index(target_task_id)
            start_row = self._task_id_to_start_row[target_task_id]
            total_rows = self._task_id_to_total_rows[target_task_id]
            mid_row = start_row + (total_rows / 2)
            insert_index = target_index if row < mid_row else target_index + 1

            if insert_index <= 0:
                indicator_y = 0
            elif insert_index >= len(self._task_order):
                indicator_y = self._content_height()
            else:
                indicator_task_id = self._task_order[insert_index]
                indicator_y = (
                    self._task_id_to_start_row[indicator_task_id] * self.row_height
                )

            self._reorder_insert_index = insert_index
            self._reorder_indicator_y = indicator_y
            self.update()
            event.accept()
            return

        if self._current_employee_id == -1:
            return
        if not self._is_dragging:
            return

        dragged_timespan = self._dragged_timespan(event.pos())
        cropped_timespan = (
            self._crop_to_task_timespan(
                timespan=dragged_timespan,
                task=self._tasks[self._drag_task_id],
            )
            if dragged_timespan is not None
            else None
        )

        if cropped_timespan:
            self._ghost_rect = self._get_rect_for_timespan(
                start_row=self._drag_row, timespan=cropped_timespan
            )
        else:
            self._ghost_rect = None

        self.update()
        event.accept()

    @override
    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._is_reordering:
            if self._task_order and self._reorder_insert_index is not None:
                current_index = self._task_order.index(self._reorder_task_id)
                insert_index = self._reorder_insert_index
                if insert_index > current_index:
                    insert_index -= 1
                if insert_index != current_index:
                    task_id = self._task_order.pop(current_index)
                    self._task_order.insert(insert_index, task_id)
                    self._update_geometry()
                    self.update()
                    self.tasks_reordered.emit(self._task_order.copy())

            self._is_reordering = False
            self._reorder_task_id = 0
            self._reorder_insert_index = None
            self._reorder_indicator_y = None
            self.unsetCursor()
            self.update()
            event.accept()
            return

        if self._current_employee_id == -1:
            return
        if not self._is_dragging:
            return

        # Whatever happens below, the drag is over. Resetting first means an
        # early return cannot leave the widget stuck mid-drag.
        self._is_dragging = False
        self._ghost_rect = None
        self.update()

        dragged_timespan = self._dragged_timespan(event.pos())
        if dragged_timespan is None:
            return

        cropped_timespan = self._crop_to_task_timespan(
            timespan=dragged_timespan, task=self._tasks[self._drag_task_id]
        )

        if cropped_timespan is not None:
            self.assignment_created.emit(
                Assignment(
                    employee_id=self._current_employee_id,
                    task_id=self._drag_task_id,
                    timespan=cropped_timespan,
                )
            )

    @override
    def leaveEvent(self, event) -> None:
        if not self._is_reordering:
            self.unsetCursor()
        super().leaveEvent(event)

    @override
    def contextMenuEvent(self, event: QContextMenuEvent) -> None:
        task_id_slot = self._task_slot_at_point(event.pos())
        if task_id_slot is None:
            super().contextMenuEvent(event)
            return

        task_id, slot = task_id_slot

        menu = QMenu(self)
        create_action = menu.addAction("Zuteilen")
        edit_action = menu.addAction("Bearbeiten")
        delete_action = menu.addAction("Löschen")

        if self._current_employee_id == -1:
            create_action.setEnabled(False)

        assignment_id = self._assignment_at_point(event.pos())
        if assignment_id is None:
            edit_action.setEnabled(False)
            delete_action.setEnabled(False)

        chosen = menu.exec(event.globalPos())

        if chosen is create_action:
            self._open_create_dialog(task_id, slot)
            event.accept()
            return

        if chosen is edit_action and assignment_id is not None:
            self._open_edit_dialog(assignment_id)
            event.accept()
            return

        if chosen is delete_action and assignment_id is not None:
            self.assignment_deleted.emit(assignment_id)
            event.accept()
            return

        event.ignore()

    @override
    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        assignment_id = self._assignment_at_point(event.pos())
        if assignment_id is None:
            event.ignore()
            return

        self._open_edit_dialog(assignment_id)
        event.accept()

    def _open_create_dialog(self, task_id: ID, slot: Timespan) -> None:
        if self._current_employee_id == -1:
            return

        task = self._tasks[task_id]
        dialog = EditAssignmentDialog(
            employee_name=self._employees[self._current_employee_id].name,
            task_name=task.name,
            slot=slot,
            start=slot.start,
            end=slot.end,
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        self.assignment_created.emit(
            Assignment(
                employee_id=self._current_employee_id,
                task_id=task_id,
                timespan=dialog.get_timespan(),
                note=dialog.get_note(),
            )
        )

    def _open_edit_dialog(self, assignment_id: ID) -> None:
        assignment = self._assignments[assignment_id]
        task = self._tasks[assignment.task_id]

        slot = self._slot_for_timespan(task, assignment.timespan)
        if slot is None:
            return

        dialog = EditAssignmentDialog(
            employee_name=self._employees[assignment.employee_id].name,
            task_name=task.name,
            slot=slot,
            start=assignment.timespan.start,
            end=assignment.timespan.end,
            note=assignment.note,
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        # One signal, so the model can validate the change and keep the old
        # assignment if the new one is rejected.
        self.assignment_edited.emit(
            assignment_id,
            Assignment(
                employee_id=assignment.employee_id,
                task_id=assignment.task_id,
                timespan=dialog.get_timespan(),
                note=dialog.get_note(),
            ),
        )

    @staticmethod
    def _slot_for_timespan(task: Task, timespan: Timespan) -> GroupTimespan | None:
        for slot in task.slots:
            if slot.overlaps(timespan):
                return slot
        return None

    def _update_geometry(self) -> None:
        if not self._tasks:
            self.row_label_width = 20
        else:
            self.row_label_width = (
                max(
                    self._font_metrics.horizontalAdvance(task.name)
                    for task in self._tasks.values()
                )
                + 20
            )

        self._task_id_to_start_row.clear()
        self._task_id_to_light_rows.clear()
        self._task_id_to_mid_rows.clear()
        self._task_id_to_total_rows.clear()
        self._row_task_ids.clear()

        current_row = 0
        for task_id in self._task_order:
            task = self._tasks[task_id]
            task_assignment_timespans = [
                assignment.timespan
                for assignment in self._assignments.values()
                if assignment.task_id == task_id
            ]

            light_rows = []
            mid_rows = []
            total_rows = 1

            for slot in task.slots:
                light_rows.append(slot.min_people)
                mid_rows.append(
                    min(
                        max(
                            slot.min_people,
                            slot.concurrent_overlaps(task_assignment_timespans),
                        )
                        + 1,
                        slot.max_people,
                    )
                )
                total_rows = max(
                    total_rows,
                    mid_rows[-1],
                    slot.concurrent_overlaps(task_assignment_timespans),
                )

            self._task_id_to_start_row[task_id] = current_row
            for _ in range(total_rows):
                self._row_task_ids.append(task_id)

            self._task_id_to_light_rows[task_id] = light_rows
            self._task_id_to_mid_rows[task_id] = mid_rows
            self._task_id_to_total_rows[task_id] = total_rows

            current_row += self._task_id_to_total_rows[task_id]

        self._assignment_regions.clear()

        for assignment_id, assignment in self._assignments.items():
            competing_regions = []
            for other_id, other_region in self._assignment_regions.items():
                if assignment.timespan.overlaps(self._assignments[other_id].timespan):
                    competing_regions.append(other_region)

            row = self._task_id_to_start_row[assignment.task_id]
            rect = self._get_rect_for_timespan(
                start_row=row, timespan=assignment.timespan
            )
            while any(
                rect.intersects(other_region) for other_region in competing_regions
            ):
                row += 1
                rect = self._get_rect_for_timespan(
                    start_row=row, timespan=assignment.timespan
                )

            self._assignment_regions[assignment_id] = rect

        self.setMinimumHeight(self._content_height())
        self.updateGeometry()
        self.geometry_changed.emit()

    def _content_height(self) -> int:
        return max(1, len(self._row_task_ids)) * self.row_height

    def _time_from_x(self, x: int) -> QTime:
        day_minutes = TIME_START.secsTo(TIME_END) / 60
        x_in_grid = max(0, x - self.row_label_width)

        percent_along = min(1.0, x_in_grid / self.grid_width)
        minutes_from_start = day_minutes * percent_along

        return TIME_START.addSecs(int(minutes_from_start * 60))

    def _dragged_timespan(self, pos: QPoint) -> Timespan | None:
        """The snapped span between the drag origin and ``pos``, if non-empty."""
        snapped_start = snap_to_step(self._time_from_x(self._drag_start_pos.x()))
        snapped_end = snap_to_step(self._time_from_x(pos.x()))

        if snapped_start == snapped_end:
            return None

        if snapped_start > snapped_end:
            snapped_start, snapped_end = snapped_end, snapped_start

        return Timespan(snapped_start, snapped_end)

    def _crop_to_task_timespan(self, timespan: Timespan, task: Task) -> Timespan | None:
        if not task.slots:
            return None

        best_fitting_task_timespan = max(
            task.slots, key=lambda slot: slot.overlap_minutes(timespan)
        )

        if best_fitting_task_timespan.overlap_minutes(timespan) < STEP_MINUTES:
            return None

        cropped_start = max(timespan.start, best_fitting_task_timespan.start)
        cropped_end = min(timespan.end, best_fitting_task_timespan.end)

        return Timespan(cropped_start, cropped_end)

    def _task_slot_at_point(self, pos: QPoint) -> tuple[ID, GroupTimespan] | None:
        row = pos.y() // self.row_height
        if row < 0 or row >= len(self._row_task_ids):
            return None
        task_id = self._row_task_ids[row]
        time = self._time_from_x(pos.x())
        for slot in self._tasks[task_id].slots:
            if slot.contains(time):
                return task_id, slot

        return None

    def _assignment_at_point(self, pos: QPoint) -> ID | None:
        for id, rect in self._assignment_regions.items():
            if rect.contains(pos):
                return id

        return None

    def set_current_employee_id(self, employee_id: ID) -> None:
        self._current_employee_id = employee_id

    def set_tasks(self, tasks: list[tuple[ID, Task]], update: bool = True) -> None:
        self._tasks = dict(tasks)
        self._task_order = [task_id for task_id, _ in tasks]
        if update:
            self._update_geometry()
            self.update()

    def set_scroll_area(self, scroll_area: QScrollArea | None) -> None:
        self._scroll_area = scroll_area

    def set_employees(
        self, employees: list[tuple[ID, Employee]], update: bool = True
    ) -> None:
        self._employees = dict(employees)
        if update:
            self.update()

    def set_assignments(
        self, assignments: list[tuple[ID, Assignment]], update: bool = True
    ) -> None:
        self._assignments = dict(assignments)
        if update:
            self._update_geometry()
            self.update()

    @property
    def grid_width(self) -> int:
        # Never zero: _time_from_x and _get_rect_for_timespan divide by this,
        # and row_label_width grows with the longest task name.
        return max(1, self.width() - self.row_label_width - 30)

    def draw_headers_and_grid(self, painter: QPainter):
        painter.save()

        # Task header background
        painter.fillRect(
            0, 0, self.row_label_width, self.height(), self.color_palette.midlight()
        )

        # Grid background
        painter.fillRect(
            self.row_label_width,
            0,
            self.grid_width,
            self.height(),
            self.color_palette.dark(),
        )

        # Task labels, slot rectangles and horizontal lines
        font = QFont()
        font.setBold(True)
        painter.setFont(font)
        for task_id in self._task_order:
            task = self._tasks[task_id]
            rect = QRect(
                0,
                self._task_id_to_start_row[task_id] * self.row_height,
                self.row_label_width,
                self.row_height * self._task_id_to_total_rows[task_id],
            )
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, task.name)

            y_pos = (
                self._task_id_to_start_row[task_id]
                + self._task_id_to_total_rows[task_id]
            ) * self.row_height
            painter.drawLine(0, y_pos, self.row_label_width + self.grid_width, y_pos)

            # Empty slots
            for slot, light_rows, mid_rows in zip(
                task.slots,
                self._task_id_to_light_rows[task_id],
                self._task_id_to_mid_rows[task_id],
            ):
                if mid_rows > 0:
                    rect = self._get_rect_for_timespan(
                        start_row=self._task_id_to_start_row[task_id],
                        num_rows=mid_rows,
                        timespan=slot,
                    )
                    painter.fillRect(rect, self.color_palette.mid())

                if light_rows > 0:
                    rect = self._get_rect_for_timespan(
                        start_row=self._task_id_to_start_row[task_id],
                        num_rows=light_rows,
                        timespan=slot,
                    )
                    painter.fillRect(rect, self.color_palette.light())

        # Time labels and vertical lines
        total_minutes = TIME_START.secsTo(TIME_END) / 60

        current_time = TIME_START
        while current_time <= TIME_END:
            minutes_from_start = TIME_START.secsTo(current_time) / 60
            x_pos = self.row_label_width + int(
                minutes_from_start / total_minutes * self.grid_width
            )

            painter.drawLine(x_pos, 0, x_pos, self.height())
            current_time = current_time.addSecs(60 * TIME_INTERVAL_MINUTES)

        painter.restore()

    def draw_assignments(self, painter: QPainter):
        for id, rect in self._assignment_regions.items():
            assignment = self._assignments[id]
            painter.save()
            rect_path = QPainterPath()
            rect_path.addRoundedRect(rect, 5, 5)
            bg_color = self._employees[assignment.employee_id].color
            painter.fillPath(rect_path, bg_color)
            painter.setPen(legible_text_color(bg_color))
            font = painter.font()
            font.setBold(True)
            painter.setFont(font)
            painter.drawText(
                rect,
                Qt.AlignmentFlag.AlignCenter | Qt.AlignmentFlag.AlignVCenter,
                self._employees[assignment.employee_id].name,
            )
            if assignment.note:
                draw_note_label(painter, rect, assignment.note, self._font)
            painter.restore()

    def _get_rect_for_timespan(
        self, timespan: Timespan, start_row: int, num_rows: int = 1
    ) -> QRectF:
        return rect_for_timespan(
            timespan=timespan,
            day_start=TIME_START,
            day_end=TIME_END,
            start_row=start_row,
            num_rows=num_rows,
            row_height=self.row_height,
            grid_width=self.grid_width,
            row_label_width=self.row_label_width,
        )

    def _auto_scroll_for_reorder(self, pos: QPoint) -> None:
        if self._scroll_area is None:
            return
        viewport = self._scroll_area.viewport()
        viewport_pos = self.mapTo(viewport, pos)
        y = viewport_pos.y()
        height = viewport.height()
        bar = self._scroll_area.verticalScrollBar()
        if y < self._auto_scroll_margin:
            bar.setValue(bar.value() - self._auto_scroll_step)
        elif y > height - self._auto_scroll_margin:
            bar.setValue(bar.value() + self._auto_scroll_step)
