"""Employee visibility in the schedule is a view choice across all days."""

from PySide6.QtWidgets import QApplication

from src.types import Weekday
from src.views.day_selection_panel import DaySelectionPanel

from .conftest import assignment, employee, slot, task


def _panel() -> DaySelectionPanel:
    panel = DaySelectionPanel()
    panel.set_employees([(0, employee("Anna")), (1, employee("Ben"))])
    for day in (Weekday.MONDAY, Weekday.TUESDAY):
        panel.set_tasks(day, [(0, task("Kasse", [slot("08:00", "16:00", 0, 4)]))])
        panel.set_assignments(
            day,
            [(0, assignment(0, 0, "09:00", "12:00")), (1, assignment(1, 0, "09:00", "12:00"))],
        )
    return panel


def _employee_actions(panel: DaySelectionPanel):
    return {action.text(): action for action in panel._employee_filter_menu.actions() if action.isCheckable()}


def test_filter_sits_beside_the_assignment_indicator():
    panel = _panel()
    panel.show()
    QApplication.processEvents()

    indicator = panel._employee_indicator
    button = panel._employee_filter_button
    assert button.x() >= indicator.x() + indicator.width() + 20
    assert button.y() < indicator.y() + indicator.height()
    reset = panel._reset_employee_filter_button
    assert panel.width() - (reset.x() + reset.width()) <= 20


def test_filter_hides_bars_and_compacts_rows_on_every_day():
    panel = _panel()
    monday = panel._schedule_views[Weekday.MONDAY]
    tuesday = panel._schedule_views[Weekday.TUESDAY]
    assert monday._layout.bands[0].total_rows == 3

    _employee_actions(panel)["Ben"].trigger()

    for view in (monday, tuesday):
        assert set(view._layout.assignment_regions) == {0}
        assert view._layout.bands[0].total_rows == 2
        assert set(view._assignments) == {0, 1}
        assert view._layout.assignment_at(view._layout.assignment_regions[0].center().toPoint()) == 0
    assert panel._employee_filter_button.text() == "Mitarbeiter (1/2)"

    panel.clear_employee_filter()
    assert set(monday._layout.assignment_regions) == {0, 1}
    assert monday._layout.bands[0].total_rows == 3
    assert all(action.isChecked() for action in _employee_actions(panel).values())


def test_alle_keine_and_new_employees_follow_warning_filter_pattern():
    panel = _panel()
    menu = panel._employee_filter_menu

    next(action for action in menu.actions() if action.text() == "Keine").trigger()
    assert panel._schedule_views[Weekday.MONDAY]._layout.assignment_regions == {}
    assert panel._employee_filter_button.text() == "Mitarbeiter (0/2)"
    assert panel._reset_employee_filter_button.isEnabled()

    panel.set_employees([(0, employee("Anna")), (1, employee("Ben")), (2, employee("Clara"))])
    assert _employee_actions(panel)["Clara"].isChecked()
    assert panel._employee_filter_button.text() == "Mitarbeiter (1/3)"

    next(action for action in menu.actions() if action.text() == "Alle").trigger()
    assert set(panel._schedule_views[Weekday.MONDAY]._layout.assignment_regions) == {0, 1}
    assert not panel._reset_employee_filter_button.isEnabled()


def test_removing_an_employee_drops_its_filter_entry():
    panel = _panel()
    _employee_actions(panel)["Ben"].trigger()

    panel.set_employees([(0, employee("Anna"))])

    assert panel._hidden_employee_ids == set()
    assert set(_employee_actions(panel)) == {"Anna"}
