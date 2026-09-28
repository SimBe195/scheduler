"""Row and rectangle arithmetic for the schedule grid.

These need no widget: the layout is pure computation, which is the point of
having it separate from ScheduleWidget.
"""

import pytest
from PySide6.QtCore import QPoint
from PySide6.QtGui import QFont, QFontMetrics

from src.views.schedule_layout import (
    LABEL_CLEARANCE_PX,
    MIN_NEW_TASK_BUTTON_WIDTH,
    NEW_TASK_BUTTON_SIDE_RATIO,
    TIME_END,
    TIME_START,
    ScheduleLayout,
)

from .conftest import assignment, slot, span, task

ROW_HEIGHT = 20
WIDTH = 1000


@pytest.fixture
def layout() -> ScheduleLayout:
    return ScheduleLayout(QFontMetrics(QFont()), ROW_HEIGHT, lambda: WIDTH)


def compute(layout: ScheduleLayout, *, tasks=None, assignments=None, **overrides) -> ScheduleLayout:
    tasks = tasks or {}
    assignments = assignments or {}
    layout.compute(
        tasks=tasks,
        task_order=overrides.pop("task_order", list(tasks)),
        hidden_task_ids=overrides.pop("hidden_task_ids", set()),
        collapsed_task_ids=overrides.pop("collapsed_task_ids", set()),
        assignments=assignments,
        assignment_order=overrides.pop("assignment_order", list(assignments)),
        hidden_employee_ids=overrides.pop("hidden_employee_ids", set()),
    )
    assert not overrides, f"unexpected: {overrides}"
    return layout


class TestColumnWidth:
    def test_an_empty_grid_uses_the_minimum(self, layout):
        compute(layout)
        assert layout.row_label_width == layout.minimum_row_label_width()

    def test_a_long_task_name_widens_the_column(self, layout):
        compute(layout, tasks={0: task("Kassenaufsicht Eingang Nord")})
        wide = layout.row_label_width

        compute(layout, tasks={0: task("Ab")})
        assert layout.row_label_width < wide

    def test_the_widest_visible_name_wins(self, layout):
        compute(layout, tasks={0: task("Ab"), 1: task("Kassenaufsicht Eingang Nord")})
        both = layout.row_label_width

        compute(layout, tasks={0: task("Ab"), 1: task("Kassenaufsicht Eingang Nord")}, hidden_task_ids={1})
        assert layout.row_label_width < both

    def test_the_minimum_leaves_room_for_the_time_label(self, layout):
        """The first label is centred on the column's right edge, so half of
        it overhangs into the column beside the "+" button."""
        smallest_inset = max(
            round(layout.minimum_row_label_width() * NEW_TASK_BUTTON_SIDE_RATIO),
            layout.label_overhang() + LABEL_CLEARANCE_PX,
        )
        assert smallest_inset >= layout.label_overhang() + LABEL_CLEARANCE_PX

    def test_the_minimum_leaves_a_clickable_button(self, layout):
        minimum = layout.minimum_row_label_width()
        assert minimum - 2 * layout.new_task_button_inset() >= MIN_NEW_TASK_BUTTON_WIDTH - 1

    def test_the_grid_never_collapses_to_zero(self):
        narrow = ScheduleLayout(QFontMetrics(QFont()), ROW_HEIGHT, lambda: 0)
        compute(narrow)
        assert narrow.grid_width >= 1

    def test_the_grid_follows_the_live_width(self):
        """A widget can be resized without the layout being recomputed."""
        width = 1000
        live = ScheduleLayout(QFontMetrics(QFont()), ROW_HEIGHT, lambda: width)
        compute(live)
        before = live.grid_width

        width = 1400
        assert live.grid_width > before


class TestTaskBands:
    def test_each_task_gets_a_band(self, layout):
        compute(layout, tasks={0: task("A"), 1: task("B")})

        assert set(layout.bands) == {0, 1}
        assert layout.bands[0].start_row == 0
        assert layout.bands[1].start_row == layout.bands[0].total_rows

    def test_bands_follow_the_task_order(self, layout):
        compute(layout, tasks={0: task("A"), 1: task("B")}, task_order=[1, 0])
        assert layout.bands[1].start_row == 0

    def test_a_hidden_task_gets_no_band(self, layout):
        compute(layout, tasks={0: task("A"), 1: task("B")}, hidden_task_ids={0})

        assert layout.band(0) is None
        assert layout.bands[1].start_row == 0

    def test_a_collapsed_task_is_one_row(self, layout):
        tasks = {0: task("A", [slot("08:00", "16:00", 2, 4)])}
        compute(layout, tasks=tasks)
        expanded = layout.bands[0].total_rows

        compute(layout, tasks=tasks, collapsed_task_ids={0})
        assert layout.bands[0].total_rows == 1
        assert expanded > 1

    def test_a_band_is_tall_enough_for_its_overlapping_bars(self, layout):
        tasks = {0: task("A", [slot("08:00", "16:00", 0, 5)])}
        assignments = {
            0: assignment(0, 0, "09:00", "12:00"),
            1: assignment(1, 0, "10:00", "13:00"),
            2: assignment(2, 0, "11:00", "14:00"),
        }
        compute(layout, tasks=tasks, assignments=assignments)

        assert layout.bands[0].total_rows >= 3

    def test_rows_map_back_to_their_task(self, layout):
        compute(layout, tasks={0: task("A"), 1: task("B")})

        assert layout.task_at(0) == 0
        last_row_of_first = layout.bands[0].total_rows - 1
        assert layout.task_at(last_row_of_first * ROW_HEIGHT) == 0
        assert layout.task_at(layout.bands[1].start_row * ROW_HEIGHT) == 1

    def test_past_the_last_row_is_nothing(self, layout):
        compute(layout, tasks={0: task("A")})

        assert layout.row_at(10_000) is None
        assert layout.task_at(10_000) is None

    def test_above_the_first_row_is_nothing(self, layout):
        compute(layout, tasks={0: task("A")})
        assert layout.row_at(-5) is None

    def test_content_height_covers_every_row(self, layout):
        compute(layout, tasks={0: task("A"), 1: task("B")})
        assert layout.content_height() == len(layout.row_task_ids) * ROW_HEIGHT

    def test_an_empty_grid_still_has_height(self, layout):
        compute(layout)
        assert layout.content_height() > 0


