"""Tests for the widget-level logic that used to crash or leak bad values.

These drive the widgets directly rather than through synthetic mouse events;
the aim is the geometry and validation logic, not Qt's event plumbing.
"""

import pytest
from PySide6.QtCore import QTime

from src.assignment import Assignment
from src.timespan import STEP_MINUTES, is_aligned
from src.views.schedule_widget import TIME_END, TIME_START, ScheduleWidget
from src.views.task_entry_dialog import TaskEntryDialog
from src.views.time_edit_widget import TimeEditWidget

from .conftest import employee, slot, span, task, time


class TestTimeEditWidgetSnapsToFiveMinutes:
    """Every time in the application comes through this widget."""

    @pytest.mark.parametrize("typed,expected", [("08:01", "08:00"), ("08:03", "08:05"), ("08:07", "08:05")])
    def test_a_typed_value_is_snapped_on_read(self, typed, expected):
        widget = TimeEditWidget()
        # setTime is what a typed value ultimately lands in.
        widget.setTime(time(typed))
        assert widget.time() == time(expected)

    @pytest.mark.parametrize("minute", range(60))
    def test_no_minute_can_produce_an_unaligned_read(self, minute):
        widget = TimeEditWidget()
        widget.setTime(QTime(9, minute))
        assert is_aligned(widget.time())

    def test_stepping_up_moves_one_increment(self):
        widget = TimeEditWidget()
        widget.setTime(time("09:00"))
        widget.setCurrentSection(TimeEditWidget.Section.MinuteSection)
        widget.stepBy(1)
        assert widget.time() == time("09:05")

    def test_stepping_down_moves_one_increment(self):
        widget = TimeEditWidget()
        widget.setTime(time("09:05"))
        widget.setCurrentSection(TimeEditWidget.Section.MinuteSection)
        widget.stepBy(-1)
        assert widget.time() == time("09:00")

    def test_stepping_respects_the_maximum(self):
        widget = TimeEditWidget()
        widget.setMinimumTime(time("08:00"))
        widget.setMaximumTime(time("09:00"))
        widget.setTime(time("09:00"))
        widget.setCurrentSection(TimeEditWidget.Section.MinuteSection)
        widget.stepBy(1)
        assert widget.time() <= time("09:00")

    def test_stepping_respects_the_minimum(self):
        widget = TimeEditWidget()
        widget.setMinimumTime(time("08:00"))
        widget.setMaximumTime(time("09:00"))
        widget.setTime(time("08:00"))
        widget.setCurrentSection(TimeEditWidget.Section.MinuteSection)
        widget.stepBy(-1)
        assert widget.time() >= time("08:00")

    def test_the_increment_is_configurable(self):
        widget = TimeEditWidget(increment_minutes=15)
        widget.setTime(time("09:07"))
        assert widget.time() == time("09:00")

    def test_default_increment_matches_the_model(self):
        assert TimeEditWidget()._increment_minutes == STEP_MINUTES


class TestScheduleWidgetCropping:
    @pytest.fixture
    def widget(self) -> ScheduleWidget:
        widget = ScheduleWidget()
        widget.resize(1000, 400)
        return widget

    def test_a_task_without_slots_does_not_crash(self, widget):
        """Dragging on a slot-less task used to raise ValueError from max()."""
        assert widget._crop_to_task_timespan(span("08:00", "09:00"), task("Leer", [])) is None

    def test_a_span_inside_a_slot_is_unchanged(self, widget):
        cropped = widget._crop_to_task_timespan(span("09:00", "12:00"), task(slots=[slot("08:00", "16:00")]))
        assert cropped == span("09:00", "12:00")

    def test_a_span_is_cropped_to_the_slot(self, widget):
        cropped = widget._crop_to_task_timespan(span("07:00", "12:00"), task(slots=[slot("08:00", "16:00")]))
        assert cropped == span("08:00", "12:00")

    def test_a_span_outside_every_slot_is_rejected(self, widget):
        assert widget._crop_to_task_timespan(span("17:00", "18:00"), task(slots=[slot("08:00", "16:00")])) is None

    def test_a_sliver_of_overlap_is_rejected(self, widget):
        cropped = widget._crop_to_task_timespan(span("07:00", "08:00"), task(slots=[slot("08:00", "16:00")]))
        assert cropped is None

    def test_the_best_fitting_slot_wins(self, widget):
        two_slots = task(slots=[slot("08:00", "09:00"), slot("12:00", "16:00")])
        cropped = widget._crop_to_task_timespan(span("11:00", "15:00"), two_slots)
        assert cropped == span("12:00", "15:00")


