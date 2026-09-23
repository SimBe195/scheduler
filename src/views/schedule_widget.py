from collections.abc import Callable
from enum import Enum, auto
from functools import partial
from math import ceil
from typing import ClassVar, override

from PySide6.QtCore import QPoint, QRect, QRectF, QSize, Qt, QTime, Signal
from PySide6.QtGui import (
    QColor,
    QContextMenuEvent,
    QFont,
    QFontMetrics,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPalette,
    QResizeEvent,
)
from PySide6.QtWidgets import QApplication, QDialog, QMenu, QScrollArea, QSizePolicy, QToolButton, QWidget

from ..assignment import Assignment
from ..colors import legible_text_color
from ..employee import Employee
from ..painting import draw_note_label, rect_for_timespan
from ..task import Task
from ..timespan import STEP_MINUTES, GroupTimespan, Timespan, minutes_of_day, snap_to_step
from ..types import ID
from .edit_assignment_dialog import EditAssignmentDialog

TIME_START = QTime(7, 30)
TIME_END = QTime(17, 0)
TIME_INTERVAL_MINUTES = 30

# How close to a bar's edge the pointer has to be to grab it for resizing.
EDGE_GRAB_PX = 6
# A bar narrower than this is all edge, so it can only be resized, never moved.
MIN_WIDTH_FOR_MOVE_PX = 3 * EDGE_GRAB_PX
# The "+" button in the ruler corner is inset by this fraction of the task
# name column on each side, but never by less than the overhang plus a gap.
NEW_TASK_BUTTON_SIDE_RATIO = 0.125
# Visible air between the button and the overhanging time label.
LABEL_CLEARANCE_PX = 6
# Keeps the button a comfortable target at the narrowest column.
MIN_NEW_TASK_BUTTON_WIDTH = 80
TASK_TOGGLE_SIZE = 18
TASK_TOGGLE_MARGIN = 3
# The widest time label; half of the first one overhangs leftwards into the
# task name column, because it is centred on that column's right edge.
TIME_LABEL_SAMPLE = "00:00"
INVALID_PREVIEW_COLOR = QColor(200, 40, 40)
DRAG_LABEL_PADDING = 4
# Above and to the right of the pointer, clear of the cursor glyph.
DRAG_LABEL_OFFSET = QPoint(14, -28)


class DragMode(Enum):
    NONE = auto()
    CREATE = auto()  # drag on empty grid: paint a new assignment
    MOVE = auto()  # drag a bar: shift it in time and/or restack it
    RESIZE_START = auto()  # drag a bar's left edge
    RESIZE_END = auto()  # drag a bar's right edge
    REORDER_TASK = auto()  # drag a task label: reorder the task rows


