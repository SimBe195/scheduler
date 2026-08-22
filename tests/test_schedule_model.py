import pytest

from src.assignment import Assignment
from src.schedule_model import AssignmentFailedException, DailySchedule, ScheduleModel
from src.types import Weekday
from src.warnings import SEVERITY_MAP, Severity, WarningType

from .conftest import assignment, employee, slot, span, task


def warning_types(model) -> list[WarningType]:
    return [warning.warning_type for warning in model.compute_warnings()]


class TestAddAssignment:
    def test_valid_assignment_is_stored(self, model):
        assignment_id = model.add_assignment(Weekday.MONDAY, assignment(0, 0, "09:00", "12:00"))
        assert len(model.all_assignments(Weekday.MONDAY)) == 1
        assert model.get_daily_schedule(Weekday.MONDAY).assignment_manager.has_id(assignment_id)

    def test_rejects_unknown_task(self, model):
        with pytest.raises(AssignmentFailedException, match="unbekannte Aufgabe"):
            model.add_assignment(Weekday.MONDAY, assignment(0, 99, "09:00", "12:00"))

    def test_rejects_unknown_employee(self, model):
        with pytest.raises(AssignmentFailedException, match="unbekannten Mitarbeiter"):
            model.add_assignment(Weekday.MONDAY, assignment(99, 0, "09:00", "12:00"))

    def test_rejects_inverted_timespan(self, model):
        with pytest.raises(AssignmentFailedException, match="Startzeit muss vor der Endzeit"):
            model.add_assignment(Weekday.MONDAY, assignment(0, 0, "12:00", "09:00"))

    def test_rejects_empty_timespan(self, model):
        with pytest.raises(AssignmentFailedException):
            model.add_assignment(Weekday.MONDAY, assignment(0, 0, "09:00", "09:00"))

    @pytest.mark.parametrize("start,end", [("09:01", "12:00"), ("09:00", "12:03"), ("09:02", "12:04")])
    def test_rejects_times_off_the_five_minute_grid(self, model, start, end):
        with pytest.raises(AssignmentFailedException, match="5-Minuten-Schritten"):
            model.add_assignment(Weekday.MONDAY, assignment(0, 0, start, end))

    def test_rejects_timespan_outside_every_slot(self, model):
        with pytest.raises(AssignmentFailedException, match="passt in keinen Slot"):
            model.add_assignment(Weekday.MONDAY, assignment(0, 0, "16:00", "17:00"))

    def test_rejects_timespan_straddling_a_slot_edge(self, model):
        with pytest.raises(AssignmentFailedException, match="passt in keinen Slot"):
            model.add_assignment(Weekday.MONDAY, assignment(0, 0, "07:00", "09:00"))


class TestNoDoubleBooking:
    def test_rejects_overlapping_assignment_for_same_employee(self, model):
        model.add_task(Weekday.MONDAY, task("Lager"))
        model.add_assignment(Weekday.MONDAY, assignment(0, 0, "09:00", "12:00"))

        with pytest.raises(AssignmentFailedException, match="bereits eine andere Zuteilung"):
            model.add_assignment(Weekday.MONDAY, assignment(0, 1, "11:00", "14:00"))

    def test_rejects_nested_assignment_for_same_employee(self, model):
        """A short assignment fully inside a longer one must be impossible."""
        model.add_task(Weekday.MONDAY, task("Lager"))
        model.add_assignment(Weekday.MONDAY, assignment(0, 0, "08:00", "16:00"))

        with pytest.raises(AssignmentFailedException, match="bereits eine andere Zuteilung"):
            model.add_assignment(Weekday.MONDAY, assignment(0, 1, "09:00", "10:00"))

    def test_rejects_identical_assignment_twice(self, model):
        model.add_assignment(Weekday.MONDAY, assignment(0, 0, "09:00", "12:00"))
        with pytest.raises(AssignmentFailedException):
            model.add_assignment(Weekday.MONDAY, assignment(0, 0, "09:00", "12:00"))

    def test_allows_back_to_back_assignments(self, model):
        model.add_assignment(Weekday.MONDAY, assignment(0, 0, "09:00", "12:00"))
        model.add_assignment(Weekday.MONDAY, assignment(0, 0, "12:00", "14:00"))
        assert len(model.all_assignments(Weekday.MONDAY)) == 2

    def test_same_time_on_a_different_day_is_fine(self, model):
        model.add_task(Weekday.TUESDAY, task())
        model.add_assignment(Weekday.MONDAY, assignment(0, 0, "09:00", "12:00"))
        model.add_assignment(Weekday.TUESDAY, assignment(0, 0, "09:00", "12:00"))
        assert len(model.all_assignments(Weekday.TUESDAY)) == 1