class TestScheduleWidgetGeometry:
    @pytest.fixture
    def widget(self) -> ScheduleWidget:
        widget = ScheduleWidget()
        widget.set_employees([(0, employee())])
        widget.set_tasks([(0, task(slots=[slot("08:00", "16:00", 1, 3)]))])
        widget.resize(1000, 400)
        return widget

    def test_grid_width_is_never_zero(self, widget):
        """_time_from_x divides by this."""
        widget.resize(1, 400)
        assert widget.grid_width >= 1
        widget._time_from_x(0)  # must not raise

    def test_grid_width_survives_a_very_long_task_name(self, widget):
        widget.set_tasks([(0, task("X" * 400, [slot("08:00", "16:00")]))])
        widget.resize(300, 400)
        assert widget.grid_width >= 1
        widget._time_from_x(50)

    def test_time_from_x_is_clamped_to_the_day(self, widget):
        assert widget._time_from_x(-10_000) == TIME_START
        assert widget._time_from_x(10_000) == TIME_END

    def test_rows_are_allocated_per_task(self, widget):
        widget.set_tasks(
            [
                (0, task("A", [slot("08:00", "12:00", 1, 2)])),
                (1, task("B", [slot("08:00", "12:00", 1, 2)])),
            ]
        )
        assert widget._task_id_to_start_row[0] == 0
        assert widget._task_id_to_start_row[1] == widget._task_id_to_total_rows[0]

    def test_assignments_get_a_hit_test_region(self, widget):
        widget.set_assignments([(0, Assignment(employee_id=0, task_id=0, timespan=span("09:00", "12:00")))])
        assert 0 in widget._assignment_regions

    def test_overlapping_assignments_land_on_different_rows(self, widget):
        widget.set_assignments(
            [
                (0, Assignment(employee_id=0, task_id=0, timespan=span("09:00", "12:00"))),
                (1, Assignment(employee_id=0, task_id=0, timespan=span("10:00", "13:00"))),
            ]
        )
        first, second = widget._assignment_regions[0], widget._assignment_regions[1]
        assert not first.intersects(second)

    def test_assignments_stay_inside_their_task_band(self, widget):
        widget.set_tasks(
            [
                (0, task("A", [slot("08:00", "16:00", 0, 3)])),
                (1, task("B", [slot("08:00", "16:00", 0, 3)])),
            ]
        )
        widget.set_assignments(
            [
                (0, Assignment(employee_id=0, task_id=0, timespan=span("09:00", "12:00"))),
                (1, Assignment(employee_id=0, task_id=0, timespan=span("09:30", "12:30"))),
                (2, Assignment(employee_id=0, task_id=0, timespan=span("10:00", "13:00"))),
            ]
        )

        band_top = widget._task_id_to_start_row[0] * widget.row_height
        band_bottom = band_top + widget._task_id_to_total_rows[0] * widget.row_height

        for region in widget._assignment_regions.values():
            assert region.top() >= band_top
            assert region.bottom() <= band_bottom

    def test_an_empty_widget_has_a_usable_height(self):
        widget = ScheduleWidget()
        assert widget._content_height() > 0

    def test_bar_geometry_is_rebuilt_when_the_widget_resizes(self, widget):
        """The cached rectangles are in pixels. MainWindow no longer refreshes
        on resize, so the widget has to rebuild its own geometry."""
        widget.set_assignments([(0, Assignment(employee_id=0, task_id=0, timespan=span("09:00", "12:00")))])
        widget.show()

        widget.resize(1000, 400)
        widget.repaint()
        wide = widget._assignment_regions[0].right()

        widget.resize(500, 400)
        widget.repaint()
        narrow = widget._assignment_regions[0].right()

        assert narrow < wide