class ScheduleWidget(QWidget):
    # Emitted when the row/label geometry changed, so the time header can
    # follow without having to repaint on every single event.
    geometry_changed = Signal()
    assignment_created = Signal(Assignment)
    assignment_edited = Signal(ID, Assignment)
    assignment_deleted = Signal(ID)
    # A create-drag was made with nobody selected to create it for.
    employee_required = Signal()
    tasks_reordered = Signal(list)
    task_edit_requested = Signal(ID)
    task_delete_requested = Signal(ID)
    assignments_reordered = Signal(list)

    def __init__(
        self,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)

        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self._font = QFont()
        self._font_metrics = QFontMetrics(self._font)
        self.color_palette = QPalette()

        self.row_label_width = 20
        self.row_height = self._font.pointSize() + 12

        self._tasks: dict[ID, Task] = {}
        self._task_order: list[ID] = []
        self._collapsed_task_ids: set[ID] = set()
        self._hidden_task_ids: set[ID] = set()
        self._task_toggle_buttons: dict[ID, QToolButton] = {}
        self._assignments: dict[ID, Assignment] = {}
        self._employees: dict[ID, Employee] = {}
        self._hidden_employee_ids: set[ID] = set()

        self._row_task_ids: list[ID] = []
        self._task_id_to_start_row: dict[ID, int] = {}
        self._task_id_to_light_rows: dict[ID, list[int]] = {}
        self._task_id_to_mid_rows: dict[ID, list[int]] = {}
        self._task_id_to_total_rows: dict[ID, int] = {}

        self._assignment_order: list[ID] = []
        self._assignment_regions: dict[ID, QRectF] = {}
        self._assignment_rows: dict[ID, int] = {}

        self._current_employee_id = -1

        # State for the active drag gesture.
        self._drag_mode = DragMode.NONE
        self._drag_start_pos = QPoint(0, 0)
        self._drag_row: int = 0
        self._drag_task_id: ID = 0
        self._ghost_rect: QRectF | None = None

        # MOVE / RESIZE_*
        self._drag_assignment_id: ID = -1
        self._drag_origin_timespan: Timespan | None = None
        self._drag_preview_timespan: Timespan | None = None
        self._drag_preview_row: int = 0
        self._drag_preview_valid = True
        self._drag_swap_with_id: ID | None = None
        self._drag_passed_threshold = False
        self._drag_current_pos = QPoint(0, 0)
        self._applied_cursor: Qt.CursorShape | None = None
        self._hovered_assignment_id: ID | None = None

        # REORDER_TASK
        self._reorder_task_id: ID = 0
        self._reorder_insert_index: int | None = None
        self._reorder_indicator_y: float | None = None

        # Supplied by the owner to validate previews and committed changes.
        self._assignment_error: Callable[[ID | None, Assignment], str | None] | None = None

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
        # Cached bar rectangles depend on the widget width.
        super().resizeEvent(event)
        self._update_geometry()

    @override
    def paintEvent(self, _: QPaintEvent):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        self.draw_headers_and_grid(painter)
        self.draw_assignments(painter)

        self._draw_drag_preview(painter)
        self._draw_drag_label(painter)

        if self._drag_mode is DragMode.REORDER_TASK and self._reorder_indicator_y is not None:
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
        if event.button() != Qt.MouseButton.LeftButton:
            return

        pos = event.position().toPoint()
        self._drag_start_pos = pos
        self._drag_current_pos = pos
        self._drag_passed_threshold = False

        # Task label column: reorder task rows.
        if pos.x() < self.row_label_width:
            if self._task_toggle_at_point(pos) is not None:
                return
            if not self._row_task_ids:
                return
            row = int(pos.y() / self.row_height)
            if row < len(self._row_task_ids):
                self._drag_mode = DragMode.REORDER_TASK
                self._apply_cursor(pos)
                self._reorder_task_id = self._row_task_ids[row]
                self._reorder_insert_index = None
                self._reorder_indicator_y = None
                event.accept()
            return

        # On an existing bar: move or resize it. This does not need a selected
        # employee, because the assignment already has one.
        mode_and_id = self._drag_mode_at_point(pos)
        if mode_and_id is not None:
            mode, assignment_id = mode_and_id
            self._drag_mode = mode
            self._drag_assignment_id = assignment_id
            self._drag_origin_timespan = self._assignments[assignment_id].timespan
            self._drag_preview_timespan = None
            self._drag_preview_row = self._assignment_rows.get(assignment_id, 0)
            self._drag_swap_with_id = None
            self._drag_preview_valid = True
            self._apply_cursor(pos)
            event.accept()
            return

        # Empty grid: paint an assignment for the selected employee.
        row = int(pos.y() / self.row_height)
        if row < len(self._row_task_ids):
            if self._row_task_ids[row] in self._collapsed_task_ids:
                return
            self._drag_mode = DragMode.CREATE
            self._drag_row = row
            self._drag_task_id = self._row_task_ids[row]
            self._apply_cursor(pos)
            event.accept()

    @override
    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        pos = event.position().toPoint()

        if self._drag_mode is DragMode.NONE:
            self._apply_cursor(pos)
            self._hovered_assignment_id = self._assignment_at_point(pos)
            return

        self._drag_current_pos = pos

        if not self._drag_passed_threshold:
            travelled = (pos - self._drag_start_pos).manhattanLength()
            if travelled < QApplication.startDragDistance():
                return
            self._drag_passed_threshold = True

        if self._drag_mode is DragMode.REORDER_TASK:
            self._update_task_reorder(pos)
            event.accept()
            return

        if self._drag_mode in (DragMode.MOVE, DragMode.RESIZE_START, DragMode.RESIZE_END):
            self._auto_scroll(pos)
            self._update_drag_preview(pos)
            self.update()
            event.accept()
            return

        if self._drag_mode is DragMode.CREATE:
            dragged_timespan = self._dragged_timespan(pos)
            cropped_timespan = (
                self._crop_to_task_timespan(
                    timespan=dragged_timespan,
                    task=self._tasks[self._drag_task_id],
                )
                if dragged_timespan is not None
                else None
            )

            self._drag_preview_timespan = cropped_timespan
            if cropped_timespan:
                self._ghost_rect = self._get_rect_for_timespan(start_row=self._drag_row, timespan=cropped_timespan)
            else:
                self._ghost_rect = None

            self.update()
            event.accept()

    def _update_task_reorder(self, pos: QPoint) -> None:
        self._auto_scroll(pos)
        visible_order = [task_id for task_id in self._task_order if task_id not in self._hidden_task_ids]
        if not self._row_task_ids or not visible_order:
            return
        row = int(pos.y() / self.row_height)
        row = max(0, min(row, len(self._row_task_ids) - 1))
        target_task_id = self._row_task_ids[row]
        target_index = visible_order.index(target_task_id)
        start_row = self._task_id_to_start_row[target_task_id]
        total_rows = self._task_id_to_total_rows[target_task_id]
        mid_row = start_row + (total_rows / 2)
        insert_index = target_index if row < mid_row else target_index + 1

        if insert_index <= 0:
            indicator_y = 0
        elif insert_index >= len(visible_order):
            indicator_y = self._content_height()
        else:
            indicator_task_id = visible_order[insert_index]
            indicator_y = self._task_id_to_start_row[indicator_task_id] * self.row_height

        self._reorder_insert_index = insert_index
        self._reorder_indicator_y = indicator_y
        self.update()

    @override
    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return

        mode = self._drag_mode
        if mode is DragMode.NONE:
            return

        if mode is DragMode.REORDER_TASK:
            self._commit_task_reorder()
        elif mode in (DragMode.MOVE, DragMode.RESIZE_START, DragMode.RESIZE_END):
            self._commit_assignment_drag()
        elif mode is DragMode.CREATE:
            self._commit_create(event.position().toPoint())

        self._end_drag()
        self._apply_cursor(event.position().toPoint())
        event.accept()

    def _commit_task_reorder(self) -> None:
        visible_order = [task_id for task_id in self._task_order if task_id not in self._hidden_task_ids]
        if not visible_order or self._reorder_insert_index is None:
            return

        current_index = visible_order.index(self._reorder_task_id)
        insert_index = self._reorder_insert_index
        if insert_index > current_index:
            insert_index -= 1
        if insert_index == current_index:
            return

        task_id = visible_order.pop(current_index)
        visible_order.insert(insert_index, task_id)
        visible_iter = iter(visible_order)
        self._task_order = [
            original if original in self._hidden_task_ids else next(visible_iter)
            for original in self._task_order
        ]
        self._update_geometry()
        self.update()
        self.tasks_reordered.emit(self._task_order.copy())

    def _commit_create(self, pos: QPoint) -> None:
        dragged_timespan = self._dragged_timespan(pos)
        if dragged_timespan is None:
            return

        cropped_timespan = self._crop_to_task_timespan(timespan=dragged_timespan, task=self._tasks[self._drag_task_id])
        if cropped_timespan is None:
            return

        if self._current_employee_id == -1:
            self.employee_required.emit()
            return

        self.assignment_created.emit(
            Assignment(
                employee_id=self._current_employee_id,
                task_id=self._drag_task_id,
                timespan=cropped_timespan,
            )
        )

    @override
    def leaveEvent(self, event) -> None:
        self._hovered_assignment_id = None
        if self._drag_mode is DragMode.NONE:
            self._reset_cursor()
        super().leaveEvent(event)

    @override
    def contextMenuEvent(self, event: QContextMenuEvent) -> None:
        # The label column belongs to the task, the grid to its assignments.
        label_task_id = self._task_at_label_point(event.pos())
        if label_task_id is not None:
            self._show_task_menu(label_task_id, event)
            return

        task_id_slot = self._task_slot_at_point(event.pos())
        if task_id_slot is None:
            super().contextMenuEvent(event)
            return

        task_id, slot = task_id_slot

        menu = QMenu(self)
        create_action = menu.addAction("Zuteilen")
        edit_action = menu.addAction("Bearbeiten")
        delete_action = menu.addAction("Löschen")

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

    def _task_at_label_point(self, pos: QPoint) -> ID | None:
        """The task whose name label is at ``pos``, if any."""
        if pos.x() >= self.row_label_width:
            return None
        row = int(pos.y() / self.row_height)
        if 0 <= row < len(self._row_task_ids):
            return self._row_task_ids[row]
        return None

    def _show_task_menu(self, task_id: ID, event: QContextMenuEvent) -> None:
        menu = QMenu(self)
        edit_action = menu.addAction("Aufgabe bearbeiten...")
        delete_action = menu.addAction("Aufgabe löschen")

        chosen = menu.exec(event.globalPos())
        if chosen is edit_action:
            self.task_edit_requested.emit(task_id)
        elif chosen is delete_action:
            self.task_delete_requested.emit(task_id)
        event.accept()

    @override
    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace) and self.delete_hovered_assignment():
            event.accept()
            return
        super().keyPressEvent(event)

    def delete_hovered_assignment(self) -> bool:
        """Delete the bar under the pointer. Returns whether there was one."""
        assignment_id = self._hovered_assignment_id
        if assignment_id is None or assignment_id not in self._assignments:
            return False
        self.assignment_deleted.emit(assignment_id)
        return True

    @override
    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        pos = event.position().toPoint()

        label_task_id = self._task_at_label_point(pos)
        if label_task_id is not None:
            self.task_edit_requested.emit(label_task_id)
            event.accept()
            return

        assignment_id = self._assignment_at_point(pos)
        if assignment_id is None:
            event.ignore()
            return

        self._open_edit_dialog(assignment_id)
        event.accept()

    def _open_create_dialog(self, task_id: ID, slot: Timespan) -> None:
        if not self._employees:
            self.employee_required.emit()
            return

        task = self._tasks[task_id]
        dialog = EditAssignmentDialog(
            employees=self._employee_entries(),
            task_name=task.name,
            slot=slot,
            start=slot.start,
            end=slot.end,
            employee_id=self._current_employee_id if self._current_employee_id != -1 else None,
            assignment_error=self._dialog_validator(task_id, None),
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        employee_id = dialog.get_employee_id()
        if employee_id is None:
            return

        self.assignment_created.emit(
            Assignment(
                employee_id=employee_id,
                task_id=task_id,
                timespan=dialog.get_timespan(),
                note=dialog.get_note(),
            )
        )

    def _dialog_validator(self, task_id: ID, assignment_id: ID | None) -> "Callable[[ID, Timespan], str | None] | None":
        """A check the dialog can run before it closes."""
        if self._assignment_error is None:
            return None

        def validate(employee_id: ID, timespan: Timespan) -> str | None:
            assert self._assignment_error is not None
            return self._assignment_error(
                assignment_id,
                Assignment(employee_id=employee_id, task_id=task_id, timespan=timespan),
            )

        return validate

    def _employee_entries(self) -> list[tuple[ID, Employee]]:
        return list(self._employees.items())

    def _open_edit_dialog(self, assignment_id: ID) -> None:
        assignment = self._assignments[assignment_id]
        task = self._tasks[assignment.task_id]

        slot = self._slot_for_timespan(task, assignment.timespan)
        if slot is None:
            return

        dialog = EditAssignmentDialog(
            employees=self._employee_entries(),
            task_name=task.name,
            slot=slot,
            start=assignment.timespan.start,
            end=assignment.timespan.end,
            employee_id=assignment.employee_id,
            note=assignment.note,
            assignment_error=self._dialog_validator(assignment.task_id, assignment_id),
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        employee_id = dialog.get_employee_id()
        if employee_id is None:
            return

        # One signal, so the model can validate the change and keep the old
        # assignment if the new one is rejected.
        self.assignment_edited.emit(
            assignment_id,
            Assignment(
                employee_id=employee_id,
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

    # ------------------------------------------------------------------
    # Dragging an existing assignment
    # ------------------------------------------------------------------

    def _drag_mode_at_point(self, pos: QPoint) -> tuple[DragMode, ID] | None:
        """Which gesture a press at ``pos`` starts, if it lands on a bar."""
        assignment_id = self._assignment_at_point(pos)
        if assignment_id is None:
            return None

        rect = self._assignment_regions[assignment_id]
        if pos.x() - rect.left() <= EDGE_GRAB_PX:
            return DragMode.RESIZE_START, assignment_id
        if rect.right() - pos.x() <= EDGE_GRAB_PX:
            return DragMode.RESIZE_END, assignment_id
        if rect.width() < MIN_WIDTH_FOR_MOVE_PX:
            return DragMode.RESIZE_END, assignment_id
        return DragMode.MOVE, assignment_id

    def _minutes_dragged(self, pos: QPoint) -> int:
        """Horizontal pointer travel as whole step-minute units."""
        day_minutes = TIME_START.secsTo(TIME_END) / 60
        minutes = (pos.x() - self._drag_start_pos.x()) / self.grid_width * day_minutes
        return round(minutes / STEP_MINUTES) * STEP_MINUTES

    @staticmethod
    def _shift(time: QTime, minutes: int) -> QTime:
        """Move a time by whole minutes, clamping at the ends of the day.

        QTime.addSecs wraps around midnight, which turns a long drag into a
        time on the far side of the clock and defeats the clamps below.
        """
        total = max(0, min(minutes_of_day(time) + minutes, 24 * 60 - 1))
        return QTime(total // 60, total % 60)

    def _candidate_timespan(self, pos: QPoint) -> Timespan | None:
        """The timespan the current drag would produce, clamped to its slot."""
        origin = self._drag_origin_timespan
        if origin is None:
            return None

        assignment = self._assignments.get(self._drag_assignment_id)
        if assignment is None:
            return None
        slot = self._slot_for_timespan(self._tasks[assignment.task_id], origin)
        if slot is None:
            return None

        delta = self._minutes_dragged(pos)

        if self._drag_mode is DragMode.MOVE:
            duration = origin.total_minutes()
            start = self._shift(origin.start, delta)
            # Shift as a rigid block: clamp the start so the whole bar stays
            # inside the slot rather than letting it shrink at the boundary.
            earliest, latest = slot.start, self._shift(slot.end, -duration)
            start = max(earliest, min(start, latest))
            return Timespan(start, self._shift(start, duration))

        if self._drag_mode is DragMode.RESIZE_START:
            start = self._shift(origin.start, delta)
            start = max(slot.start, min(start, self._shift(origin.end, -STEP_MINUTES)))
            return Timespan(start, origin.end)

        if self._drag_mode is DragMode.RESIZE_END:
            end = self._shift(origin.end, delta)
            end = min(slot.end, max(end, self._shift(origin.start, STEP_MINUTES)))
            return Timespan(origin.start, end)

        return None

    def _stack_swap_target(self, pos: QPoint, candidate: Timespan) -> tuple[int, ID | None]:
        """The row a vertical drag points at, and the bar to swap with.

        Vertical movement is confined to the dragged assignment's own task, so
        a drag can restack a bar but never re-task it.
        """
        assignment = self._assignments.get(self._drag_assignment_id)
        if assignment is None:
            return self._drag_preview_row, None

        task_id = assignment.task_id
        start_row = self._task_id_to_start_row[task_id]
        last_row = start_row + self._task_id_to_total_rows[task_id] - 1

        row_delta = round((pos.y() - self._drag_start_pos.y()) / self.row_height)
        target_row = self._assignment_rows.get(self._drag_assignment_id, start_row) + row_delta
        target_row = max(start_row, min(target_row, last_row))

        for other_id, other_row in self._assignment_rows.items():
            if other_id == self._drag_assignment_id or other_row != target_row:
                continue
            other = self._assignments[other_id]
            if other.task_id == task_id and other.timespan.overlaps(candidate):
                return target_row, other_id

        return target_row, None

    def _update_drag_preview(self, pos: QPoint) -> None:
        candidate = self._candidate_timespan(pos)
        if candidate is None:
            self._drag_preview_timespan = None
            self._ghost_rect = None
            return

        self._drag_preview_timespan = candidate
        self._drag_preview_row, self._drag_swap_with_id = self._stack_swap_target(pos, candidate)
        self._drag_preview_valid = self._is_candidate_valid(candidate)
        self._ghost_rect = self._get_rect_for_timespan(start_row=self._drag_preview_row, timespan=candidate)

    def _is_candidate_valid(self, candidate: Timespan) -> bool:
        assignment = self._assignments.get(self._drag_assignment_id)
        if assignment is None:
            return False
        if self._assignment_error is None:
            return True
        return (
            self._assignment_error(
                self._drag_assignment_id,
                Assignment(
                    employee_id=assignment.employee_id,
                    task_id=assignment.task_id,
                    timespan=candidate,
                    note=assignment.note,
                ),
            )
            is None
        )

    def _commit_assignment_drag(self) -> None:
        """Apply a finished move/resize. An invalid drop is simply dropped."""
        assignment = self._assignments.get(self._drag_assignment_id)
        candidate = self._drag_preview_timespan
        origin = self._drag_origin_timespan

        if assignment is None or candidate is None or origin is None or not self._drag_passed_threshold:
            return
        if not self._drag_preview_valid:
            return

        swap_with_id = self._drag_swap_with_id
        timespan_changed = candidate != origin

        # Restack before the edit refreshes the model order.
        if swap_with_id is not None:
            self._swap_in_order(self._drag_assignment_id, swap_with_id)

        if timespan_changed:
            self.assignment_edited.emit(
                self._drag_assignment_id,
                Assignment(
                    employee_id=assignment.employee_id,
                    task_id=assignment.task_id,
                    timespan=candidate,
                    note=assignment.note,
                ),
            )

    def _swap_in_order(self, assignment_id: ID, other_id: ID) -> None:
        order = self._assignment_order
        if assignment_id not in order or other_id not in order:
            return
        first, second = order.index(assignment_id), order.index(other_id)
        order[first], order[second] = order[second], order[first]
        self._update_geometry()
        self.update()
        self.assignments_reordered.emit(order.copy())

    def _end_drag(self) -> None:
        self._drag_mode = DragMode.NONE
        self._drag_assignment_id = -1
        self._drag_origin_timespan = None
        self._drag_preview_timespan = None
        self._drag_swap_with_id = None
        self._drag_preview_valid = True
        self._drag_passed_threshold = False
        self._ghost_rect = None
        self._reorder_task_id = 0
        self._reorder_insert_index = None
        self._reorder_indicator_y = None
        self._reset_cursor()
        self.update()

    # What the pointer will do if pressed here, and what it is doing now.
    _HOVER_CURSORS: ClassVar[dict[DragMode, Qt.CursorShape]] = {
        DragMode.REORDER_TASK: Qt.CursorShape.OpenHandCursor,
        DragMode.MOVE: Qt.CursorShape.SizeAllCursor,
        DragMode.RESIZE_START: Qt.CursorShape.SizeHorCursor,
        DragMode.RESIZE_END: Qt.CursorShape.SizeHorCursor,
        DragMode.CREATE: Qt.CursorShape.CrossCursor,
    }
    _ACTIVE_CURSORS: ClassVar[dict[DragMode, Qt.CursorShape]] = {
        **_HOVER_CURSORS,
        # A held task label is a closed hand, matching the open hand on hover.
        DragMode.REORDER_TASK: Qt.CursorShape.ClosedHandCursor,
    }

    def _hover_mode_at_point(self, pos: QPoint) -> DragMode:
        """The gesture a press at ``pos`` would start."""
        if pos.x() < self.row_label_width:
            if self._task_toggle_at_point(pos) is not None:
                return DragMode.NONE
            return DragMode.REORDER_TASK if self._row_task_ids else DragMode.NONE

        mode_and_id = self._drag_mode_at_point(pos)
        if mode_and_id is not None:
            return mode_and_id[0]

        # Empty grid inside a task row: a drag here paints a new assignment,
        # but only once an employee is selected to paint with.
        if self._current_employee_id == -1:
            return DragMode.NONE
        row = int(pos.y() / self.row_height)
        if 0 <= row < len(self._row_task_ids) and self._row_task_ids[row] not in self._collapsed_task_ids:
            return DragMode.CREATE
        return DragMode.NONE

    def _cursor_for_hover(self, pos: QPoint) -> Qt.CursorShape | None:
        return self._HOVER_CURSORS.get(self._hover_mode_at_point(pos))

    def _reset_cursor(self) -> None:
        self._applied_cursor = None
        self.unsetCursor()

    def _apply_cursor(self, pos: QPoint) -> None:
        """Set the cursor for whatever is under (or held by) the pointer."""
        if self._drag_mode is DragMode.NONE:
            cursor = self._cursor_for_hover(pos)
        else:
            cursor = self._ACTIVE_CURSORS.get(self._drag_mode)

        # Mouse tracking means this runs on every pointer move, so only touch
        # the cursor when it actually changes.
        if cursor == self._applied_cursor:
            return
        self._applied_cursor = cursor

        if cursor is None:
            self.unsetCursor()
        else:
            self.setCursor(cursor)

    def _update_geometry(self) -> None:
        visible_tasks = (task for task_id, task in self._tasks.items() if task_id not in self._hidden_task_ids)
        widths = [self._font_metrics.horizontalAdvance(task.name) for task in visible_tasks]
        if not widths:
            widest = 0
        else:
            widest = max(widths) + 20 + TASK_TOGGLE_SIZE + TASK_TOGGLE_MARGIN
        self.row_label_width = max(self.minimum_row_label_width(), widest)

        self._task_id_to_start_row.clear()
        self._task_id_to_light_rows.clear()
        self._task_id_to_mid_rows.clear()
        self._task_id_to_total_rows.clear()
        self._row_task_ids.clear()

        current_row = 0
        for task_id in self._task_order:
            button = self._task_toggle_buttons[task_id]
            if task_id in self._hidden_task_ids:
                button.hide()
                continue
            button.show()
            task = self._tasks[task_id]
            collapsed = task_id in self._collapsed_task_ids
            task_assignment_timespans = [
                assignment.timespan
                for assignment in self._assignments.values()
                if assignment.task_id == task_id and assignment.employee_id not in self._hidden_employee_ids
            ]

            light_rows = []
            mid_rows = []
            total_rows = 1

            for slot in (() if collapsed else task.slots):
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

            button.setText("▶" if collapsed else "▼")
            button.setToolTip("Aufgabe ausklappen" if collapsed else "Aufgabe einklappen")
            button.setGeometry(
                self.row_label_width - TASK_TOGGLE_SIZE - TASK_TOGGLE_MARGIN,
                self._task_id_to_start_row[task_id] * self.row_height + TASK_TOGGLE_MARGIN,
                TASK_TOGGLE_SIZE,
                TASK_TOGGLE_SIZE,
            )

        self._assignment_regions.clear()
        self._assignment_rows.clear()

        # Bars are packed first-fit in _assignment_order, so that order is
        # exactly "which bar sits on which row" - which is what a vertical
        # drag rewrites.
        for assignment_id in self._assignment_order:
            assignment = self._assignments.get(assignment_id)
            if (
                assignment is None
                or assignment.task_id not in self._task_id_to_start_row
                or assignment.task_id in self._collapsed_task_ids
                or assignment.employee_id in self._hidden_employee_ids
            ):
                continue

            competing_regions = [
                self._assignment_regions[other_id]
                for other_id in self._assignment_regions
                if assignment.timespan.overlaps(self._assignments[other_id].timespan)
            ]

            start_row = self._task_id_to_start_row[assignment.task_id]
            last_row = start_row + self._task_id_to_total_rows[assignment.task_id] - 1

            row = start_row
            rect = self._get_rect_for_timespan(start_row=row, timespan=assignment.timespan)
            while row < last_row and any(rect.intersects(other) for other in competing_regions):
                row += 1
                rect = self._get_rect_for_timespan(start_row=row, timespan=assignment.timespan)

            self._assignment_regions[assignment_id] = rect
            self._assignment_rows[assignment_id] = row

        self.setMinimumHeight(self._content_height())
        self.updateGeometry()
        self.geometry_changed.emit()

    def label_overhang(self) -> int:
        """How far the first time label reaches into the task name column.

        Labels are centred on their tick and the first tick sits on the
        column's right edge, so half of "07:30" hangs over it.
        """
        return ceil(self._font_metrics.horizontalAdvance(TIME_LABEL_SAMPLE) / 2)

    def new_task_button_inset(self) -> int:
        """Side inset for the "+" button in the ruler corner.

        Normally a fraction of the column, but never so small that the button
        ends up flush against the overhanging label.
        """
        return max(
            round(self.row_label_width * NEW_TASK_BUTTON_SIDE_RATIO),
            self.label_overhang() + LABEL_CLEARANCE_PX,
        )

    def minimum_row_label_width(self) -> int:
        """Narrowest the task name column may get.

        Enough for the clearance on both sides plus a button worth clicking.
        """
        return 2 * (self.label_overhang() + LABEL_CLEARANCE_PX) + MIN_NEW_TASK_BUTTON_WIDTH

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

        best_fitting_task_timespan = max(task.slots, key=lambda slot: slot.overlap_minutes(timespan))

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
        if task_id in self._collapsed_task_ids:
            return None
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
        self._collapsed_task_ids.intersection_update(self._tasks)
        self._hidden_task_ids.intersection_update(self._tasks)
        for task_id in list(self._task_toggle_buttons):
            if task_id not in self._tasks:
                button = self._task_toggle_buttons.pop(task_id)
                button.hide()
                button.deleteLater()
        for task_id in self._task_order:
            if task_id not in self._task_toggle_buttons:
                button = QToolButton(self)
                button.setAutoRaise(True)
                button.setCursor(Qt.CursorShape.PointingHandCursor)
                button.clicked.connect(partial(self.toggle_task, task_id))
                self._task_toggle_buttons[task_id] = button
                button.show()
        if update:
            self._update_geometry()
            self.update()

    def toggle_task(self, task_id: ID) -> None:
        if task_id not in self._tasks:
            return
        if task_id in self._collapsed_task_ids:
            self._collapsed_task_ids.remove(task_id)
        else:
            self._collapsed_task_ids.add(task_id)
        self._hovered_assignment_id = None
        self._end_drag()
        self._update_geometry()
        self.update()

    def expand_all_tasks(self) -> None:
        if not self._collapsed_task_ids:
            return
        self._collapsed_task_ids.clear()
        self._update_geometry()
        self.update()

    def set_hidden_task_ids(self, task_ids: set[ID]) -> None:
        """Hide task rows while retaining their assignments and model order."""
        task_ids = task_ids & self._tasks.keys()
        if task_ids == self._hidden_task_ids:
            return
        self._hidden_task_ids = set(task_ids)
        self._hovered_assignment_id = None
        self._end_drag()
        self._update_geometry()
        self.update()

    def _task_toggle_at_point(self, pos: QPoint) -> ID | None:
        for task_id, button in self._task_toggle_buttons.items():
            if button.geometry().contains(pos):
                return task_id
        return None

    def set_scroll_area(self, scroll_area: QScrollArea | None) -> None:
        self._scroll_area = scroll_area

    def set_employees(self, employees: list[tuple[ID, Employee]], update: bool = True) -> None:
        self._employees = dict(employees)
        if update:
            self.update()

    def set_hidden_employee_ids(self, employee_ids: set[ID]) -> None:
        """Filter the displayed bars without changing assignments or their order."""
        if employee_ids == self._hidden_employee_ids:
            return
        self._hidden_employee_ids = set(employee_ids)
        self._hovered_assignment_id = None
        self._end_drag()
        self._update_geometry()
        self.update()

    def set_assignments(self, assignments: list[tuple[ID, Assignment]], update: bool = True) -> None:
        self._assignments = dict(assignments)
        self._assignment_order = [assignment_id for assignment_id, _ in assignments]
        if update:
            self._update_geometry()
            self.update()

    def set_placement_validator(self, assignment_error: Callable[[ID | None, Assignment], str | None] | None) -> None:
        """Supply the check used to colour a drag preview and to explain a
        refused dialog.

        Called with (assignment_id or None for a new one, candidate) and
        returns the reason it cannot be placed, or None. Keeping it a callback
        means the placement rules stay in the model.
        """
        self._assignment_error = assignment_error

    @property
    def grid_width(self) -> int:
        # Never zero: _time_from_x and _get_rect_for_timespan divide by this,
        # and row_label_width grows with the longest task name.
        return max(1, self.width() - self.row_label_width - 30)

    def draw_headers_and_grid(self, painter: QPainter):
        painter.save()

        # Task header background
        painter.fillRect(0, 0, self.row_label_width, self.height(), self.color_palette.midlight())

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
            if task_id in self._hidden_task_ids:
                continue
            task = self._tasks[task_id]
            rect = QRect(
                0,
                self._task_id_to_start_row[task_id] * self.row_height,
                self.row_label_width,
                self.row_height * self._task_id_to_total_rows[task_id],
            )
            name_rect = rect.adjusted(0, 0, -(TASK_TOGGLE_SIZE + TASK_TOGGLE_MARGIN), 0)
            painter.drawText(name_rect, Qt.AlignmentFlag.AlignCenter, task.name)

            y_pos = (self._task_id_to_start_row[task_id] + self._task_id_to_total_rows[task_id]) * self.row_height
            painter.drawLine(0, y_pos, self.row_label_width + self.grid_width, y_pos)

            if task_id in self._collapsed_task_ids:
                painter.fillRect(
                    self.row_label_width,
                    rect.top(),
                    self.grid_width,
                    self.row_height,
                    self.color_palette.midlight(),
                )
                continue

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
            x_pos = self.row_label_width + int(minutes_from_start / total_minutes * self.grid_width)

            painter.drawLine(x_pos, 0, x_pos, self.height())
            current_time = current_time.addSecs(60 * TIME_INTERVAL_MINUTES)

        painter.restore()

    def _drag_label_text(self) -> str | None:
        """What to show next to the cursor while dragging.

        Resizing moves one edge, so only that edge's time is interesting;
        moving or painting a bar changes both, so show the whole span.
        """
        timespan = self._drag_preview_timespan
        if timespan is None:
            return None

        if self._drag_mode is DragMode.RESIZE_START:
            return timespan.start.toString("HH:mm")
        if self._drag_mode is DragMode.RESIZE_END:
            return timespan.end.toString("HH:mm")
        if self._drag_mode in (DragMode.MOVE, DragMode.CREATE):
            return f"{timespan.start.toString('HH:mm')} - {timespan.end.toString('HH:mm')}"
        return None

    def _drag_label_rect(self, text: str) -> QRectF:
        """Where the drag label sits: above-right of the pointer.

        Pulled back inside the widget when the drag reaches an edge, so the
        label never leaves the view.
        """
        metrics = QFontMetrics(self._font)
        width = metrics.horizontalAdvance(text) + 2 * DRAG_LABEL_PADDING
        height = metrics.height() + 2 * DRAG_LABEL_PADDING

        left = self._drag_current_pos.x() + DRAG_LABEL_OFFSET.x()
        top = self._drag_current_pos.y() + DRAG_LABEL_OFFSET.y()
        left = max(0, min(left, self.width() - width))
        top = max(0, min(top, self.height() - height))
        return QRectF(left, top, width, height)

    def _draw_drag_label(self, painter: QPainter) -> None:
        """A small white box beside the pointer with the time being dragged."""
        text = self._drag_label_text()
        if text is None:
            return

        rect = self._drag_label_rect(text)

        painter.save()
        painter.setFont(self._font)
        painter.setBrush(QColor(255, 255, 255))
        pen = painter.pen()
        pen.setColor(INVALID_PREVIEW_COLOR if not self._drag_preview_valid else QColor(80, 80, 80))
        pen.setWidth(1)
        painter.setPen(pen)
        painter.drawRoundedRect(rect, 3, 3)
        painter.setPen(QColor(0, 0, 0))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)
        painter.restore()

    def _draw_drag_preview(self, painter: QPainter) -> None:
        """The translucent bar shown under the pointer during a drag."""
        if self._ghost_rect is None:
            return

        if self._drag_mode is DragMode.CREATE:
            if self._current_employee_id == -1:
                return
            color = QColor(self._employees[self._current_employee_id].color)
        else:
            assignment = self._assignments.get(self._drag_assignment_id)
            if assignment is None:
                return
            # Red says "this will not be accepted" before the button is let go.
            color = (
                QColor(self._employees[assignment.employee_id].color)
                if self._drag_preview_valid
                else QColor(INVALID_PREVIEW_COLOR)
            )

        painter.save()
        color.setAlpha(150)
        painter.fillRect(self._ghost_rect, color)

        pen = painter.pen()
        pen.setColor(self.color_palette.highlight().color() if self._drag_preview_valid else INVALID_PREVIEW_COLOR)
        pen.setWidth(2)
        painter.setPen(pen)
        painter.drawRect(self._ghost_rect)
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

    def _get_rect_for_timespan(self, timespan: Timespan, start_row: int, num_rows: int = 1) -> QRectF:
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

    def _auto_scroll(self, pos: QPoint) -> None:
        """Nudge the scroll area when a drag reaches the top or bottom edge."""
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
