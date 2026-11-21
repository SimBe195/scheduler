"""Making the "who am I assigning for?" mode visible.

Selecting an employee is a mode that spans every day and survives collapsing
the employee list, so it has to be visible next to the grid, and attempting to
assign without it has to say so.
"""

from typing import Any

import pytest
from PySide6.QtCore import Qt, QTime
from PySide6.QtWidgets import QDialog

from src.schedule_model import ScheduleModel
from src.timespan import Time, Timespan
from src.types import Weekday
from src.views.day_selection_panel import DaySelectionPanel
from src.views.edit_assignment_dialog import EditAssignmentDialog
from src.views.employee_indicator import NO_SELECTION_TEXT, EmployeeIndicator, employee_badge_text
from src.views.employee_panel import EmployeePanel
from src.views.main_window import MainWindow
from src.views.qt_adapters import from_qtime
from src.views.schedule_widget import ScheduleWidget

from .conftest import assignment, employee, slot, span, task


class TestEmployeeIndicator:
    def test_it_says_when_nothing_is_selected(self):
        indicator = EmployeeIndicator()
        indicator.show()

        assert indicator.employee_text() == NO_SELECTION_TEXT
        assert indicator.has_selection() is False

    def test_it_names_the_selected_employee(self):
        indicator = EmployeeIndicator()
        indicator.show()
        indicator.set_employee(employee("Anna"))

        assert indicator.employee_text() == "Anna"
        assert indicator.has_selection() is True

    def test_it_shows_the_employee_colour(self):
        indicator = EmployeeIndicator()
        indicator.show()
        indicator.set_employee(employee("Anna", color="#123456"))

        assert "#123456" in indicator._chip.styleSheet()

    def test_the_name_sits_in_a_coloured_box(self):
        """Same rounded colour block as the employee list on the left."""
        indicator = EmployeeIndicator()
        indicator.show()
        indicator.set_employee(employee("Anna", color="#003366"))

        style = indicator._chip.styleSheet()
        assert "background-color: #003366" in style
        assert "border-radius" in style
        assert "bold" in style

    def test_the_box_text_stays_legible(self):
        indicator = EmployeeIndicator()
        light, dark = EmployeeIndicator(), indicator
        light.set_employee(employee("Hell", color="#ffffaa"))
        dark.set_employee(employee("Dunkel", color="#003366"))

        assert "color: #000000" in light._chip.styleSheet()
        assert "color: #ffffff" in dark._chip.styleSheet()

    def test_the_empty_state_is_still_a_box(self):
        """So the row does not jump around when a selection appears."""
        indicator = EmployeeIndicator()
        indicator.show()

        assert "border-radius" in indicator._chip.styleSheet()
        assert "dashed" in indicator._chip.styleSheet()

    def test_it_goes_back_to_the_empty_state(self):
        indicator = EmployeeIndicator()
        indicator.show()
        indicator.set_employee(employee("Anna"))
        indicator.set_employee(None)

        assert indicator.employee_text() == NO_SELECTION_TEXT
        assert indicator.has_selection() is False

    def test_it_explains_itself(self):
        indicator = EmployeeIndicator()
        assert indicator.toolTip()


class TestIndicatorFollowsTheSelection:
    @pytest.fixture
    def panel(self) -> DaySelectionPanel:
        panel = DaySelectionPanel()
        panel.set_employees([(0, employee("Anna")), (1, employee("Ben"))])
        panel.show()
        return panel

    def test_it_starts_empty(self, panel):
        assert panel._employee_indicator.employee_text() == NO_SELECTION_TEXT

    def test_it_follows_a_selection(self, panel):
        panel.set_current_employee(1)
        assert panel._employee_indicator.employee_text() == "Ben"

    def test_it_clears_when_the_selection_is_dropped(self, panel):
        panel.set_current_employee(1)
        panel.set_current_employee(-1)

        assert panel._employee_indicator.employee_text() == NO_SELECTION_TEXT

    def test_it_survives_the_employee_list_changing(self, panel):
        panel.set_current_employee(1)
        panel.set_employees([(0, employee("Anna")), (1, employee("Benjamin"))])

        assert panel._employee_indicator.employee_text() == "Benjamin"

    def test_one_indicator_covers_every_day(self, panel):
        """The mode is global, so it is shown once rather than per tab."""
        panel.set_current_employee(0)
        for weekday in Weekday:
            assert panel._schedule_views[weekday]._current_employee_id == 0


