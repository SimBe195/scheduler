"""Filtering tasks affects only the active weekday's schedule view."""

from PySide6.QtCore import QPoint

from src.types import Weekday
from src.views.day_selection_panel import DaySelectionPanel
from src.views.schedule_widget import ScheduleWidget

from .conftest import assignment, employee, slot, task


def _panel() -> DaySelectionPanel:
    panel = DaySelectionPanel()
    panel.set_employees([(0, employee("Anna"))])
    panel.set_tasks(
        Weekday.MONDAY,
        [(0, task("Kasse", [slot("08:00", "16:00")])), (1, task("Lager", [slot("08:00", "16:00")]))],
    )
    panel.set_assignments(
        Weekday.MONDAY,
        [(0, assignment(0, 0, "09:00", "12:00")), (1, assignment(0, 1, "12:00", "15:00"))],
    )
    panel.set_tasks(
        Weekday.TUESDAY,
        [(0, task("Empfang", [slot("08:00", "16:00")])), (1, task("Büro", [slot("08:00", "16:00")]))],
    )
    return panel


def _actions(panel: DaySelectionPanel):
    return {action.text(): action for action in panel._task_filter_menu.actions() if action.isCheckable()}


def test_hiding_a_task_removes_its_rows_and_bars_but_keeps_schedule_data():
    panel = _panel()
    view = panel._schedule_views[Weekday.MONDAY]

    _actions(panel)["Kasse"].trigger()

    assert view._layout.row_task_ids == [1, 1]
    assert set(view._layout.assignment_regions) == {1}
    assert set(view._tasks) == {0, 1}
    assert set(view._assignments) == {0, 1}
    assert view._task_order == [0, 1]
    assert view._task_at_label_point(QPoint(5, view.row_height // 2)) == 1
    assert view._task_toggle_buttons[0].isHidden()
    assert panel._task_filter_button.text() == "Aufgaben (1/2)"

    next(action for action in panel._task_filter_menu.actions() if action.text() == "Alle").trigger()
    assert view._layout.row_task_ids[0] == 0
    assert set(view._layout.assignment_regions) == {0, 1}

    next(action for action in panel._task_filter_menu.actions() if action.text() == "Keine").trigger()
    assert view._layout.row_task_ids == []
    assert view._layout.assignment_regions == {}
    assert panel._task_filter_button.text() == "Aufgaben (0/2)"


def test_each_weekday_has_its_own_task_choices_and_reset():
    panel = _panel()
    _actions(panel)["Kasse"].trigger()

    panel.show_day(Weekday.TUESDAY)
    assert set(_actions(panel)) == {"Empfang", "Büro"}
    assert all(action.isChecked() for action in _actions(panel).values())
    _actions(panel)["Büro"].trigger()

    panel.show_day(Weekday.MONDAY)
    assert not _actions(panel)["Kasse"].isChecked()
    assert panel._reset_employee_filter_button.isEnabled()
    panel._reset_employee_filter_button.click()
    assert all(action.isChecked() for action in _actions(panel).values())

    panel.show_day(Weekday.TUESDAY)
    assert not _actions(panel)["Büro"].isChecked()


def test_new_tasks_are_visible_and_removed_tasks_leave_the_filter():
    panel = _panel()
    _actions(panel)["Kasse"].trigger()

    panel.set_tasks(
        Weekday.MONDAY,
        [(1, task("Lager", [slot("08:00", "16:00")])), (2, task("Service", [slot("08:00", "16:00")]))],
    )

    assert panel._hidden_task_ids[Weekday.MONDAY] == set()
    assert set(_actions(panel)) == {"Lager", "Service"}
    assert all(action.isChecked() for action in _actions(panel).values())


def test_task_menu_follows_reordered_tasks():
    panel = _panel()

    panel.set_tasks(
        Weekday.MONDAY,
        [(1, task("Lager", [slot("08:00", "16:00")])), (0, task("Kasse", [slot("08:00", "16:00")]))],
    )

    labels = [action.text() for action in panel._task_filter_menu.actions() if action.isCheckable()]
    assert labels == ["Lager", "Kasse"]


def test_reset_clears_employee_and_current_task_filters_together():
    panel = _panel()
    _actions(panel)["Kasse"].trigger()
    next(action for action in panel._employee_filter_menu.actions() if action.isCheckable()).trigger()

    panel._reset_employee_filter_button.click()

    assert panel._hidden_employee_ids == set()
    assert panel._hidden_task_ids[Weekday.MONDAY] == set()
    assert not panel._reset_employee_filter_button.isEnabled()


def test_reordering_visible_tasks_preserves_hidden_tasks_positions():
    view = ScheduleWidget()
    view.set_tasks([(0, task("A")), (1, task("B")), (2, task("C"))])
    view.set_hidden_task_ids({1})
    emitted = []
    view.tasks_reordered.connect(emitted.append)

    view._drag.reorder_task_id = 2
    view._drag.reorder_insert_index = 0
    view._commit_task_reorder()

    assert view._task_order == [2, 1, 0]
    assert emitted == [[2, 1, 0]]
