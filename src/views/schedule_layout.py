"""Where everything in the schedule grid sits.

Pure arithmetic: given the tasks, the assignments and what is hidden, it works
out how many rows each task needs, which row every bar lands on, and the
rectangle for any timespan. It draws nothing and handles no events, so the
packing rules can be read - and tested - without a widget in the way.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from math import ceil

from PySide6.QtCore import QPoint, QRectF
from PySide6.QtGui import QFontMetrics

from ..assignment import Assignment
from ..task import Task
from ..timespan import Time
from ..types import ID
from .painting import rect_for_timespan

# The visible day window.
TIME_START = Time.of(7, 30)
TIME_END = Time.of(17, 0)
TIME_INTERVAL_MINUTES = 30

# Breathing room to the right of the grid.
GRID_RIGHT_MARGIN = 30
# Padding around a task name in its column.
LABEL_NAME_PADDING = 20

TASK_TOGGLE_SIZE = 18
TASK_TOGGLE_MARGIN = 3

# The "+" button in the ruler corner is inset by this fraction of the task
# name column on each side, but never by less than the overhang plus a gap.
NEW_TASK_BUTTON_SIDE_RATIO = 0.125
# Visible air between the button and the overhanging time label.
LABEL_CLEARANCE_PX = 6
# Keeps the button a comfortable target at the narrowest column.
MIN_NEW_TASK_BUTTON_WIDTH = 80
# The widest time label; half of the first one overhangs leftwards into the
# task name column, because it is centred on that column's right edge.
TIME_LABEL_SAMPLE = "00:00"


@dataclass
class TaskBand:
    """The contiguous block of rows one task occupies."""

    start_row: int
    total_rows: int
    # One entry per slot: how many rows of the slot to shade.
    light_rows: list[int] = field(default_factory=list)
    mid_rows: list[int] = field(default_factory=list)

    @property
    def last_row(self) -> int:
        return self.start_row + self.total_rows - 1


class ScheduleLayout:
    def __init__(self, font_metrics: QFontMetrics, row_height: int, available_width: Callable[[], int]) -> None:
        self._font_metrics = font_metrics
        self.row_height = row_height
        # Read live rather than stored: a widget can be resized without the
        # layout being recomputed, and the grid must follow the width at once.
        self._available_width = available_width

        self.row_label_width = 0
        self.row_task_ids: list[ID] = []
        self.bands: dict[ID, TaskBand] = {}
        self.assignment_regions: dict[ID, QRectF] = {}
        self.assignment_rows: dict[ID, int] = {}

        self.row_label_width = self.minimum_row_label_width()

    # ------------------------------------------------------------------
    # Column width
    # ------------------------------------------------------------------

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

    @property
    def grid_width(self) -> int:
        # Never zero: time_from_x and rect_for_timespan divide by this, and
        # row_label_width grows with the longest task name.
        return max(1, self._available_width() - self.row_label_width - GRID_RIGHT_MARGIN)

    def content_height(self) -> int:
        return max(1, len(self.row_task_ids)) * self.row_height

    # ------------------------------------------------------------------
    # Looking things up
    # ------------------------------------------------------------------

    def row_at(self, y: int) -> int | None:
        """The grid row at ``y``, or None past the last one."""
        row = y // self.row_height
        return row if 0 <= row < len(self.row_task_ids) else None

    def task_at(self, y: int) -> ID | None:
        """The task owning the row at ``y``, whichever column."""
        row = self.row_at(y)
        return None if row is None else self.row_task_ids[row]

    def band(self, task_id: ID) -> TaskBand | None:
        return self.bands.get(task_id)

    def assignment_at(self, point: QPoint) -> ID | None:
        for assignment_id, rect in self.assignment_regions.items():
            if rect.contains(point):
                return assignment_id
        return None

    def time_from_x(self, x: int) -> Time:
        day_minutes = TIME_START.minutes_until(TIME_END)
        x_in_grid = max(0, x - self.row_label_width)

        percent_along = min(1.0, x_in_grid / self.grid_width)
        return TIME_START.shifted(int(day_minutes * percent_along))

    def rect_for_timespan(self, timespan, start_row: int, num_rows: int = 1) -> QRectF:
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

    # ------------------------------------------------------------------
    # Computing the layout
    # ------------------------------------------------------------------

    def compute(
        self,
        *,
        tasks: dict[ID, Task],
        task_order: list[ID],
        hidden_task_ids: set[ID],
        collapsed_task_ids: set[ID],
        assignments: dict[ID, Assignment],
        assignment_order: list[ID],
        hidden_employee_ids: set[ID],
    ) -> None:
        self.row_label_width = self._label_width_for(tasks, hidden_task_ids)

        self._pack_tasks(tasks, task_order, hidden_task_ids, collapsed_task_ids, assignments, hidden_employee_ids)
        self._pack_assignments(assignments, assignment_order, collapsed_task_ids, hidden_employee_ids)

    def _label_width_for(self, tasks: dict[ID, Task], hidden_task_ids: set[ID]) -> int:
        widths = [
            self._font_metrics.horizontalAdvance(task.name)
            for task_id, task in tasks.items()
            if task_id not in hidden_task_ids
        ]
        widest = max(widths) + LABEL_NAME_PADDING + TASK_TOGGLE_SIZE + TASK_TOGGLE_MARGIN if widths else 0
        return max(self.minimum_row_label_width(), widest)

    def _pack_tasks(
        self,
        tasks: dict[ID, Task],
        task_order: list[ID],
        hidden_task_ids: set[ID],
        collapsed_task_ids: set[ID],
        assignments: dict[ID, Assignment],
        hidden_employee_ids: set[ID],
    ) -> None:
        """Give each visible task a band of rows tall enough for its bars."""
        self.bands.clear()
        self.row_task_ids.clear()

        current_row = 0
        for task_id in task_order:
            if task_id in hidden_task_ids:
                continue

            task = tasks[task_id]
            collapsed = task_id in collapsed_task_ids
            timespans = [
                assignment.timespan
                for assignment in assignments.values()
                if assignment.task_id == task_id and assignment.employee_id not in hidden_employee_ids
            ]

            band = TaskBand(start_row=current_row, total_rows=1)
            for slot in () if collapsed else task.slots:
                # Scanning for concurrency walks the slot in 5-minute ticks, so
                # it is worth doing once per slot rather than twice.
                concurrent = slot.concurrent_overlaps(timespans)
                band.light_rows.append(slot.min_people)
                band.mid_rows.append(min(max(slot.min_people, concurrent) + 1, slot.max_people))
                band.total_rows = max(band.total_rows, band.mid_rows[-1], concurrent)

            self.bands[task_id] = band
            self.row_task_ids.extend([task_id] * band.total_rows)
            current_row += band.total_rows

    def _pack_assignments(
        self,
        assignments: dict[ID, Assignment],
        assignment_order: list[ID],
        collapsed_task_ids: set[ID],
        hidden_employee_ids: set[ID],
    ) -> None:
        """Drop each bar into the first free row of its task's band.

        Bars are packed first-fit in ``assignment_order``, so that order is
        exactly "which bar sits on which row" - which is what a vertical drag
        rewrites.
        """
        self.assignment_regions.clear()
        self.assignment_rows.clear()

        for assignment_id in assignment_order:
            assignment = assignments.get(assignment_id)
            if assignment is None or assignment.employee_id in hidden_employee_ids:
                continue
            if assignment.task_id in collapsed_task_ids:
                continue

            band = self.bands.get(assignment.task_id)
            if band is None:
                continue

            competing = [
                self.assignment_regions[other_id]
                for other_id in self.assignment_regions
                if assignment.timespan.overlaps(assignments[other_id].timespan)
            ]

            row = band.start_row
            rect = self.rect_for_timespan(assignment.timespan, start_row=row)
            while row < band.last_row and any(rect.intersects(other) for other in competing):
                row += 1
                rect = self.rect_for_timespan(assignment.timespan, start_row=row)

            self.assignment_regions[assignment_id] = rect
            self.assignment_rows[assignment_id] = row