class TestCollapsedRailBadge:
    @pytest.fixture
    def panel(self) -> EmployeePanel:
        panel = EmployeePanel()
        panel.set_employees([(0, employee("Anna", color="#123456"), 60), (1, employee("Ben"), 60)])
        panel.show()
        return panel

    def test_the_badge_is_empty_without_a_selection(self, panel):
        assert panel._rail_badge.text() == "–"
        assert panel._rail_badge.styleSheet() == ""

    def test_the_badge_shows_the_first_two_letters(self, panel):
        panel._employee_list.setCurrentRow(0)
        assert panel._rail_badge.text() == "An"

    def test_the_badge_shows_the_employee_colour(self, panel):
        panel._employee_list.setCurrentRow(0)
        assert "#123456" in panel._rail_badge.styleSheet()

    def test_the_badge_carries_the_full_name(self, panel):
        panel._employee_list.setCurrentRow(1)
        assert panel._rail_badge.toolTip() == "Ben"

    def test_the_badge_is_visible_while_collapsed(self, panel):
        panel._employee_list.setCurrentRow(0)
        panel.set_collapsed(True)

        assert panel._rail_badge.isVisible()
        assert panel._rail_badge.text() == "An"

    def test_the_badge_follows_a_changed_selection(self, panel):
        panel._employee_list.setCurrentRow(0)
        panel._employee_list.setCurrentRow(1)

        assert panel._rail_badge.text() == "Be"

    @pytest.mark.parametrize("name,expected", [("Anna", "An"), ("Al", "Al"), ("T", "T"), ("  Ute", "Ut")])
    def test_badge_text_rules(self, name, expected):
        assert employee_badge_text(employee(name)) == expected


class TestAssigningWithoutASelection:
    @pytest.fixture
    def widget(self) -> ScheduleWidget:
        widget = ScheduleWidget()
        widget.set_employees([(0, employee("Anna"))])
        widget.set_tasks([(0, task("Kasse", [slot("08:00", "16:00", 0, 3)]))])
        widget.show()
        widget.resize(1000, 400)
        return widget

    def _drag_on_empty_grid(self, widget: ScheduleWidget) -> None:
        from PySide6.QtCore import QPoint, QPointF
        from PySide6.QtGui import QMouseEvent

        def event(kind, pos):
            return QMouseEvent(
                kind,
                QPointF(pos),
                QPointF(pos),
                Qt.MouseButton.LeftButton,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
            )

        y = widget.row_height // 2
        start = QPoint(widget.row_label_width + 200, y)
        end = QPoint(widget.row_label_width + 400, y)
        widget.mousePressEvent(event(QMouseEvent.Type.MouseButtonPress, start))
        widget.mouseMoveEvent(event(QMouseEvent.Type.MouseMove, end))
        widget.mouseReleaseEvent(event(QMouseEvent.Type.MouseButtonRelease, end))

    def test_a_drag_with_nobody_selected_asks_for_one(self, widget):
        asked, created = [], []
        widget.employee_required.connect(lambda: asked.append(True))
        widget.assignment_created.connect(created.append)

        self._drag_on_empty_grid(widget)

        assert asked == [True]
        assert created == []

    def test_a_drag_with_a_selection_still_creates(self, widget):
        asked, created = [], []
        widget.employee_required.connect(lambda: asked.append(True))
        widget.assignment_created.connect(created.append)
        widget.set_current_employee_id(0)

        self._drag_on_empty_grid(widget)

        assert asked == []
        assert len(created) == 1

    def test_no_ghost_is_painted_without_a_selection(self, widget):
        """Nothing should look like it is being created."""
        from PySide6.QtCore import QPoint, QPointF
        from PySide6.QtGui import QMouseEvent

        def event(kind, pos):
            return QMouseEvent(
                kind,
                QPointF(pos),
                QPointF(pos),
                Qt.MouseButton.LeftButton,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
            )

        before = widget.grab().toImage()
        y = widget.row_height // 2
        widget.mousePressEvent(event(QMouseEvent.Type.MouseButtonPress, QPoint(widget.row_label_width + 200, y)))
        widget.mouseMoveEvent(event(QMouseEvent.Type.MouseMove, QPoint(widget.row_label_width + 400, y)))
        widget.repaint()
        ghost = widget._drag.ghost_rect
        assert ghost is not None
        point = ghost.center().toPoint()
        after = widget.grab().toImage()
        assert after.pixelColor(point) == before.pixelColor(point)

    def test_the_hover_cursor_stays_neutral_without_a_selection(self, widget):
        from PySide6.QtCore import QPoint

        y = widget.row_height // 2
        assert widget._cursor_for_hover(QPoint(widget.row_label_width + 200, y)) is None