class TestMaxPeople:
    @pytest.fixture
    def crowded(self):
        model = ScheduleModel()
        for name in ("Anna", "Ben", "Cem"):
            model.add_employee(employee(name))
        model.add_task(Weekday.MONDAY, task(slots=[slot("08:00", "16:00", min_people=0, max_people=2)]))
        return model

    def test_allows_up_to_the_maximum(self, crowded):
        crowded.add_assignment(Weekday.MONDAY, assignment(0, 0, "09:00", "12:00"))
        crowded.add_assignment(Weekday.MONDAY, assignment(1, 0, "09:00", "12:00"))
        assert len(crowded.all_assignments(Weekday.MONDAY)) == 2

    def test_rejects_one_over_the_maximum(self, crowded):
        crowded.add_assignment(Weekday.MONDAY, assignment(0, 0, "09:00", "12:00"))
        crowded.add_assignment(Weekday.MONDAY, assignment(1, 0, "09:00", "12:00"))

        with pytest.raises(AssignmentFailedException, match="maximale Personenzahl"):
            crowded.add_assignment(Weekday.MONDAY, assignment(2, 0, "10:00", "11:00"))

    def test_rejects_only_where_the_overlap_is(self, crowded):
        crowded.add_assignment(Weekday.MONDAY, assignment(0, 0, "09:00", "12:00"))
        crowded.add_assignment(Weekday.MONDAY, assignment(1, 0, "09:00", "12:00"))
        # After 12:00 the slot is free again.
        crowded.add_assignment(Weekday.MONDAY, assignment(2, 0, "12:00", "14:00"))
        assert len(crowded.all_assignments(Weekday.MONDAY)) == 3

    def test_capacity_is_counted_per_slot_not_per_task(self):
        """Two slots of one task each have their own head count."""
        model = ScheduleModel()
        model.add_employee(employee("Anna"))
        model.add_employee(employee("Ben"))
        model.add_task(
            Weekday.MONDAY,
            task(slots=[slot("08:00", "10:00", max_people=1), slot("10:00", "12:00", max_people=1)]),
        )

        model.add_assignment(Weekday.MONDAY, assignment(0, 0, "08:00", "10:00"))
        # Filling the first slot must not block the second one.
        model.add_assignment(Weekday.MONDAY, assignment(1, 0, "10:00", "12:00"))

        assert len(model.all_assignments(Weekday.MONDAY)) == 2


