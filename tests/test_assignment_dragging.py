"""Dragging assignments in the schedule grid: move, resize and restack.

Drags are driven with real QMouseEvents so the widget's own press/move/release
dispatch is what is under test, not a hand-called helper.
"""

import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from src.assignment import Assignment
from src.schedule_model import ScheduleModel
from src.timespan import Timespan
from src.types import Weekday
from src.views.drag_state import DragMode
from src.views.main_window import MainWindow
from src.views.schedule_layout import TIME_END, TIME_START
from src.views.schedule_widget import ScheduleWidget

from .conftest import employee, slot, span, task, time


def _event(
    event_type: QMouseEvent.Type, pos: QPoint, button: Qt.MouseButton = Qt.MouseButton.LeftButton
) -> QMouseEvent:
    return QMouseEvent(
        event_type,
        QPointF(pos),
        QPointF(pos),
        button,
        button,
        Qt.KeyboardModifier.NoModifier,
    )


def press(widget: ScheduleWidget, pos: QPoint) -> None:
    widget.mousePressEvent(_event(QMouseEvent.Type.MouseButtonPress, pos))


def move(widget: ScheduleWidget, pos: QPoint) -> None:
    widget.mouseMoveEvent(_event(QMouseEvent.Type.MouseMove, pos))


def release(widget: ScheduleWidget, pos: QPoint) -> None:
    widget.mouseReleaseEvent(_event(QMouseEvent.Type.MouseButtonRelease, pos))


def drag(widget: ScheduleWidget, start: QPoint, end: QPoint) -> None:
    press(widget, start)
    move(widget, end)
    release(widget, end)


def hover(widget: ScheduleWidget, pos: QPoint) -> Qt.CursorShape:
    """Move the pointer with no button held, the way hovering really does.

    Sent through QApplication so it passes the mouse-tracking gate: a widget
    without setMouseTracking(True) receives no move events at all until a
    button is pressed, which is precisely the bug this guards.
    """
    QApplication.sendEvent(
        widget,
        QMouseEvent(
            QEvent.Type.MouseMove,
            QPointF(pos),
            QPointF(pos),
            Qt.MouseButton.NoButton,
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
        ),
    )
    return widget.cursor().shape()


class Grid:
    """A shown ScheduleWidget plus the pixel maths the tests need."""

    def __init__(self, widget: ScheduleWidget) -> None:
        self.widget = widget

    def pixels_for(self, minutes: float) -> int:
        day_minutes = TIME_START.minutes_until(TIME_END)
        return int(minutes * self.widget.grid_width / day_minutes)

    def rect(self, assignment_id: int):
        return self.widget._layout.assignment_regions[assignment_id]

    def body(self, assignment_id: int) -> QPoint:
        rect = self.rect(assignment_id)
        return QPoint(int(rect.center().x()), int(rect.center().y()))

    def left_edge(self, assignment_id: int) -> QPoint:
        rect = self.rect(assignment_id)
        return QPoint(int(rect.left()) + 2, int(rect.center().y()))

    def right_edge(self, assignment_id: int) -> QPoint:
        rect = self.rect(assignment_id)
        return QPoint(int(rect.right()) - 2, int(rect.center().y()))

    def shifted(self, pos: QPoint, minutes: float = 0, rows: int = 0) -> QPoint:
        return QPoint(pos.x() + self.pixels_for(minutes), pos.y() + rows * self.widget.row_height)


def build_grid(assignments, tasks=None, max_people=3) -> Grid:
    widget = ScheduleWidget()
    widget.set_employees([(0, employee("Anna")), (1, employee("Ben", color="blue"))])
    widget.set_tasks(tasks or [(0, task("Kasse", [slot("08:00", "16:00", 0, max_people)]))])
    widget.set_assignments(assignments)
    widget.show()
    widget.resize(1000, 400)
    return Grid(widget)


def assignment_at(employee_id: int, start: str, end: str, task_id: int = 0) -> Assignment:
    return Assignment(employee_id=employee_id, task_id=task_id, timespan=span(start, end))


@pytest.fixture
def grid() -> Grid:
    return build_grid([(0, assignment_at(0, "09:00", "12:00"))])