class TestAssignmentDialogEmployeeChoice:
    def _dialog(self, employee_id=None) -> EditAssignmentDialog:
        return EditAssignmentDialog(
            employees=[(0, employee("Anna")), (1, employee("Ben"))],
            task_name="Kasse",
            slot=Timespan(Time.of(8), Time.of(16)),
            start=Time.of(9),
            end=Time.of(12),
            employee_id=employee_id,
        )

    def test_it_lists_every_employee(self):
        dialog = self._dialog()
        assert [dialog._employee_input.itemText(i) for i in range(dialog._employee_input.count())] == ["Anna", "Ben"]

    def test_it_preselects_the_given_employee(self):
        dialog = self._dialog(employee_id=1)
        assert dialog.get_employee_id() == 1

    def test_without_a_preselection_it_falls_back_to_the_first(self):
        """Opened with nobody selected, it still offers a usable choice."""
        assert self._dialog().get_employee_id() == 0

    def test_the_choice_can_be_changed(self):
        dialog = self._dialog(employee_id=0)
        dialog._employee_input.setCurrentIndex(1)

        assert dialog.get_employee_id() == 1

    def test_an_empty_list_yields_no_employee(self):
        dialog = EditAssignmentDialog(
            employees=[],
            task_name="Kasse",
            slot=Timespan(Time.of(8), Time.of(16)),
            start=Time.of(9),
            end=Time.of(12),
        )
        assert dialog.get_employee_id() is None

    def test_it_refuses_to_accept_without_an_employee(self, monkeypatch):
        warned = []
        monkeypatch.setattr("src.views.edit_assignment_dialog.QMessageBox.warning", lambda *a, **k: warned.append(a))
        dialog = EditAssignmentDialog(
            employees=[],
            task_name="Kasse",
            slot=Timespan(Time.of(8), Time.of(16)),
            start=Time.of(9),
            end=Time.of(12),
        )
        dialog._on_accept()

        assert warned
        assert dialog.result() != QDialog.DialogCode.Accepted


class TestZuteilenStaysAvailable:
    def test_the_create_dialog_opens_without_a_selection(self, monkeypatch):
        """Item 4: the menu entry no longer depends on the left-hand panel."""
        widget = ScheduleWidget()
        widget.set_employees([(0, employee("Anna")), (1, employee("Ben"))])
        widget.set_tasks([(0, task("Kasse", [slot("08:00", "16:00", 0, 3)]))])
        widget.show()
        widget.resize(1000, 400)

        created = []
        widget.assignment_created.connect(created.append)

        seen: dict = {}

        class FakeDialog:
            def __init__(self, **kwargs):
                seen.update(kwargs)

            def exec(self):
                return QDialog.DialogCode.Accepted

            def get_employee_id(self):
                return 1

            def get_timespan(self):
                return span("09:00", "12:00")

            def get_note(self):
                return ""

        monkeypatch.setattr("src.views.schedule_widget.EditAssignmentDialog", FakeDialog)
        widget._open_create_dialog(0, slot("08:00", "16:00"))

        assert len(created) == 1
        assert created[0].employee_id == 1
        assert seen["employee_id"] is None

    def test_with_no_employees_at_all_it_asks_for_one(self):
        widget = ScheduleWidget()
        widget.set_tasks([(0, task("Kasse", [slot("08:00", "16:00", 0, 3)]))])
        asked = []
        widget.employee_required.connect(lambda: asked.append(True))

        widget._open_create_dialog(0, slot("08:00", "16:00"))

        assert asked == [True]

    def test_editing_can_reassign_to_another_employee(self, monkeypatch):
        widget = ScheduleWidget()
        widget.set_employees([(0, employee("Anna")), (1, employee("Ben"))])
        widget.set_tasks([(0, task("Kasse", [slot("08:00", "16:00", 0, 3)]))])
        widget.set_assignments([(0, assignment(0, 0, "09:00", "12:00"))])
        widget.show()
        widget.resize(1000, 400)

        edits = []
        widget.assignment_edited.connect(lambda i, a: edits.append(a))

        class FakeDialog:
            def __init__(self, **kwargs):
                pass

            def exec(self):
                return QDialog.DialogCode.Accepted

            def get_employee_id(self):
                return 1

            def get_timespan(self):
                return span("09:00", "12:00")

            def get_note(self):
                return ""

        monkeypatch.setattr("src.views.schedule_widget.EditAssignmentDialog", FakeDialog)
        widget._open_edit_dialog(0)

        assert edits[0].employee_id == 1