class TestReplaceAssignment:
    def test_successful_edit_keeps_the_same_id(self, model):
        assignment_id = model.add_assignment(Weekday.MONDAY, assignment(0, 0, "09:00", "12:00"))
        model.replace_assignment(Weekday.MONDAY, assignment_id, assignment(0, 0, "09:00", "13:00", note="Neu"))

        stored = model.get_daily_schedule(Weekday.MONDAY).assignment_manager.get(assignment_id)
        assert stored.timespan == span("09:00", "13:00")
        assert stored.note == "Neu"
        assert len(model.all_assignments(Weekday.MONDAY)) == 1

    def test_an_edit_does_not_conflict_with_itself(self, model):
        """Shrinking an assignment must not trip the double-booking check."""
        assignment_id = model.add_assignment(Weekday.MONDAY, assignment(0, 0, "09:00", "12:00"))
        model.replace_assignment(Weekday.MONDAY, assignment_id, assignment(0, 0, "10:00", "11:00"))
        assert model.get_daily_schedule(Weekday.MONDAY).assignment_manager.get(assignment_id).timespan == span(
            "10:00", "11:00"
        )

    def test_rejected_edit_leaves_the_original_intact(self):
        """A failed edit must never destroy the assignment being edited."""
        model = ScheduleModel()
        model.add_employee(employee("Anna"))
        model.add_employee(employee("Ben"))
        model.add_task(Weekday.MONDAY, task(slots=[slot("08:00", "16:00", max_people=1)]))

        assignment_id = model.add_assignment(Weekday.MONDAY, assignment(0, 0, "09:00", "10:00"))
        model.add_assignment(Weekday.MONDAY, assignment(1, 0, "11:00", "12:00"))

        with pytest.raises(AssignmentFailedException):
            # Extending over Ben's assignment exceeds max_people of 1.
            model.replace_assignment(Weekday.MONDAY, assignment_id, assignment(0, 0, "09:00", "13:00"))

        surviving = model.get_daily_schedule(Weekday.MONDAY).assignment_manager.get(assignment_id)
        assert surviving.timespan == span("09:00", "10:00")
        assert len(model.all_assignments(Weekday.MONDAY)) == 2

    def test_replacing_a_missing_assignment_raises(self, model):
        with pytest.raises(AssignmentFailedException, match="existiert nicht mehr"):
            model.replace_assignment(Weekday.MONDAY, 42, assignment(0, 0, "09:00", "12:00"))


class TestEditTask:
    def test_assignments_are_recut_to_the_new_slots(self, model, monday):
        model.add_assignment(Weekday.MONDAY, assignment(0, 0, "09:00", "15:00"))

        dropped = monday.edit_task(0, task(slots=[slot("08:00", "12:00")]))

        assert dropped == 0
        remaining = [a for _, a in model.all_assignments(Weekday.MONDAY)]
        assert len(remaining) == 1
        assert remaining[0].timespan == span("09:00", "12:00")

    def test_notes_survive_a_recut(self, model, monday):
        model.add_assignment(Weekday.MONDAY, assignment(0, 0, "09:00", "15:00", note="Wichtig"))
        monday.edit_task(0, task(slots=[slot("08:00", "12:00")]))

        remaining = [a for _, a in model.all_assignments(Weekday.MONDAY)]
        assert [a.note for a in remaining] == ["Wichtig"]

    def test_assignments_outside_the_new_slots_are_reported_as_dropped(self, model, monday):
        model.add_assignment(Weekday.MONDAY, assignment(0, 0, "09:00", "10:00"))

        dropped = monday.edit_task(0, task(slots=[slot("13:00", "16:00")]))

        assert dropped == 1
        assert model.all_assignments(Weekday.MONDAY) == []

    def test_editing_an_unknown_task_just_stores_it(self):
        daily = DailySchedule()
        assert daily.edit_task(7, task()) == 0
        assert daily.task_manager.get(7).name == "Kasse"