@pytest.fixture
def edits(grid) -> list:
    recorded = []
    grid.widget.assignment_edited.connect(lambda assignment_id, a: recorded.append((assignment_id, a)))
    return recorded


class TestHitZones:
    def test_left_edge_starts_a_start_resize(self, grid):
        assert grid.widget._drag_mode_at_point(grid.left_edge(0)) == (DragMode.RESIZE_START, 0)

    def test_right_edge_starts_an_end_resize(self, grid):
        assert grid.widget._drag_mode_at_point(grid.right_edge(0)) == (DragMode.RESIZE_END, 0)

    def test_the_body_starts_a_move(self, grid):
        assert grid.widget._drag_mode_at_point(grid.body(0)) == (DragMode.MOVE, 0)

    def test_empty_grid_is_not_a_bar(self, grid):
        rect = grid.rect(0)
        assert grid.widget._drag_mode_at_point(QPoint(int(rect.right()) + 50, int(rect.center().y()))) is None

    def test_a_very_narrow_bar_can_still_be_resized(self):
        """A bar that is all edge must not be impossible to grab."""
        narrow = build_grid([(0, assignment_at(0, "09:00", "09:05"))])
        mode_and_id = narrow.widget._drag_mode_at_point(narrow.body(0))
        assert mode_and_id is not None
        assert mode_and_id[0] in (DragMode.RESIZE_START, DragMode.RESIZE_END)

    def test_the_cursor_signals_the_gesture(self, grid):
        assert grid.widget._cursor_for_hover(grid.body(0)) == Qt.CursorShape.SizeAllCursor
        assert grid.widget._cursor_for_hover(grid.left_edge(0)) == Qt.CursorShape.SizeHorCursor
        assert grid.widget._cursor_for_hover(grid.right_edge(0)) == Qt.CursorShape.SizeHorCursor


class TestMoving:
    def test_dragging_right_shifts_the_whole_bar(self, grid, edits):
        drag(grid.widget, grid.body(0), grid.shifted(grid.body(0), minutes=60))

        assert len(edits) == 1
        assert edits[0][1].timespan == span("10:00", "13:00")

    def test_dragging_left_shifts_the_whole_bar(self, grid, edits):
        drag(grid.widget, grid.body(0), grid.shifted(grid.body(0), minutes=-30))
        assert edits[0][1].timespan == span("08:30", "11:30")

    def test_the_duration_is_preserved(self, grid, edits):
        drag(grid.widget, grid.body(0), grid.shifted(grid.body(0), minutes=45))
        assert edits[0][1].timespan.total_minutes() == 180

    def test_the_move_is_clamped_to_the_slot_end(self, grid, edits):
        """A rigid block: it stops at the slot edge instead of shrinking."""
        drag(grid.widget, grid.body(0), grid.shifted(grid.body(0), minutes=600))
        assert edits[0][1].timespan == span("13:00", "16:00")

    def test_the_move_is_clamped_to_the_slot_start(self, grid, edits):
        drag(grid.widget, grid.body(0), grid.shifted(grid.body(0), minutes=-600))
        assert edits[0][1].timespan == span("08:00", "11:00")

    def test_times_land_on_the_five_minute_grid(self, grid, edits):
        drag(grid.widget, grid.body(0), grid.shifted(grid.body(0), minutes=7))
        assert edits[0][1].timespan.is_aligned()

    def test_the_employee_and_note_are_carried_over(self):
        grid = build_grid([(0, Assignment(employee_id=1, task_id=0, timespan=span("09:00", "12:00"), note="Hinweis"))])
        edits = []
        grid.widget.assignment_edited.connect(lambda i, a: edits.append(a))

        drag(grid.widget, grid.body(0), grid.shifted(grid.body(0), minutes=60))

        assert edits[0].employee_id == 1
        assert edits[0].note == "Hinweis"

    def test_the_task_never_changes(self, grid, edits):
        drag(grid.widget, grid.body(0), grid.shifted(grid.body(0), minutes=60, rows=5))
        assert edits[0][1].task_id == 0