class TestMainWindowReportsTheMissingSelection:
    def test_the_window_warns(self, monkeypatch):
        model = ScheduleModel()
        model.add_employee(employee("Anna"))
        model.add_task(Weekday.MONDAY, task("Kasse", [slot("08:00", "16:00", 0, 3)]))
        window = MainWindow(schedule_model=model)

        warned = []
        monkeypatch.setattr("src.views.main_window.QMessageBox.warning", lambda *a, **k: warned.append(a))

        window._day_selection_panel._schedule_views[Weekday.MONDAY].employee_required.emit()

        assert warned
        assert "Mitarbeiter" in warned[0][1]


class TestDialogKeepsYourWorkOnRefusal:
    """A refused assignment must not close the dialog and discard the entry."""

    def _dialog(self, error: str | None, note: str = "Notiz") -> EditAssignmentDialog:
        return EditAssignmentDialog(
            employees=[(0, employee("Anna")), (1, employee("Ben"))],
            task_name="Kasse",
            slot=Timespan(Time.of(8), Time.of(16)),
            start=Time.of(9),
            end=Time.of(12),
            employee_id=1,
            note=note,
            assignment_error=lambda employee_id, timespan: error,
        )

    def test_a_refused_assignment_does_not_accept(self, monkeypatch):
        warned = []
        monkeypatch.setattr("src.views.edit_assignment_dialog.QMessageBox.warning", lambda *a, **k: warned.append(a))

        dialog = self._dialog("Mitarbeiter ist bereits verplant")
        dialog._on_accept()

        assert dialog.result() != QDialog.DialogCode.Accepted
        assert warned

    def test_the_reason_is_shown(self, monkeypatch):
        warned = []
        monkeypatch.setattr("src.views.edit_assignment_dialog.QMessageBox.warning", lambda *a, **k: warned.append(a))

        self._dialog("Mitarbeiter ist bereits verplant")._on_accept()

        assert "bereits verplant" in warned[0][2]

    def test_the_entered_values_survive(self, monkeypatch):
        monkeypatch.setattr("src.views.edit_assignment_dialog.QMessageBox.warning", lambda *a, **k: None)

        dialog = self._dialog("nicht möglich", note="Wichtige Notiz")
        dialog._start_edit.setTime(QTime(10, 0))
        dialog._on_accept()

        assert dialog.get_note() == "Wichtige Notiz"
        assert dialog.get_timespan() == Timespan(Time.of(10), Time.of(12))
        assert dialog.get_employee_id() == 1

    def test_it_can_be_corrected_and_then_accepted(self, monkeypatch):
        """The point of staying open: fix the times and try again."""
        monkeypatch.setattr("src.views.edit_assignment_dialog.QMessageBox.warning", lambda *a, **k: None)

        errors = ["belegt", None]
        dialog = EditAssignmentDialog(
            employees=[(0, employee("Anna"))],
            task_name="Kasse",
            slot=Timespan(Time.of(8), Time.of(16)),
            start=Time.of(9),
            end=Time.of(12),
            assignment_error=lambda employee_id, timespan: errors.pop(0),
        )

        dialog._on_accept()
        assert dialog.result() != QDialog.DialogCode.Accepted

        dialog._on_accept()
        assert dialog.result() == QDialog.DialogCode.Accepted

    def test_an_accepted_assignment_closes(self):
        dialog = self._dialog(None)
        dialog._on_accept()

        assert dialog.result() == QDialog.DialogCode.Accepted

    def test_without_a_validator_it_still_works(self):
        dialog = EditAssignmentDialog(
            employees=[(0, employee("Anna"))],
            task_name="Kasse",
            slot=Timespan(Time.of(8), Time.of(16)),
            start=Time.of(9),
            end=Time.of(12),
        )
        dialog._on_accept()

        assert dialog.result() == QDialog.DialogCode.Accepted

    def test_the_grid_hands_the_dialog_a_validator(self):
        widget = ScheduleWidget()
        widget.set_employees([(0, employee("Anna"))])
        widget.set_tasks([(0, task("Kasse", [slot("08:00", "16:00", 0, 3)]))])
        widget.set_placement_validator(lambda assignment_id, a: f"nein:{assignment_id}")

        validate = widget._dialog_validator(task_id=0, assignment_id=7)
        assert validate is not None
        assert validate(0, span("09:00", "10:00")) == "nein:7"

    def test_a_creating_dialog_validates_as_a_new_assignment(self):
        """assignment_id None, so it conflicts with everything including the
        bar the menu was opened over."""
        widget = ScheduleWidget()
        widget.set_employees([(0, employee("Anna"))])
        widget.set_tasks([(0, task("Kasse", [slot("08:00", "16:00", 0, 3)]))])
        seen = []
        widget.set_placement_validator(lambda assignment_id, a: seen.append(assignment_id))

        validate = widget._dialog_validator(task_id=0, assignment_id=None)
        assert validate is not None
        validate(0, span("09:00", "10:00"))

        assert seen == [None]

    def test_no_validator_means_no_dialog_check(self):
        widget = ScheduleWidget()
        assert widget._dialog_validator(task_id=0, assignment_id=None) is None


