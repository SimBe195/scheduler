"""How the schedule grid looks.

Takes the layout's answer to *where* things go and paints them. Holds no
state of its own beyond the palette and font, so what is drawn depends only
on the arguments handed in.
"""

from PySide6.QtCore import QRect, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPalette

from ..assignment import Assignment
from ..colors import legible_text_color
from ..employee import Employee
from ..task import Task
from ..types import ID
from .drag_state import DragMode, DragState
from .painting import draw_note_label
from .qt_adapters import to_qcolor
from .schedule_layout import (
    TASK_TOGGLE_MARGIN,
    TASK_TOGGLE_SIZE,
    TIME_END,
    TIME_INTERVAL_MINUTES,
    TIME_START,
    ScheduleLayout,
)

INVALID_PREVIEW_COLOR = QColor(200, 40, 40)
DRAG_LABEL_PADDING = 4
# Above and to the right of the pointer, clear of the cursor glyph.
DRAG_LABEL_OFFSET_X = 14
DRAG_LABEL_OFFSET_Y = -28
GHOST_ALPHA = 150


class ScheduleRenderer:
    def __init__(self, layout: ScheduleLayout, palette: QPalette, font: QFont) -> None:
        self._layout = layout
        self.palette = palette
        self._font = font

    def draw(
        self,
        painter: QPainter,
        *,
        bounds: QRect,
        tasks: dict[ID, Task],
        task_order: list[ID],
        collapsed_task_ids: set[ID],
        assignments: dict[ID, Assignment],
        employees: dict[ID, Employee],
        drag: DragState,
        current_employee_id: ID,
    ) -> None:
        self._draw_grid(painter, bounds=bounds, tasks=tasks, task_order=task_order, collapsed=collapsed_task_ids)
        self._draw_assignments(painter, assignments=assignments, employees=employees)
        self._draw_drag_preview(
            painter, drag=drag, assignments=assignments, employees=employees, current_employee_id=current_employee_id
        )
        self._draw_drag_label(painter, drag=drag, bounds=bounds)
        self._draw_reorder_indicator(painter, drag=drag)

    # ------------------------------------------------------------------
    # The grid itself
    # ------------------------------------------------------------------

    def _draw_grid(
        self,
        painter: QPainter,
        *,
        bounds: QRect,
        tasks: dict[ID, Task],
        task_order: list[ID],
        collapsed: set[ID],
    ) -> None:
        layout = self._layout
        painter.save()

        painter.fillRect(0, 0, layout.row_label_width, bounds.height(), self.palette.midlight())
        painter.fillRect(layout.row_label_width, 0, layout.grid_width, bounds.height(), self.palette.dark())

        font = QFont(self._font)
        font.setBold(True)
        painter.setFont(font)

        for task_id in task_order:
            band = layout.band(task_id)
            if band is None:
                continue

            band_rect = QRect(
                0,
                band.start_row * layout.row_height,
                layout.row_label_width,
                layout.row_height * band.total_rows,
            )
            name_rect = band_rect.adjusted(0, 0, -(TASK_TOGGLE_SIZE + TASK_TOGGLE_MARGIN), 0)
            painter.drawText(name_rect, Qt.AlignmentFlag.AlignCenter, tasks[task_id].name)

            y_pos = (band.start_row + band.total_rows) * layout.row_height
            painter.drawLine(0, y_pos, layout.row_label_width + layout.grid_width, y_pos)

            if task_id in collapsed:
                painter.fillRect(
                    layout.row_label_width,
                    band_rect.top(),
                    layout.grid_width,
                    layout.row_height,
                    self.palette.midlight(),
                )
                continue

            # Shade each slot: light up to its minimum staffing, mid beyond it.
            for slot, light_rows, mid_rows in zip(tasks[task_id].slots, band.light_rows, band.mid_rows):
                for rows, color in ((mid_rows, self.palette.mid()), (light_rows, self.palette.light())):
                    if rows > 0:
                        painter.fillRect(layout.rect_for_timespan(slot, start_row=band.start_row, num_rows=rows), color)

        self._draw_time_lines(painter, bounds=bounds)
        painter.restore()

    def _draw_time_lines(self, painter: QPainter, *, bounds: QRect) -> None:
        layout = self._layout
        total_minutes = TIME_START.minutes_until(TIME_END)

        current_time = TIME_START
        while current_time <= TIME_END:
            minutes_from_start = TIME_START.minutes_until(current_time)
            x_pos = layout.row_label_width + int(minutes_from_start / total_minutes * layout.grid_width)
            painter.drawLine(x_pos, 0, x_pos, bounds.height())
            current_time = current_time.shifted(TIME_INTERVAL_MINUTES)

    def _draw_assignments(
        self, painter: QPainter, *, assignments: dict[ID, Assignment], employees: dict[ID, Employee]
    ) -> None:
        for assignment_id, rect in self._layout.assignment_regions.items():
            employee = employees.get(assignments[assignment_id].employee_id)
            if employee is None:
                continue

            painter.save()
            path = QPainterPath()
            path.addRoundedRect(rect, 5, 5)
            painter.fillPath(path, to_qcolor(employee.color))

            painter.setPen(to_qcolor(legible_text_color(employee.color)))
            font = QFont(self._font)
            font.setBold(True)
            painter.setFont(font)
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, employee.name)

            note = assignments[assignment_id].note
            if note:
                draw_note_label(painter, rect, note, self._font)
            painter.restore()

    # ------------------------------------------------------------------
    # The gesture in progress
    # ------------------------------------------------------------------

    def _draw_drag_preview(
        self,
        painter: QPainter,
        *,
        drag: DragState,
        assignments: dict[ID, Assignment],
        employees: dict[ID, Employee],
        current_employee_id: ID,
    ) -> None:
        """The translucent bar shown under the pointer during a drag."""
        if drag.ghost_rect is None:
            return

        if drag.mode is DragMode.CREATE:
            employee = employees.get(current_employee_id)
            if employee is None:
                return
            color = to_qcolor(employee.color)
        else:
            assignment = assignments.get(drag.assignment_id)
            if assignment is None:
                return
            # Red says "this will not be accepted" before the button is let go.
            color = (
                to_qcolor(employees[assignment.employee_id].color)
                if drag.preview_valid
                else QColor(INVALID_PREVIEW_COLOR)
            )

        painter.save()
        color.setAlpha(GHOST_ALPHA)
        painter.fillRect(drag.ghost_rect, color)

        pen = painter.pen()
        pen.setColor(self.palette.highlight().color() if drag.preview_valid else INVALID_PREVIEW_COLOR)
        pen.setWidth(2)
        painter.setPen(pen)
        painter.drawRect(drag.ghost_rect)
        painter.restore()

    def drag_label_rect(self, text: str, *, drag: DragState, bounds: QRect) -> QRectF:
        """Where the drag label sits: above-right of the pointer.

        Pulled back inside the widget when the drag reaches an edge, so the
        label never leaves the view.
        """
        metrics = QFontMetrics(self._font)
        width = metrics.horizontalAdvance(text) + 2 * DRAG_LABEL_PADDING
        height = metrics.height() + 2 * DRAG_LABEL_PADDING

        left = max(0, min(drag.current_pos.x() + DRAG_LABEL_OFFSET_X, bounds.width() - width))
        top = max(0, min(drag.current_pos.y() + DRAG_LABEL_OFFSET_Y, bounds.height() - height))
        return QRectF(left, top, width, height)

    def _draw_drag_label(self, painter: QPainter, *, drag: DragState, bounds: QRect) -> None:
        """A small white box beside the pointer with the time being dragged."""
        text = drag.label_text()
        if text is None:
            return

        rect = self.drag_label_rect(text, drag=drag, bounds=bounds)

        painter.save()
        painter.setFont(self._font)
        painter.setBrush(QColor(255, 255, 255))
        pen = painter.pen()
        pen.setColor(INVALID_PREVIEW_COLOR if not drag.preview_valid else QColor(80, 80, 80))
        pen.setWidth(1)
        painter.setPen(pen)
        painter.drawRoundedRect(rect, 3, 3)
        painter.setPen(QColor(0, 0, 0))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)
        painter.restore()

    def _draw_reorder_indicator(self, painter: QPainter, *, drag: DragState) -> None:
        """The line showing where a dragged task row would land."""
        if drag.mode is not DragMode.REORDER_TASK or drag.reorder_indicator_y is None:
            return

        painter.save()
        pen = painter.pen()
        pen.setWidth(3)
        pen.setColor(self.palette.highlight().color())
        painter.setPen(pen)
        y = int(drag.reorder_indicator_y)
        painter.drawLine(0, y, self._layout.row_label_width + self._layout.grid_width, y)
        painter.restore()