class TestMovingBetweenTasks:
    @staticmethod
    def target_point(grid: Grid, task_id: int, x: int) -> QPoint:
        band = grid.widget._layout.bands[task_id]
        return QPoint(x, band.start_row * grid.widget.row_height + grid.widget.row_height // 2)

    def test_drop_on_another_task_changes_the_task_and_keeps_other_fields(self):
        original = Assignment(employee_id=0, task_id=0, timespan=span("09:00", "12:00"), note="Hinweis")
        grid = build_grid(
            [(0, original)],
            tasks=[(0, task("Kasse")), (1, task("Lager"))],
        )
        edits, reorders = [], []
        grid.widget.assignment_edited.connect(lambda assignment_id, value: edits.append((assignment_id, value)))
        grid.widget.assignments_reordered.connect(reorders.append)

        drag(grid.widget, grid.body(0), self.target_point(grid, 1, grid.body(0).x()))

        assert len(edits) == 1
        assert edits[0][0] == 0
        assert edits[0][1] == Assignment(employee_id=0, task_id=1, timespan=span("09:00", "12:00"), note="Hinweis")
        assert reorders == []

    def test_transfer_to_task_zero_works(self):
        grid = build_grid(
            [(0, assignment_at(0, "09:00", "12:00", task_id=1))],
            tasks=[(0, task("Kasse")), (1, task("Lager"))],
        )
        edits = []
        grid.widget.assignment_edited.connect(lambda _, value: edits.append(value))

        drag(grid.widget, grid.body(0), self.target_point(grid, 0, grid.body(0).x()))

        assert edits[0].task_id == 0

    def test_transfer_preserves_duration_and_clamps_to_destination_slot(self):
        grid = build_grid(
            [(0, assignment_at(0, "09:00", "12:00"))],
            tasks=[
                (0, task("Kasse", [slot("08:00", "16:00")])),
                (1, task("Lager", [slot("10:00", "14:00")])),
            ],
        )
        edits = []
        grid.widget.assignment_edited.connect(lambda _, value: edits.append(value))

        drag(grid.widget, grid.body(0), self.target_point(grid, 1, grid.body(0).x() + grid.pixels_for(30)))

        assert edits[0].task_id == 1
        assert edits[0].timespan == span("10:00", "13:00")

    def test_vertical_resize_stays_on_the_original_task(self):
        grid = build_grid(
            [(0, assignment_at(0, "09:00", "12:00"))],
            tasks=[(0, task("Kasse")), (1, task("Lager"))],
        )
        edits = []
        grid.widget.assignment_edited.connect(lambda _, value: edits.append(value))
        start = grid.right_edge(0)
        destination = self.target_point(grid, 1, start.x() + grid.pixels_for(30))

        drag(grid.widget, start, destination)

        assert edits[0].task_id == 0
        assert edits[0].timespan == span("09:00", "12:30")

    def test_too_short_destination_shows_invalid_preview_and_does_not_edit(self):
        grid = build_grid(
            [(0, assignment_at(0, "09:00", "12:00"))],
            tasks=[
                (0, task("Kasse", [slot("08:00", "16:00")])),
                (1, task("Lager", [slot("10:00", "11:00")])),
            ],
        )
        edits = []
        grid.widget.assignment_edited.connect(lambda _, value: edits.append(value))
        destination = self.target_point(grid, 1, grid.body(0).x())

        press(grid.widget, grid.body(0))
        move(grid.widget, destination)
        assert grid.widget._drag.preview_valid is False
        assert grid.widget._drag.ghost_rect is not None
        release(grid.widget, destination)

        assert edits == []

    def test_model_rejects_a_full_destination_without_changing_the_assignment(self):
        model = ScheduleModel()
        model.add_employee(employee("Anna"))
        model.add_employee(employee("Ben"))
        model.add_task(Weekday.MONDAY, task("Kasse", [slot("08:00", "16:00", 0, 2)]))
        model.add_task(Weekday.MONDAY, task("Lager", [slot("08:00", "16:00", 0, 1)]))
        model.add_assignment(Weekday.MONDAY, assignment_at(0, "09:00", "12:00"))
        model.add_assignment(Weekday.MONDAY, assignment_at(1, "09:00", "12:00", task_id=1))
        grid = build_grid(model.all_assignments(Weekday.MONDAY), tasks=model.all_tasks(Weekday.MONDAY))
        grid.widget.set_placement_validator(
            lambda assignment_id, value: model.assignment_error(Weekday.MONDAY, value, assignment_id)
        )
        edits = []
        grid.widget.assignment_edited.connect(lambda _, value: edits.append(value))
        destination = self.target_point(grid, 1, grid.body(0).x())

        press(grid.widget, grid.body(0))
        move(grid.widget, destination)
        assert grid.widget._drag.preview_valid is False
        release(grid.widget, destination)

        assert edits == []
        assert model.all_assignments(Weekday.MONDAY)[0][1].task_id == 0

    def test_window_commits_a_transfer_as_one_undoable_edit(self):
        model = ScheduleModel()
        model.add_employee(employee("Anna"))
        model.add_task(Weekday.MONDAY, task("Kasse"))
        model.add_task(Weekday.MONDAY, task("Lager"))
        model.add_assignment(Weekday.MONDAY, assignment_at(0, "09:00", "12:00"))
        window = MainWindow(model)
        window.show()
        QApplication.processEvents()
        grid = Grid(window._day_selection_panel._schedule_views[Weekday.MONDAY])

        drag(grid.widget, grid.body(0), self.target_point(grid, 1, grid.body(0).x()))

        assert model.all_assignments(Weekday.MONDAY)[0][1].task_id == 1
        assert window._history.depth == (1, 0)
        window._on_undo()
        assert model.all_assignments(Weekday.MONDAY)[0][1].task_id == 0


class TestResizing:
    def test_dragging_the_right_edge_extends_the_end(self, grid, edits):
        drag(grid.widget, grid.right_edge(0), grid.shifted(grid.right_edge(0), minutes=60))
        assert edits[0][1].timespan == span("09:00", "13:00")

    def test_dragging_the_right_edge_inward_shortens_it(self, grid, edits):
        drag(grid.widget, grid.right_edge(0), grid.shifted(grid.right_edge(0), minutes=-60))
        assert edits[0][1].timespan == span("09:00", "11:00")

    def test_dragging_the_left_edge_extends_the_start(self, grid, edits):
        drag(grid.widget, grid.left_edge(0), grid.shifted(grid.left_edge(0), minutes=-30))
        assert edits[0][1].timespan == span("08:30", "12:00")

    def test_dragging_the_left_edge_inward_shortens_it(self, grid, edits):
        drag(grid.widget, grid.left_edge(0), grid.shifted(grid.left_edge(0), minutes=60))
        assert edits[0][1].timespan == span("10:00", "12:00")

    def test_resizing_the_end_cannot_pass_the_start(self, grid, edits):
        """A long drag must clamp at the start, not run off the end of the day."""
        drag(grid.widget, grid.right_edge(0), grid.shifted(grid.right_edge(0), minutes=-600))
        assert edits[0][1].timespan == span("09:00", "09:05")

    def test_resizing_the_start_cannot_pass_the_end(self, grid, edits):
        drag(grid.widget, grid.left_edge(0), grid.shifted(grid.left_edge(0), minutes=600))
        assert edits[0][1].timespan == span("11:55", "12:00")

    def test_resizing_is_clamped_to_the_slot(self, grid, edits):
        drag(grid.widget, grid.right_edge(0), grid.shifted(grid.right_edge(0), minutes=600))
        assert edits[0][1].timespan == span("09:00", "16:00")

    def test_resizing_the_start_is_clamped_to_the_slot(self, grid, edits):
        drag(grid.widget, grid.left_edge(0), grid.shifted(grid.left_edge(0), minutes=-600))
        assert edits[0][1].timespan == span("08:00", "12:00")


class TestRestacking:
    @pytest.fixture
    def stacked(self) -> Grid:
        return build_grid(
            [
                (0, assignment_at(0, "09:00", "12:00")),
                (1, assignment_at(1, "10:00", "13:00")),
            ]
        )

    def test_overlapping_bars_start_on_separate_rows(self, stacked):
        assert stacked.widget._layout.assignment_rows == {0: 0, 1: 1}

    def test_dragging_up_swaps_with_the_bar_above(self, stacked):
        reorders = []
        stacked.widget.assignments_reordered.connect(lambda order: reorders.append(list(order)))

        drag(stacked.widget, stacked.body(1), stacked.shifted(stacked.body(1), rows=-1))

        assert stacked.widget._layout.assignment_rows == {1: 0, 0: 1}
        assert reorders == [[1, 0]]

    def test_dragging_down_swaps_with_the_bar_below(self, stacked):
        drag(stacked.widget, stacked.body(0), stacked.shifted(stacked.body(0), rows=1))
        assert stacked.widget._layout.assignment_rows == {1: 0, 0: 1}

    def test_a_pure_restack_does_not_change_the_times(self, stacked):
        edits = []
        stacked.widget.assignment_edited.connect(lambda i, a: edits.append(a))

        drag(stacked.widget, stacked.body(1), stacked.shifted(stacked.body(1), rows=-1))

        assert edits == []

    def test_dragging_beyond_the_task_band_clamps(self):
        """Vertical dragging restacks within the task; it never re-tasks."""
        grid = build_grid(
            [(0, assignment_at(0, "09:00", "12:00")), (1, assignment_at(1, "10:00", "13:00"))],
            tasks=[
                (0, task("Kasse", [slot("08:00", "16:00", 0, 3)])),
                (1, task("Lager", [slot("08:00", "16:00", 0, 3)])),
            ],
        )
        band_rows = grid.widget._layout.bands[0].total_rows

        press(grid.widget, grid.body(0))
        move(grid.widget, grid.shifted(grid.body(0), rows=10))

        assert grid.widget._drag.preview_row == band_rows - 1

        release(grid.widget, grid.shifted(grid.body(0), rows=10))
        assert grid.widget._assignments[0].task_id == 0

    def test_non_overlapping_bars_are_not_swapped(self):
        """Two bars that never share a row have no stacking relationship."""
        grid = build_grid([(0, assignment_at(0, "09:00", "10:00")), (1, assignment_at(1, "11:00", "12:00"))])
        reorders = []
        grid.widget.assignments_reordered.connect(lambda order: reorders.append(list(order)))

        drag(grid.widget, grid.body(0), grid.shifted(grid.body(0), rows=1))

        assert reorders == []

    def test_a_move_and_a_restack_can_happen_together(self, stacked):
        reorders, edits = [], []
        stacked.widget.assignments_reordered.connect(lambda order: reorders.append(list(order)))
        stacked.widget.assignment_edited.connect(lambda i, a: edits.append(a))

        drag(stacked.widget, stacked.body(1), stacked.shifted(stacked.body(1), minutes=30, rows=-1))

        assert reorders == [[1, 0]]
        assert edits[0].timespan == span("10:30", "13:30")


class TestInvalidDrops:
    @pytest.fixture
    def guarded(self) -> Grid:
        grid = build_grid([(0, assignment_at(0, "09:00", "12:00"))])
        blocked = Timespan(time("13:00"), time("14:00"))
        grid.widget.set_placement_validator(lambda i, a: "Zeitraum belegt" if a.timespan.overlaps(blocked) else None)
        return grid

    def test_the_preview_reports_invalid_while_dragging(self, guarded):
        press(guarded.widget, guarded.body(0))
        move(guarded.widget, guarded.shifted(guarded.body(0), minutes=240))

        assert guarded.widget._drag.preview_valid is False

    def test_an_invalid_drop_emits_nothing(self, guarded):
        edits = []
        guarded.widget.assignment_edited.connect(lambda i, a: edits.append(a))

        drag(guarded.widget, guarded.body(0), guarded.shifted(guarded.body(0), minutes=240))

        assert edits == []

    def test_a_valid_drop_still_goes_through(self, guarded):
        edits = []
        guarded.widget.assignment_edited.connect(lambda i, a: edits.append(a))

        drag(guarded.widget, guarded.body(0), guarded.shifted(guarded.body(0), minutes=-30))

        assert len(edits) == 1

    def test_without_a_validator_everything_is_allowed(self, grid, edits):
        drag(grid.widget, grid.body(0), grid.shifted(grid.body(0), minutes=60))
        assert len(edits) == 1


class TestDragThreshold:
    def test_a_click_without_movement_changes_nothing(self, grid, edits):
        body = grid.body(0)
        drag(grid.widget, body, QPoint(body.x() + 1, body.y()))
        assert edits == []

    def test_a_press_and_release_in_place_changes_nothing(self, grid, edits):
        press(grid.widget, grid.body(0))
        release(grid.widget, grid.body(0))
        assert edits == []

    def test_the_drag_state_is_cleared_after_a_release(self, grid):
        drag(grid.widget, grid.body(0), grid.shifted(grid.body(0), minutes=60))

        assert grid.widget._drag.mode is DragMode.NONE
        assert grid.widget._drag.ghost_rect is None
        assert grid.widget._drag.origin_timespan is None

    def test_the_drag_state_is_cleared_after_an_invalid_drop(self, grid):
        grid.widget.set_placement_validator(lambda i, a: "nicht möglich")
        drag(grid.widget, grid.body(0), grid.shifted(grid.body(0), minutes=60))

        assert grid.widget._drag.mode is DragMode.NONE
        assert grid.widget._drag.ghost_rect is None

    def test_a_right_click_does_not_start_a_drag(self, grid):
        grid.widget.mousePressEvent(_event(QMouseEvent.Type.MouseButtonPress, grid.body(0), Qt.MouseButton.RightButton))
        assert grid.widget._drag.mode is DragMode.NONE


class TestCreateStillWorks:
    """Dragging on empty grid must still paint a new assignment."""

    def test_dragging_empty_grid_creates_an_assignment(self):
        grid = build_grid([])
        grid.widget.set_current_employee_id(0)
        created = []
        grid.widget.assignment_created.connect(created.append)

        row_y = grid.widget.row_height // 2
        start = QPoint(grid.widget.row_label_width + grid.pixels_for(90), row_y)
        drag(grid.widget, start, QPoint(start.x() + grid.pixels_for(120), row_y))

        assert len(created) == 1
        assert created[0].employee_id == 0

    def test_no_selected_employee_creates_nothing(self):
        grid = build_grid([])
        created = []
        grid.widget.assignment_created.connect(created.append)

        row_y = grid.widget.row_height // 2
        start = QPoint(grid.widget.row_label_width + grid.pixels_for(90), row_y)
        drag(grid.widget, start, QPoint(start.x() + grid.pixels_for(120), row_y))

        assert created == []

    def test_dragging_an_existing_bar_does_not_create(self, grid, edits):
        grid.widget.set_current_employee_id(0)
        created = []
        grid.widget.assignment_created.connect(created.append)

        drag(grid.widget, grid.body(0), grid.shifted(grid.body(0), minutes=60))

        assert created == []
        assert len(edits) == 1


class TestAgainstTheRealModel:
    """The validator the window installs is the model's own rule set."""

    @pytest.fixture
    def model(self) -> ScheduleModel:
        model = ScheduleModel()
        model.add_employee(employee("Anna"))
        model.add_task(Weekday.MONDAY, task("Kasse", [slot("08:00", "16:00", 0, 1)]))
        model.add_assignment(Weekday.MONDAY, assignment_at(0, "09:00", "10:00"))
        model.add_assignment(Weekday.MONDAY, assignment_at(0, "14:00", "15:00"))
        return model

    def test_a_drag_onto_the_employees_other_work_is_refused(self, model):
        grid = build_grid(
            [(id, a) for id, a in model.all_assignments(Weekday.MONDAY)],
            max_people=1,
        )
        grid.widget.set_placement_validator(
            lambda assignment_id, a: model.assignment_error(Weekday.MONDAY, a, assignment_id)
        )
        edits = []
        grid.widget.assignment_edited.connect(lambda i, a: edits.append(a))

        # Drag the 09:00 bar onto the 14:00 one.
        drag(grid.widget, grid.body(0), grid.shifted(grid.body(0), minutes=300))

        assert edits == []

    def test_a_drag_into_free_time_is_accepted(self, model):
        grid = build_grid(
            [(id, a) for id, a in model.all_assignments(Weekday.MONDAY)],
            max_people=1,
        )
        grid.widget.set_placement_validator(
            lambda assignment_id, a: model.assignment_error(Weekday.MONDAY, a, assignment_id)
        )
        edits = []
        grid.widget.assignment_edited.connect(lambda i, a: edits.append(a))

        drag(grid.widget, grid.body(0), grid.shifted(grid.body(0), minutes=60))

        assert len(edits) == 1
        assert edits[0].timespan == span("10:00", "11:00")

    def test_resizing_onto_itself_is_allowed(self, model):
        """The edited assignment must be ignored by its own conflict check."""
        grid = build_grid(
            [(id, a) for id, a in model.all_assignments(Weekday.MONDAY)],
            max_people=1,
        )
        grid.widget.set_placement_validator(
            lambda assignment_id, a: model.assignment_error(Weekday.MONDAY, a, assignment_id)
        )
        edits = []
        grid.widget.assignment_edited.connect(lambda i, a: edits.append(a))

        drag(grid.widget, grid.right_edge(0), grid.shifted(grid.right_edge(0), minutes=60))

        assert edits[0].timespan == span("09:00", "11:00")


class TestCursorShapes:
    """The pointer says what a press will do before it is pressed."""

    def test_mouse_tracking_is_enabled(self, grid):
        """Without it the widget gets no move events until a button is held,
        so the cursor could only change after a click."""
        assert grid.widget.hasMouseTracking()

    def test_hovering_a_bar_body_offers_a_move(self, grid):
        assert hover(grid.widget, grid.body(0)) == Qt.CursorShape.SizeAllCursor

    @pytest.mark.parametrize("edge", ["left_edge", "right_edge"])
    def test_hovering_a_bar_edge_offers_a_resize(self, grid, edge):
        assert hover(grid.widget, getattr(grid, edge)(0)) == Qt.CursorShape.SizeHorCursor

    def test_hovering_the_task_label_offers_an_open_hand(self, grid):
        assert hover(grid.widget, QPoint(5, grid.body(0).y())) == Qt.CursorShape.OpenHandCursor

    def test_empty_grid_offers_a_crosshair_once_an_employee_is_selected(self, grid):
        empty = QPoint(int(grid.rect(0).right()) + 80, grid.body(0).y())

        assert hover(grid.widget, empty) == Qt.CursorShape.ArrowCursor

        grid.widget.set_current_employee_id(0)
        assert hover(grid.widget, empty) == Qt.CursorShape.CrossCursor

    def test_the_cursor_updates_as_the_pointer_crosses_zones(self, grid):
        """Moving between zones without ever pressing must keep up."""
        shapes = [
            hover(grid.widget, grid.body(0)),
            hover(grid.widget, grid.left_edge(0)),
            hover(grid.widget, QPoint(int(grid.rect(0).right()) + 80, grid.body(0).y())),
            hover(grid.widget, grid.body(0)),
        ]
        assert shapes == [
            Qt.CursorShape.SizeAllCursor,
            Qt.CursorShape.SizeHorCursor,
            Qt.CursorShape.ArrowCursor,
            Qt.CursorShape.SizeAllCursor,
        ]

    @pytest.mark.parametrize(
        "spot,expected",
        [
            ("body", Qt.CursorShape.SizeAllCursor),
            ("left_edge", Qt.CursorShape.SizeHorCursor),
            ("right_edge", Qt.CursorShape.SizeHorCursor),
        ],
    )
    def test_the_cursor_holds_through_the_drag(self, grid, spot, expected):
        start = getattr(grid, spot)(0)
        press(grid.widget, start)
        move(grid.widget, grid.shifted(start, minutes=30))

        assert grid.widget.cursor().shape() == expected
        release(grid.widget, grid.shifted(start, minutes=30))

    def test_a_held_task_label_is_a_closed_hand(self, grid):
        start = QPoint(5, grid.body(0).y())
        press(grid.widget, start)
        move(grid.widget, QPoint(5, start.y() + 40))

        assert grid.widget.cursor().shape() == Qt.CursorShape.ClosedHandCursor
        release(grid.widget, QPoint(5, start.y() + 40))

    def test_the_cursor_returns_to_the_hover_shape_after_a_drag(self, grid):
        press(grid.widget, grid.body(0))
        move(grid.widget, grid.shifted(grid.body(0), minutes=30))
        release(grid.widget, grid.shifted(grid.body(0), minutes=30))

        # Still over a bar after the release, so still the move cursor.
        assert grid.widget.cursor().shape() == Qt.CursorShape.SizeAllCursor

    def test_the_hover_cursor_works_again_after_a_drag(self, grid):
        """_end_drag resets the cursor directly, so its memo must reset too or
        an identical shape would be skipped and never re-applied."""
        drag(grid.widget, grid.body(0), grid.shifted(grid.body(0), minutes=30))

        assert hover(grid.widget, grid.left_edge(0)) == Qt.CursorShape.SizeHorCursor
        assert hover(grid.widget, grid.body(0)) == Qt.CursorShape.SizeAllCursor

    def test_leaving_the_widget_clears_the_cursor(self, grid):
        hover(grid.widget, grid.body(0))
        QApplication.sendEvent(grid.widget, QEvent(QEvent.Type.Leave))

        assert grid.widget.cursor().shape() == Qt.CursorShape.ArrowCursor
        # and hovering back in still works
        assert hover(grid.widget, grid.body(0)) == Qt.CursorShape.SizeAllCursor


class TestDragLabel:
    """A small box by the pointer, rather than text crammed into the bar."""

    def test_no_label_when_nothing_is_being_dragged(self, grid):
        assert grid.widget._drag.label_text() is None

    def test_moving_shows_the_whole_timespan(self, grid):
        press(grid.widget, grid.body(0))
        move(grid.widget, grid.shifted(grid.body(0), minutes=60))

        assert grid.widget._drag.label_text() == "10:00 - 13:00"

    def test_resizing_the_start_shows_only_the_start(self, grid):
        press(grid.widget, grid.left_edge(0))
        move(grid.widget, grid.shifted(grid.left_edge(0), minutes=-30))

        assert grid.widget._drag.label_text() == "08:30"

    def test_resizing_the_end_shows_only_the_end(self, grid):
        press(grid.widget, grid.right_edge(0))
        move(grid.widget, grid.shifted(grid.right_edge(0), minutes=45))

        assert grid.widget._drag.label_text() == "12:45"

    def test_creating_shows_the_timespan(self):
        grid = build_grid([])
        grid.widget.set_current_employee_id(0)
        row_y = grid.widget.row_height // 2
        start = QPoint(grid.widget.row_label_width + grid.pixels_for(90), row_y)

        press(grid.widget, start)
        move(grid.widget, QPoint(start.x() + grid.pixels_for(120), row_y))

        label = grid.widget._drag.label_text()
        assert label is not None and " - " in label

    def test_reordering_tasks_has_no_time_label(self, grid):
        start = QPoint(5, grid.body(0).y())
        press(grid.widget, start)
        move(grid.widget, QPoint(5, start.y() + 40))

        assert grid.widget._drag.label_text() is None

    def test_the_label_follows_the_pointer(self, grid):
        press(grid.widget, grid.body(0))

        first = grid.shifted(grid.body(0), minutes=30)
        move(grid.widget, first)
        near = grid.widget._renderer.drag_label_rect("10:00 - 13:00", drag=grid.widget._drag, bounds=grid.widget.rect())

        second = grid.shifted(grid.body(0), minutes=90)
        move(grid.widget, second)
        far = grid.widget._renderer.drag_label_rect("10:00 - 13:00", drag=grid.widget._drag, bounds=grid.widget.rect())

        assert far.left() > near.left()

    def test_the_label_stays_inside_the_widget_at_the_right_edge(self, grid):
        press(grid.widget, grid.body(0))
        move(grid.widget, QPoint(grid.widget.width() - 1, grid.body(0).y()))

        rect = grid.widget._renderer.drag_label_rect(
            grid.widget._drag.label_text() or "", drag=grid.widget._drag, bounds=grid.widget.rect()
        )
        assert rect.right() <= grid.widget.width()
        assert rect.left() >= 0

    def test_the_label_stays_inside_the_widget_at_the_top(self, grid):
        press(grid.widget, grid.body(0))
        move(grid.widget, QPoint(grid.body(0).x() + 40, 0))

        rect = grid.widget._renderer.drag_label_rect(
            grid.widget._drag.label_text() or "", drag=grid.widget._drag, bounds=grid.widget.rect()
        )
        assert rect.top() >= 0

    def test_the_label_is_gone_once_the_drag_ends(self, grid):
        drag(grid.widget, grid.body(0), grid.shifted(grid.body(0), minutes=30))
        assert grid.widget._drag.label_text() is None