class TestRemoval:
    def test_removing_a_task_removes_its_assignments(self, model):
        model.add_assignment(Weekday.MONDAY, assignment(0, 0, "09:00", "12:00"))
        model.remove_task(Weekday.MONDAY, 0)
        assert model.all_assignments(Weekday.MONDAY) == []

    def test_removing_an_employee_clears_every_day(self, model):
        model.add_task(Weekday.TUESDAY, task())
        model.add_assignment(Weekday.MONDAY, assignment(0, 0, "09:00", "12:00"))
        model.add_assignment(Weekday.TUESDAY, assignment(0, 0, "09:00", "12:00"))

        model.remove_employee(0)

        assert model.all_assignments(Weekday.MONDAY) == []
        assert model.all_assignments(Weekday.TUESDAY) == []
        assert model.all_employees() == []

    def test_bulk_cleanup_counts_and_respects_the_selection(self, model):
        model.add_employee(employee("Ben"))
        model.add_task(Weekday.TUESDAY, task())
        model.add_assignment(Weekday.MONDAY, assignment(0, 0, "09:00", "12:00"))
        model.add_assignment(Weekday.MONDAY, assignment(1, 0, "13:00", "15:00"))
        model.add_assignment(Weekday.TUESDAY, assignment(0, 0, "09:00", "12:00"))

        removed = model.remove_assignments_for_employees([0], [Weekday.MONDAY])

        assert removed == 1
        assert len(model.all_assignments(Weekday.MONDAY)) == 1
        assert len(model.all_assignments(Weekday.TUESDAY)) == 1

    @pytest.mark.parametrize("employee_ids,weekdays", [([], [Weekday.MONDAY]), ([0], [])])
    def test_bulk_cleanup_with_an_empty_selection_does_nothing(self, model, employee_ids, weekdays):
        model.add_assignment(Weekday.MONDAY, assignment(0, 0, "09:00", "12:00"))
        assert model.remove_assignments_for_employees(employee_ids, weekdays) == 0
        assert len(model.all_assignments(Weekday.MONDAY)) == 1


class TestAssignedMinutes:
    def test_sums_across_days(self, model):
        model.add_task(Weekday.TUESDAY, task())
        model.add_assignment(Weekday.MONDAY, assignment(0, 0, "09:00", "12:00"))
        model.add_assignment(Weekday.TUESDAY, assignment(0, 0, "09:00", "10:30"))
        assert model.employee_assigned_minutes(0) == 270

    def test_is_an_int_so_hour_formatting_works(self, model):
        model.add_assignment(Weekday.MONDAY, assignment(0, 0, "09:00", "12:00"))
        assert isinstance(model.employee_assigned_minutes(0), int)

    def test_zero_without_assignments(self, model):
        assert model.employee_assigned_minutes(0) == 0


class TestHoursWarnings:
    def test_under_hours(self, model):
        model.add_assignment(Weekday.MONDAY, assignment(0, 0, "09:00", "12:00"))  # 3h of 10h
        warnings = [w for w in model.compute_warnings() if w.warning_type is WarningType.EMPLOYEE_UNDER_HOURS]
        assert len(warnings) == 1
        assert "unterschreitet" in warnings[0].message
        assert "07:00" in warnings[0].message

    def test_over_hours_uses_the_over_hours_type(self, model):
        """This branch used to be tagged EMPLOYEE_UNDER_HOURS."""
        model.add_employee(employee("Kurz", hours=1))
        model.add_assignment(Weekday.MONDAY, assignment(1, 0, "09:00", "12:00"))  # 3h of 1h

        warnings = [w for w in model.compute_warnings() if w.warning_type is WarningType.EMPLOYEE_OVER_HOURS]
        assert len(warnings) == 1
        assert "überschreitet" in warnings[0].message
        assert "02:00" in warnings[0].message

    def test_exact_hours_produce_no_warning(self):
        model = ScheduleModel()
        model.add_employee(employee("Anna", hours=3))
        model.add_task(Weekday.MONDAY, task())
        model.add_assignment(Weekday.MONDAY, assignment(0, 0, "09:00", "12:00"))

        assert WarningType.EMPLOYEE_UNDER_HOURS not in warning_types(model)
        assert WarningType.EMPLOYEE_OVER_HOURS not in warning_types(model)