class TestDropdownColours:
    def _dialog(self) -> EditAssignmentDialog:
        return EditAssignmentDialog(
            employees=[(0, employee("Anna", color="#ff5500")), (1, employee("Ben", color="#55ffff"))],
            task_name="Kasse",
            slot=Timespan(Time.of(8), Time.of(16)),
            start=Time.of(9),
            end=Time.of(12),
        )

    def test_each_entry_carries_its_employee_colour(self):
        dialog = self._dialog()  # keep the dialog alive, not just its combo
        combo = dialog._employee_input

        assert combo.itemData(0, Qt.ItemDataRole.BackgroundRole).color().name() == "#ff5500"
        assert combo.itemData(1, Qt.ItemDataRole.BackgroundRole).color().name() == "#55ffff"

    def test_the_text_colour_stays_legible(self):
        dialog = self._dialog()
        combo = dialog._employee_input

        assert combo.itemData(0, Qt.ItemDataRole.ForegroundRole).color().name() == "#ffffff"
        assert combo.itemData(1, Qt.ItemDataRole.ForegroundRole).color().name() == "#000000"

    def test_the_combo_itself_carries_no_stylesheet(self):
        """Any stylesheet on a QComboBox makes its popup paint every row in the
        stylesheet's own `color`, overriding the per-item ForegroundRole - so
        white text landed on light backgrounds."""
        assert self._dialog()._employee_input.styleSheet() == ""

    def test_the_swatch_shows_the_selected_colour(self):
        dialog = self._dialog()
        assert "#ff5500" in dialog._employee_swatch.styleSheet()

    def test_the_swatch_follows_a_change(self):
        dialog = self._dialog()
        dialog._employee_input.setCurrentIndex(1)

        assert "#55ffff" in dialog._employee_swatch.styleSheet()

    def test_an_empty_list_has_no_swatch(self):
        dialog = EditAssignmentDialog(
            employees=[],
            task_name="Kasse",
            slot=Timespan(Time.of(8), Time.of(16)),
            start=Time.of(9),
            end=Time.of(12),
        )
        dialog.show()
        assert not dialog._employee_swatch.isVisible()

    def test_a_dark_and_a_light_employee_get_opposite_text(self):
        dialog = self._dialog()
        combo = dialog._employee_input

        light = combo.itemData(1, Qt.ItemDataRole.ForegroundRole).color().name()
        dark = combo.itemData(0, Qt.ItemDataRole.ForegroundRole).color().name()

        assert light != dark
        assert (light, dark) == ("#000000", "#ffffff")