class TestScheduleWidgetSignals:
    @pytest.fixture
    def widget(self) -> ScheduleWidget:
        widget = ScheduleWidget()
        widget.set_employees([(0, employee())])
        widget.set_tasks([(0, task(slots=[slot("08:00", "16:00", 1, 3)]))])
        widget.set_assignments([(0, Assignment(employee_id=0, task_id=0, timespan=span("09:00", "12:00")))])
        widget.resize(1000, 400)
        return widget

    def test_editing_emits_one_signal_carrying_the_id(self, widget, monkeypatch):
        """The edit used to be a delete followed by a create, which lost the
        assignment when the create was rejected."""
        emitted = []
        widget.assignment_edited.connect(lambda id, a: emitted.append((id, a)))
        deleted = []
        widget.assignment_deleted.connect(deleted.append)

        class FakeDialog:
            def __init__(self, **kwargs):
                pass

            def exec(self):
                from PySide6.QtWidgets import QDialog

                return QDialog.DialogCode.Accepted

            def get_employee_id(self):
                return 0

            def get_timespan(self):
                return span("09:00", "13:00")

            def get_note(self):
                return "Notiz"

        monkeypatch.setattr("src.views.schedule_widget.EditAssignmentDialog", FakeDialog)
        widget._open_edit_dialog(0)

        assert deleted == []
        assert len(emitted) == 1
        assignment_id, edited = emitted[0]
        assert assignment_id == 0
        assert edited.timespan == span("09:00", "13:00")
        assert edited.note == "Notiz"

    def test_a_cancelled_edit_emits_nothing(self, widget, monkeypatch):
        emitted = []
        widget.assignment_edited.connect(lambda id, a: emitted.append(id))

        class CancelledDialog:
            def __init__(self, **kwargs):
                pass

            def exec(self):
                from PySide6.QtWidgets import QDialog

                return QDialog.DialogCode.Rejected

        monkeypatch.setattr("src.views.schedule_widget.EditAssignmentDialog", CancelledDialog)
        widget._open_edit_dialog(0)

        assert emitted == []

    def test_geometry_changes_are_announced(self, widget):
        seen = []
        widget.geometry_changed.connect(lambda: seen.append(True))
        widget.set_tasks([(0, task(slots=[slot("08:00", "12:00")]))])
        assert seen


class TestTaskEntryDialogValidation:
    def test_a_task_needs_a_name(self, monkeypatch):
        warned = []
        monkeypatch.setattr(
            "src.views.task_entry_dialog.QMessageBox.warning", lambda *args, **kwargs: warned.append(args)
        )
        dialog = TaskEntryDialog(task=task("Kasse", [slot("08:00", "16:00")]))
        dialog._name_input.setText("   ")

        dialog._on_accept()

        assert warned
        assert dialog.result() != TaskEntryDialog.DialogCode.Accepted

    def test_a_task_needs_at_least_one_slot(self, monkeypatch):
        """A slot-less task crashed the schedule grid on the next drag."""
        warned = []
        monkeypatch.setattr(
            "src.views.task_entry_dialog.QMessageBox.warning", lambda *args, **kwargs: warned.append(args)
        )
        dialog = TaskEntryDialog()
        dialog._name_input.setText("Kasse")

        dialog._on_accept()

        assert warned
        assert dialog.result() != TaskEntryDialog.DialogCode.Accepted

    def test_a_valid_task_is_accepted(self):
        dialog = TaskEntryDialog(task=task("Kasse", [slot("08:00", "16:00")]))
        dialog._on_accept()

        assert dialog.result() == TaskEntryDialog.DialogCode.Accepted
        assert dialog.get_task().name == "Kasse"

    def test_the_name_is_whitespace_normalised(self):
        dialog = TaskEntryDialog(task=task("Kasse", [slot("08:00", "16:00")]))
        dialog._name_input.setText("  Grosse   Kasse  ")
        assert dialog.get_task().name == "Grosse Kasse"

    def test_the_title_says_edit_when_editing(self):
        assert TaskEntryDialog(task=task()).windowTitle() == "Aufgabe bearbeiten"

    def test_the_title_says_new_when_creating(self):
        assert TaskEntryDialog().windowTitle() == "Neue Aufgabe"