class TestRunAndBreakWarnings:
    def test_long_stretch_without_a_break(self):
        model = ScheduleModel()
        model.add_employee(employee("Anna", hours=7))
        model.add_task(Weekday.MONDAY, task(slots=[slot("08:00", "17:00")]))
        model.add_assignment(Weekday.MONDAY, assignment(0, 0, "08:00", "15:00"))  # 7h > 6h

        assert WarningType.NO_BREAK in warning_types(model)

    def test_exactly_six_hours_is_fine(self):
        model = ScheduleModel()
        model.add_employee(employee("Anna", hours=6))
        model.add_task(Weekday.MONDAY, task(slots=[slot("08:00", "17:00")]))
        model.add_assignment(Weekday.MONDAY, assignment(0, 0, "08:00", "14:00"))

        assert WarningType.NO_BREAK not in warning_types(model)

    def test_back_to_back_assignments_form_one_run(self):
        """Adjacent assignments are one stretch, with no break between them."""
        model = ScheduleModel()
        model.add_employee(employee("Anna", hours=7))
        model.add_task(Weekday.MONDAY, task(slots=[slot("08:00", "17:00")]))
        model.add_assignment(Weekday.MONDAY, assignment(0, 0, "08:00", "12:00"))
        model.add_assignment(Weekday.MONDAY, assignment(0, 0, "12:00", "15:00"))

        types = warning_types(model)
        assert WarningType.NO_BREAK in types
        assert WarningType.LONG_BREAK not in types

    def test_long_break_uses_the_long_break_type(self):
        """A break over 30 minutes used to be reported as MULTIPLE_BREAKS."""
        model = ScheduleModel()
        model.add_employee(employee("Anna", hours=4))
        model.add_task(Weekday.MONDAY, task(slots=[slot("08:00", "17:00")]))
        model.add_assignment(Weekday.MONDAY, assignment(0, 0, "08:00", "10:00"))
        model.add_assignment(Weekday.MONDAY, assignment(0, 0, "11:00", "13:00"))  # 60 min break

        warnings = [w for w in model.compute_warnings() if w.warning_type is WarningType.LONG_BREAK]
        assert len(warnings) == 1
        assert "60 Minuten" in warnings[0].message
        assert SEVERITY_MAP[WarningType.LONG_BREAK] is Severity.INFO

    def test_short_break_is_not_reported(self):
        model = ScheduleModel()
        model.add_employee(employee("Anna", hours=4))
        model.add_task(Weekday.MONDAY, task(slots=[slot("08:00", "17:00")]))
        model.add_assignment(Weekday.MONDAY, assignment(0, 0, "08:00", "10:00"))
        model.add_assignment(Weekday.MONDAY, assignment(0, 0, "10:15", "12:00"))  # 15 min

        assert WarningType.LONG_BREAK not in warning_types(model)

    def test_multiple_breaks(self):
        model = ScheduleModel()
        model.add_employee(employee("Anna", hours=4))
        model.add_task(Weekday.MONDAY, task(slots=[slot("08:00", "17:00")]))
        for start, end in [("08:00", "09:00"), ("09:30", "10:30"), ("11:00", "12:00")]:
            model.add_assignment(Weekday.MONDAY, assignment(0, 0, start, end))

        warnings = [w for w in model.compute_warnings() if w.warning_type is WarningType.MULTIPLE_BREAKS]
        assert len(warnings) == 1
        assert "2 Pausen" in warnings[0].message

    def test_short_work_period(self, model):
        model.add_assignment(Weekday.MONDAY, assignment(0, 0, "09:00", "09:30"))
        assert WarningType.SHORT_WORKTIME in warning_types(model)