class TestTimeArrowsStepMinutes:
    def _widget(self):
        from src.views.time_edit_widget import TimeEditWidget

        widget = TimeEditWidget()
        widget.setMinimumTime(QTime(7, 30))
        widget.setMaximumTime(QTime(17, 0))
        widget.setTime(QTime(9, 0))
        return widget

    @pytest.mark.parametrize("section", ["HourSection", "MinuteSection"])
    def test_up_steps_five_minutes_whichever_section_is_focused(self, section):
        from PySide6.QtWidgets import QDateTimeEdit

        widget = self._widget()
        widget.setCurrentSection(getattr(QDateTimeEdit.Section, section))
        widget.stepBy(1)

        assert widget.time() == QTime(9, 5)

    @pytest.mark.parametrize("section", ["HourSection", "MinuteSection"])
    def test_down_steps_five_minutes_whichever_section_is_focused(self, section):
        from PySide6.QtWidgets import QDateTimeEdit

        widget = self._widget()
        widget.setCurrentSection(getattr(QDateTimeEdit.Section, section))
        widget.stepBy(-1)

        assert widget.time() == QTime(8, 55)

    def test_the_hours_are_never_stepped_directly(self):
        from PySide6.QtWidgets import QDateTimeEdit

        widget = self._widget()
        widget.setCurrentSection(QDateTimeEdit.Section.HourSection)
        for _ in range(12):
            widget.stepBy(1)

        assert widget.time() == QTime(10, 0)  # 12 * 5 minutes, not 12 hours

    def test_stepping_moves_the_cursor_to_the_minutes(self):
        from PySide6.QtWidgets import QDateTimeEdit

        widget = self._widget()
        widget.setCurrentSection(QDateTimeEdit.Section.HourSection)
        widget.stepBy(1)

        assert widget.currentSection() == QDateTimeEdit.Section.MinuteSection

    def test_it_stays_inside_the_slot(self):
        widget = self._widget()
        widget.setTime(QTime(17, 0))
        widget.stepBy(1)
        assert widget.time() == QTime(17, 0)

        widget.setTime(QTime(7, 30))
        widget.stepBy(-1)
        assert widget.time() == QTime(7, 30)

    def test_crossing_an_hour_boundary_works(self):
        widget = self._widget()
        widget.setTime(QTime(9, 55))
        widget.stepBy(1)

        assert widget.time() == QTime(10, 0)


def validation_state(widget, text: str) -> str:
    """QTimeEdit.validate returns a tuple; its stub only promises `object`."""
    result: Any = widget.validate(text, len(text))
    return result[0].name


class TestTimeFieldsAreNotRangeTrapped:
    """A QTimeEdit applies its min/max to every intermediate state - each
    keystroke and each section step - so constraining the fields to the slot
    made values inside the slot unreachable.

    With a slot of 11:50-12:45, getting from 12:45 to 11:50 needs either 11:45
    or 12:50 on the way, and a constrained field rejects both.
    """

    SLOT = Timespan(Time.of(11, 50), Time.of(12, 45))

    def _dialog(self, error=None) -> EditAssignmentDialog:
        return EditAssignmentDialog(
            employees=[(0, employee("Anna"))],
            task_name="Kasse",
            slot=self.SLOT,
            start=Time.of(11, 50),
            end=Time.of(12, 45),
            assignment_error=error,
        )

    def _flags(self, widget):
        from PySide6.QtWidgets import QAbstractSpinBox

        enabled = widget.stepEnabled()
        return (
            bool(enabled & QAbstractSpinBox.StepEnabledFlag.StepUpEnabled),
            bool(enabled & QAbstractSpinBox.StepEnabledFlag.StepDownEnabled),
        )

    def test_the_fields_are_not_limited_to_the_slot(self):
        dialog = self._dialog()
        assert from_qtime(dialog._start_edit.minimumTime()) < self.SLOT.start
        assert from_qtime(dialog._end_edit.maximumTime()) > self.SLOT.end

    @pytest.mark.parametrize("section", ["HourSection", "MinuteSection"])
    def test_both_arrows_work_from_the_start(self, section):
        from PySide6.QtWidgets import QDateTimeEdit

        dialog = self._dialog()
        dialog._start_edit.setCurrentSection(getattr(QDateTimeEdit.Section, section))

        assert self._flags(dialog._start_edit) == (True, True)

    def test_stepping_down_over_an_hour_boundary_stays_possible(self):
        dialog = self._dialog()
        dialog._start_edit.setTime(QTime(12, 0))

        assert self._flags(dialog._start_edit)[1] is True

        dialog._start_edit.stepBy(-1)
        assert dialog._start_edit.time() == QTime(11, 55)

    @pytest.mark.parametrize("typed", ["11:45", "12:50", "11:50", "07:00", "16:30"])
    def test_intermediate_values_can_be_typed(self, typed):
        dialog = self._dialog()
        assert validation_state(dialog._start_edit, typed) == "Acceptable"

    def test_a_time_outside_the_slot_is_refused_on_ok(self, monkeypatch):
        """Free input, but the slot is still enforced - just later, with a
        message, instead of by making it untypable."""
        warned = []
        monkeypatch.setattr("src.views.edit_assignment_dialog.QMessageBox.warning", lambda *a, **k: warned.append(a))

        def error(employee_id, timespan):
            inside = self.SLOT.start <= timespan.start and timespan.end <= self.SLOT.end
            return None if inside else "passt in keinen Slot"

        dialog = self._dialog(error)
        dialog._start_edit.setTime(QTime(11, 0))
        dialog._on_accept()

        assert dialog.result() != QDialog.DialogCode.Accepted
        assert warned

    def test_a_time_inside_the_slot_is_accepted(self):
        def error(employee_id, timespan):
            inside = self.SLOT.start <= timespan.start and timespan.end <= self.SLOT.end
            return None if inside else "passt in keinen Slot"

        dialog = self._dialog(error)
        dialog._start_edit.setTime(QTime(12, 0))
        dialog._on_accept()

        assert dialog.result() == QDialog.DialogCode.Accepted

    def test_the_arrows_still_respect_an_explicit_range(self):
        """Unconstrained by default, but stepEnabled honours a range when one
        is set - it just judges the whole time, not the focused section."""
        dialog = self._dialog()  # keep the dialog alive, not just its field
        widget = dialog._start_edit
        widget.setMinimumTime(QTime(9, 0))
        widget.setMaximumTime(QTime(10, 0))

        widget.setTime(QTime(9, 0))
        assert self._flags(widget) == (True, False)

        widget.setTime(QTime(10, 0))
        assert self._flags(widget) == (False, True)

        widget.setTime(QTime(9, 30))
        assert self._flags(widget) == (True, True)


