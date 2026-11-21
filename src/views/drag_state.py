"""The gesture in progress.

Kept apart from the widget so the renderer can read a drag without importing
the widget, and so a drag's fields live in one place rather than a dozen.
"""

from dataclasses import dataclass, field
from enum import Enum, auto

from PySide6.QtCore import QPoint, QRectF

from ..timespan import Timespan
from ..types import ID


class DragMode(Enum):
    NONE = auto()
    CREATE = auto()  # drag on empty grid: paint a new assignment
    MOVE = auto()  # drag a bar: shift it in time and/or restack it
    RESIZE_START = auto()  # drag a bar's left edge
    RESIZE_END = auto()  # drag a bar's right edge
    REORDER_TASK = auto()  # drag a task label: reorder the task rows


@dataclass
class DragState:
    """Everything about the gesture in progress.

    One object rather than a dozen loose fields, so starting a drag is a
    single assignment and ending one cannot forget to clear something.
    """

    mode: DragMode = DragMode.NONE
    start_pos: QPoint = field(default_factory=QPoint)
    current_pos: QPoint = field(default_factory=QPoint)
    passed_threshold: bool = False
    ghost_rect: QRectF | None = None

    # CREATE
    row: int = 0
    task_id: ID = 0

    # MOVE / RESIZE_*
    assignment_id: ID = -1
    origin_timespan: Timespan | None = None
    preview_timespan: Timespan | None = None
    preview_task_id: ID | None = None
    preview_row: int = 0
    preview_valid: bool = True
    swap_with_id: ID | None = None

    # REORDER_TASK
    reorder_task_id: ID = 0
    reorder_insert_index: int | None = None
    reorder_indicator_y: float | None = None

    def label_text(self) -> str | None:
        """What to show next to the cursor while dragging.

        Resizing moves one edge, so only that edge's time is interesting;
        moving or painting a bar changes both, so show the whole span.
        """
        timespan = self.preview_timespan
        if timespan is None:
            return None

        if self.mode is DragMode.RESIZE_START:
            return str(timespan.start)
        if self.mode is DragMode.RESIZE_END:
            return str(timespan.end)
        if self.mode in (DragMode.MOVE, DragMode.CREATE):
            return f"{timespan.start} - {timespan.end}"
        return None