class TestEmployeeExportDialogSettings:
    """The remembered selection comes back from QSettings, which stores
    whatever the platform backend happens to hold - so it is treated as
    untrusted input rather than assumed to be a list of ints."""

    @pytest.fixture
    def temp_settings(self, tmp_path, monkeypatch):
        from PySide6.QtCore import QSettings

        from src.views.employee_export_dialog import EmployeeExportDialog

        path = tmp_path / "settings.ini"
        monkeypatch.setattr(
            EmployeeExportDialog,
            "_settings",
            classmethod(lambda cls: QSettings(str(path), QSettings.Format.IniFormat)),
        )
        return path

    @pytest.fixture
    def employees(self):
        return [(0, employee("Anna")), (1, employee("Ben")), (2, employee("Cem"))]

    def _dialog(self, employees):
        from src.views.employee_export_dialog import EmployeeExportDialog

        return EmployeeExportDialog(employees=employees)

    def test_everyone_is_selected_when_nothing_was_saved(self, temp_settings, employees):
        assert self._dialog(employees).selected_employee_ids() == [0, 1, 2]

    def test_a_saved_selection_is_restored(self, temp_settings, employees):
        dialog = self._dialog(employees)
        for employee_id, checkbox in dialog._checkboxes:
            checkbox.setChecked(employee_id == 1)
        dialog.accept()

        assert self._dialog(employees).selected_employee_ids() == [1]

    def test_ids_that_no_longer_exist_fall_back_to_everyone(self, temp_settings, employees):
        dialog = self._dialog(employees)
        for employee_id, checkbox in dialog._checkboxes:
            checkbox.setChecked(employee_id == 2)
        dialog.accept()

        # Cem is gone by the next export, so the saved selection is empty -
        # the dialog must not open with nothing selected and OK disabled.
        assert self._dialog(employees[:2]).selected_employee_ids() == [0, 1]

    def test_a_partially_stale_selection_keeps_what_still_exists(self, temp_settings, employees):
        dialog = self._dialog(employees)
        for employee_id, checkbox in dialog._checkboxes:
            checkbox.setChecked(employee_id in (1, 2))
        dialog.accept()

        assert self._dialog(employees[:2]).selected_employee_ids() == [1]

    @pytest.mark.parametrize("stored", [["nonsense"], ["1", "nope"], [None], "not-a-list", 42])
    def test_unreadable_settings_fall_back_to_everyone(self, temp_settings, employees, stored):
        from PySide6.QtCore import QSettings

        from src.views.employee_export_dialog import EmployeeExportDialog

        settings = QSettings(str(temp_settings), QSettings.Format.IniFormat)
        settings.setValue(EmployeeExportDialog._settings_key, stored)
        settings.sync()

        # Must not raise, and must leave the dialog usable (OK enabled).
        dialog = self._dialog(employees)
        assert dialog.selected_employee_ids()
        assert dialog._ok_button.isEnabled()

    def test_the_ok_button_needs_a_selection(self, temp_settings, employees):
        dialog = self._dialog(employees)
        assert dialog._ok_button.isEnabled()

        dialog._set_all(False)
        assert not dialog._ok_button.isEnabled()

        dialog._set_all(True)
        assert dialog._ok_button.isEnabled()


class TestTimeHeaderFollowsTheGrid:
    """The ruler above the grid mirrors the schedule's horizontal geometry."""

    @staticmethod
    def _spy_header_class():
        from src.views.time_header_widget import TimeHeaderWidget

        class SpyHeader(TimeHeaderWidget):
            # TimeHeaderWidget connects self.update in __init__, and a bound
            # method resolves through type(self) - so overriding here is what
            # the signal actually calls.
            def update(self, *args, **kwargs):
                self.repaints = getattr(self, "repaints", 0) + 1
                super().update(*args, **kwargs)

        return SpyHeader

    def _pair(self):
        schedule = ScheduleWidget()
        schedule.set_tasks([(0, task("Kasse", [slot("08:00", "16:00")]))])
        header = self._spy_header_class()(schedule)
        schedule.show()
        header.show()
        return schedule, header

    def test_the_header_repaints_when_the_schedule_data_changes(self):
        schedule, header = self._pair()
        before = getattr(header, "repaints", 0)

        schedule.set_tasks([(0, task("Anders", [slot("09:00", "12:00")]))])

        assert getattr(header, "repaints", 0) > before

    def test_the_header_repaints_when_the_schedule_resizes(self):
        schedule, header = self._pair()
        schedule.resize(900, 300)
        before = getattr(header, "repaints", 0)

        schedule.resize(500, 300)

        assert getattr(header, "repaints", 0) > before

    def test_discarding_the_header_does_not_raise(self):
        """It used to keep filtering the schedule's events after teardown."""
        import gc

        schedule, header = self._pair()
        del header
        gc.collect()

        schedule.resize(640, 300)
        schedule.set_tasks([(0, task("Noch anders", [slot("10:00", "11:00")]))])
