import pytest
from PySide6.QtCore import QTime

from src.timespan import (
    STEP_MINUTES,
    GroupTimespan,
    Timespan,
    format_minutes,
    is_aligned,
    minutes_of_day,
    snap_to_step,
)

from .conftest import span, time


class TestBasics:
    def test_total_minutes(self):
        assert span("08:00", "09:30").total_minutes() == 90

    def test_total_minutes_is_an_int(self):
        # format_minutes and the employee panel format this with :02d.
        assert isinstance(span("08:00", "08:05").total_minutes(), int)

    @pytest.mark.parametrize(
        "moment,expected",
        [("07:59", False), ("08:00", True), ("09:59", True), ("10:00", False)],
    )
    def test_contains_is_half_open(self, moment, expected):
        assert span("08:00", "10:00").contains(time(moment)) is expected

    def test_minutes_of_day(self):
        assert minutes_of_day(time("08:30")) == 510


class TestOverlap:
    def test_touching_spans_do_not_overlap(self):
        assert span("08:00", "10:00").overlaps(span("10:00", "12:00")) is False

    def test_partial_overlap(self):
        assert span("08:00", "10:00").overlaps(span("09:00", "12:00")) is True

    def test_nested_span_overlaps(self):
        # A short assignment inside a long one must count as a conflict.
        assert span("08:00", "16:00").overlaps(span("09:00", "10:00")) is True

    def test_overlap_minutes(self):
        assert span("08:00", "10:00").overlap_minutes(span("09:00", "12:00")) == 60

    def test_overlap_minutes_is_negative_when_disjoint(self):
        assert span("08:00", "09:00").overlap_minutes(span("10:00", "11:00")) < 0


class TestIntersection:
    def test_intersection(self):
        assert span("08:00", "10:00").intersection(span("09:00", "12:00")) == span("09:00", "10:00")

    def test_disjoint_intersection_is_none(self):
        assert span("08:00", "09:00").intersection(span("10:00", "11:00")) is None

    def test_touching_intersection_is_none(self):
        assert span("08:00", "10:00").intersection(span("10:00", "12:00")) is None


class TestConcurrentOverlaps:
    def test_counts_simultaneous_spans(self):
        slot = GroupTimespan(time("08:00"), time("12:00"), 0, 5)
        assert slot.concurrent_overlaps([span("08:00", "10:00"), span("09:00", "11:00")]) == 2

    def test_sequential_spans_never_exceed_one(self):
        slot = GroupTimespan(time("08:00"), time("12:00"), 0, 5)
        assert slot.concurrent_overlaps([span("08:00", "10:00"), span("10:00", "12:00")]) == 1

    def test_empty(self):
        assert GroupTimespan(time("08:00"), time("12:00"), 0, 5).concurrent_overlaps([]) == 0

    def test_is_exact_on_the_step_grid(self):
        """The tick scan is only exact for aligned spans - which the time
        widgets now guarantee. This pins that contract."""
        slot = GroupTimespan(time("08:00"), time("09:00"), 0, 5)
        a, b = span("08:05", "08:20"), span("08:10", "08:15")
        assert a.is_aligned() and b.is_aligned()
        assert slot.concurrent_overlaps([a, b]) == 2


class TestSnapping:
    @pytest.mark.parametrize(
        "raw,expected",
        [
            ("08:00", "08:00"),
            ("08:01", "08:00"),
            ("08:02", "08:00"),
            ("08:03", "08:05"),
            ("08:07", "08:05"),
            ("08:58", "09:00"),
        ],
    )
    def test_snap_to_nearest_step(self, raw, expected):
        assert snap_to_step(time(raw)) == time(expected)

    def test_snapping_never_produces_an_invalid_time(self):
        # Rounding 23:59 up would be QTime(24, 0), which is invalid.
        snapped = snap_to_step(QTime(23, 59))
        assert snapped.isValid()
        assert snapped == QTime(23, 59)

    def test_snapping_is_idempotent(self):
        once = snap_to_step(time("08:03"))
        assert snap_to_step(once) == once

    @pytest.mark.parametrize("aligned", ["08:00", "08:05", "23:55"])
    def test_is_aligned_true(self, aligned):
        assert is_aligned(time(aligned))

    @pytest.mark.parametrize("misaligned", ["08:01", "08:04", "23:59"])
    def test_is_aligned_false(self, misaligned):
        assert not is_aligned(time(misaligned))

    def test_timespan_alignment_needs_both_ends(self):
        assert span("08:00", "09:00").is_aligned()
        assert not span("08:00", "09:01").is_aligned()
        assert not span("08:01", "09:00").is_aligned()

    def test_step_is_five_minutes(self):
        assert STEP_MINUTES == 5


class TestOrdering:
    def test_sorts_by_start(self):
        spans = [span("10:00", "11:00"), span("08:00", "09:00"), span("09:00", "10:00")]
        assert sorted(spans) == [span("08:00", "09:00"), span("09:00", "10:00"), span("10:00", "11:00")]

    def test_str(self):
        assert str(span("08:00", "16:30")) == "08:00 - 16:30 Uhr"


class TestFormatMinutes:
    @pytest.mark.parametrize(
        "minutes,expected",
        [(0, "00:00"), (5, "00:05"), (60, "01:00"), (90, "01:30"), (600, "10:00"), (1500, "25:00")],
    )
    def test_format(self, minutes, expected):
        assert format_minutes(minutes) == expected


def test_group_timespan_is_a_timespan():
    slot = GroupTimespan(time("08:00"), time("12:00"), 1, 3)
    assert isinstance(slot, Timespan)
    assert (slot.min_people, slot.max_people) == (1, 3)