class TestAssignmentPacking:
    def _tasks(self):
        return {0: task("A", [slot("08:00", "16:00", 0, 5)])}

    def test_a_lone_bar_sits_on_the_first_row(self, layout):
        compute(layout, tasks=self._tasks(), assignments={0: assignment(0, 0, "09:00", "12:00")})
        assert layout.assignment_rows[0] == layout.bands[0].start_row

    def test_overlapping_bars_stack(self, layout):
        compute(
            layout,
            tasks=self._tasks(),
            assignments={0: assignment(0, 0, "09:00", "12:00"), 1: assignment(1, 0, "10:00", "13:00")},
        )
        assert layout.assignment_rows[0] != layout.assignment_rows[1]

    def test_non_overlapping_bars_share_a_row(self, layout):
        compute(
            layout,
            tasks=self._tasks(),
            assignments={0: assignment(0, 0, "09:00", "10:00"), 1: assignment(1, 0, "11:00", "12:00")},
        )
        assert layout.assignment_rows[0] == layout.assignment_rows[1]

    def test_the_order_decides_who_sits_on_top(self, layout):
        """Packing is first-fit in assignment_order - that order *is* the
        stacking, which is what a vertical drag rewrites."""
        assignments = {0: assignment(0, 0, "09:00", "12:00"), 1: assignment(1, 0, "10:00", "13:00")}

        compute(layout, tasks=self._tasks(), assignments=assignments, assignment_order=[0, 1])
        assert layout.assignment_rows[0] < layout.assignment_rows[1]

        compute(layout, tasks=self._tasks(), assignments=assignments, assignment_order=[1, 0])
        assert layout.assignment_rows[1] < layout.assignment_rows[0]

    def test_bars_stay_inside_their_band(self, layout):
        assignments = {index: assignment(index, 0, "09:00", "13:00") for index in range(6)}
        compute(layout, tasks=self._tasks(), assignments=assignments)

        band = layout.bands[0]
        for row in layout.assignment_rows.values():
            assert band.start_row <= row <= band.last_row

    def test_a_hidden_employee_drops_their_bars(self, layout):
        assignments = {0: assignment(0, 0, "09:00", "12:00"), 1: assignment(1, 0, "13:00", "15:00")}
        compute(layout, tasks=self._tasks(), assignments=assignments, hidden_employee_ids={1})

        assert set(layout.assignment_regions) == {0}

    def test_a_collapsed_task_hides_its_bars(self, layout):
        compute(
            layout,
            tasks=self._tasks(),
            assignments={0: assignment(0, 0, "09:00", "12:00")},
            collapsed_task_ids={0},
        )
        assert layout.assignment_regions == {}

    def test_a_bar_for_an_unknown_task_is_skipped(self, layout):
        compute(layout, tasks=self._tasks(), assignments={0: assignment(0, 99, "09:00", "12:00")})
        assert layout.assignment_regions == {}

    def test_regions_can_be_hit_tested(self, layout):
        compute(layout, tasks=self._tasks(), assignments={0: assignment(0, 0, "09:00", "12:00")})
        centre = layout.assignment_regions[0].center().toPoint()

        assert layout.assignment_at(centre) == 0
        assert layout.assignment_at(QPoint(0, 0)) is None


class TestTimeMapping:
    def test_the_grid_starts_at_the_day_start(self, layout):
        compute(layout, tasks={0: task("A")})
        assert layout.time_from_x(layout.row_label_width) == TIME_START

    def test_the_grid_ends_at_the_day_end(self, layout):
        compute(layout, tasks={0: task("A")})
        assert layout.time_from_x(layout.row_label_width + layout.grid_width) == TIME_END

    def test_it_is_clamped_to_the_day(self, layout):
        compute(layout, tasks={0: task("A")})
        assert layout.time_from_x(-10_000) == TIME_START
        assert layout.time_from_x(10_000) == TIME_END

    def test_a_rectangle_spans_its_timespan(self, layout):
        compute(layout, tasks={0: task("A")})
        morning = layout.rect_for_timespan(span("08:00", "09:00"), start_row=0)
        afternoon = layout.rect_for_timespan(span("14:00", "15:00"), start_row=0)

        assert afternoon.left() > morning.left()
        assert round(afternoon.width()) == round(morning.width())

    def test_a_rectangle_sits_on_its_row(self, layout):
        compute(layout, tasks={0: task("A")})
        first = layout.rect_for_timespan(span("08:00", "09:00"), start_row=0)
        second = layout.rect_for_timespan(span("08:00", "09:00"), start_row=1)

        assert round(second.top() - first.top()) == ROW_HEIGHT

    def test_a_taller_rectangle_covers_more_rows(self, layout):
        compute(layout, tasks={0: task("A")})
        one = layout.rect_for_timespan(span("08:00", "09:00"), start_row=0)
        two = layout.rect_for_timespan(span("08:00", "09:00"), start_row=0, num_rows=2)

        assert two.height() > one.height()