class TestTimeslotDialogIsNotRangeTrapped:
    def _dialog(self):
        from src.views.new_timeslot_dialog import NewTimeslotDialog

        return NewTimeslotDialog()

    def test_the_fields_are_not_limited_to_the_day_window(self):
        from src.views.schedule_layout import TIME_END, TIME_START

        dialog = self._dialog()
        assert from_qtime(dialog._start_time_input.minimumTime()) < TIME_START
        assert from_qtime(dialog._end_time_input.maximumTime()) > TIME_END

    def test_the_window_edges_can_be_typed(self):
        dialog = self._dialog()
        assert validation_state(dialog._start_time_input, "07:30") == "Acceptable"

    def test_a_slot_outside_the_window_is_refused(self, monkeypatch):
        warned = []
        monkeypatch.setattr("src.views.new_timeslot_dialog.QMessageBox.warning", lambda *a, **k: warned.append(a))

        dialog = self._dialog()
        dialog._start_time_input.setTime(QTime(6, 0))
        dialog._end_time_input.setTime(QTime(9, 0))
        dialog._on_accept()

        assert dialog.result() != QDialog.DialogCode.Accepted
        assert "Tagesfenster" in warned[0][1]

    def test_a_slot_inside_the_window_is_accepted(self):
        dialog = self._dialog()
        dialog._start_time_input.setTime(QTime(9, 0))
        dialog._end_time_input.setTime(QTime(12, 0))
        dialog._on_accept()

        assert dialog.result() == QDialog.DialogCode.Accepted


class TestIndicatorChipSizing:
    def test_a_short_name_still_gets_a_substantial_box(self):
        """Names here are often two letters; the box should not shrink to a tag."""
        from PySide6.QtWidgets import QApplication

        indicator = EmployeeIndicator()
        indicator.show()
        indicator.set_employee(employee("Le"))
        QApplication.processEvents()

        assert indicator._chip.width() > 100

    def test_a_long_name_widens_the_box(self):
        from PySide6.QtWidgets import QApplication

        indicator = EmployeeIndicator()
        indicator.show()
        indicator.set_employee(employee("Le"))
        QApplication.processEvents()
        short = indicator._chip.width()

        indicator.set_employee(employee("Maximiliane Schusterbauer"))
        QApplication.processEvents()
        assert indicator._chip.width() > short

    def test_the_name_is_centred(self):
        indicator = EmployeeIndicator()
        assert indicator._chip.alignment() & Qt.AlignmentFlag.AlignHCenter