class TestNestedAssignmentsDoNotTruncateARun:
    """Regression for the run-merging bug.

    add_assignment now makes nested assignments impossible, but a file written
    by an older version can still contain them, so the warning pass has to cope.
    The bug made the run end at the *last* assignment's end rather than the
    latest one, inventing a break and hiding a real NO_BREAK warning.
    """

    @pytest.fixture
    def with_nested_assignment(self):
        model = ScheduleModel()
        model.add_employee(employee("Anna", hours=8))
        task_id = model.add_task(Weekday.MONDAY, task(slots=[slot("08:00", "17:00")]))
        daily = model.get_daily_schedule(Weekday.MONDAY)
        # Written directly, bypassing validation, exactly as a legacy file would.
        for start, end in [("08:00", "16:00"), ("09:00", "10:00"), ("11:00", "12:00")]:
            daily.assignment_manager.add(Assignment(employee_id=0, task_id=task_id, timespan=span(start, end)))
        return model

    def test_no_phantom_break_is_invented(self, with_nested_assignment):
        assert WarningType.LONG_BREAK not in warning_types(with_nested_assignment)
        assert WarningType.MULTIPLE_BREAKS not in warning_types(with_nested_assignment)

    def test_no_phantom_short_work_period(self, with_nested_assignment):
        assert WarningType.SHORT_WORKTIME not in warning_types(with_nested_assignment)

    def test_the_real_missing_break_is_still_reported(self, with_nested_assignment):
        warnings = [w for w in with_nested_assignment.compute_warnings() if w.warning_type is WarningType.NO_BREAK]
        assert len(warnings) == 1
        assert "08:00" in warnings[0].message and "16:00" in warnings[0].message

    def test_the_overlap_itself_is_reported(self, with_nested_assignment):
        assert WarningType.EMPLOYEE_DUAL_ASSIGNED in warning_types(with_nested_assignment)


class TestUnderstaffingWarnings:
    def test_uncovered_stretch_is_reported(self):
        model = ScheduleModel()
        model.add_employee(employee("Anna", hours=2))
        model.add_task(Weekday.MONDAY, task(slots=[slot("08:00", "12:00", min_people=1)]))
        model.add_assignment(Weekday.MONDAY, assignment(0, 0, "08:00", "10:00"))

        warnings = [w for w in model.compute_warnings() if w.warning_type is WarningType.SLOT_UNDERSTAFFED]
        assert len(warnings) == 1
        assert "10:00" in warnings[0].message and "12:00" in warnings[0].message

    def test_fully_covered_slot_is_quiet(self):
        model = ScheduleModel()
        model.add_employee(employee("Anna", hours=4))
        model.add_task(Weekday.MONDAY, task(slots=[slot("08:00", "12:00", min_people=1)]))
        model.add_assignment(Weekday.MONDAY, assignment(0, 0, "08:00", "12:00"))

        assert WarningType.SLOT_UNDERSTAFFED not in warning_types(model)

    def test_slot_without_a_minimum_is_never_understaffed(self, model):
        assert WarningType.SLOT_UNDERSTAFFED not in warning_types(model)

    def test_a_gap_in_the_middle_is_reported(self):
        model = ScheduleModel()
        model.add_employee(employee("Anna", hours=4))
        model.add_task(Weekday.MONDAY, task(slots=[slot("08:00", "12:00", min_people=1)]))
        model.add_assignment(Weekday.MONDAY, assignment(0, 0, "08:00", "09:00"))
        model.add_assignment(Weekday.MONDAY, assignment(0, 0, "11:00", "12:00"))

        warnings = [w for w in model.compute_warnings() if w.warning_type is WarningType.SLOT_UNDERSTAFFED]
        assert len(warnings) == 1
        assert "09:00" in warnings[0].message and "11:00" in warnings[0].message


def test_every_warning_type_has_a_severity():
    for warning_type in WarningType:
        assert warning_type in SEVERITY_MAP


def test_empty_model_produces_no_warnings():
    assert ScheduleModel().compute_warnings() == []


def test_clear_empties_everything():
    model = ScheduleModel()
    model.add_employee(employee())
    model.add_task(Weekday.MONDAY, task())
    model.add_assignment(Weekday.MONDAY, assignment(0, 0, "09:00", "12:00"))

    model.clear()

    assert model.all_employees() == []
    assert model.all_tasks(Weekday.MONDAY) == []
    assert model.all_assignments(Weekday.MONDAY) == []


def test_every_weekday_has_a_daily_schedule():
    model = ScheduleModel()
    for weekday in Weekday:
        assert isinstance(model.get_daily_schedule(weekday), DailySchedule)
