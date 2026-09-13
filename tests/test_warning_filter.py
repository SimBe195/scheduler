"""The warning filter: the domain rules, the dimensions warnings carry, and
the panel that drives it."""

import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from src.schedule_model import ScheduleModel
from src.types import Weekday
from src.views.warning_panel import WarningPanel
from src.warnings import (
    GENERAL_EMPLOYEE_LABEL,
    WARNING_TYPE_LABELS,
    WHOLE_WEEK_LABEL,
    ScheduleWarning,
    WarningFilter,
    WarningType,
)

from .conftest import assignment, employee, slot, task


def warning(
    warning_type: WarningType = WarningType.NO_BREAK,
    message: str = "Text",
    employee_id: int | None = 0,
    weekday: Weekday | None = Weekday.MONDAY,
) -> ScheduleWarning:
    return ScheduleWarning(warning_type=warning_type, message=message, employee_id=employee_id, weekday=weekday)


class TestWarningFilterRules:
    def test_an_empty_filter_accepts_everything(self):
        assert WarningFilter().accepts(warning())

    def test_an_empty_filter_is_not_active(self):
        assert WarningFilter().is_active is False

    def test_hiding_a_type(self):
        filt = WarningFilter(hidden_types={WarningType.NO_BREAK})

        assert not filt.accepts(warning(warning_type=WarningType.NO_BREAK))
        assert filt.accepts(warning(warning_type=WarningType.LONG_BREAK))
        assert filt.is_active

    def test_hiding_an_employee(self):
        filt = WarningFilter(hidden_employee_ids={0})

        assert not filt.accepts(warning(employee_id=0))
        assert filt.accepts(warning(employee_id=1))

    def test_hiding_a_weekday(self):
        filt = WarningFilter(hidden_weekdays={Weekday.MONDAY})

        assert not filt.accepts(warning(weekday=Weekday.MONDAY))
        assert filt.accepts(warning(weekday=Weekday.TUESDAY))

    def test_the_dimensions_combine(self):
        """Every dimension must pass, not just one."""
        filt = WarningFilter(hidden_types={WarningType.NO_BREAK}, hidden_employee_ids={1})

        assert not filt.accepts(warning(warning_type=WarningType.NO_BREAK, employee_id=0))
        assert not filt.accepts(warning(warning_type=WarningType.LONG_BREAK, employee_id=1))
        assert filt.accepts(warning(warning_type=WarningType.LONG_BREAK, employee_id=0))


class TestWarningsWithoutADimension:
    """Understaffing has no employee; weekly hours have no weekday. Each is an
    explicit entry rather than being silently kept or dropped."""

    def test_a_warning_without_an_employee_is_shown_by_default(self):
        assert WarningFilter(hidden_employee_ids={0}).accepts(warning(employee_id=None))

    def test_hiding_the_general_entry_hides_them(self):
        filt = WarningFilter(hidden_employee_ids={None})

        assert not filt.accepts(warning(employee_id=None))
        assert filt.accepts(warning(employee_id=0))

    def test_a_warning_without_a_weekday_is_shown_by_default(self):
        assert WarningFilter(hidden_weekdays={Weekday.MONDAY}).accepts(warning(weekday=None))

    def test_hiding_the_whole_week_entry_hides_them(self):
        filt = WarningFilter(hidden_weekdays={None})

        assert not filt.accepts(warning(weekday=None))
        assert filt.accepts(warning(weekday=Weekday.MONDAY))


class TestFilterMutation:
    def test_set_hidden_toggles_a_type(self):
        filt = WarningFilter()
        filt.set_hidden(True, warning_type=WarningType.NO_BREAK)
        assert not filt.accepts(warning(warning_type=WarningType.NO_BREAK))

        filt.set_hidden(False, warning_type=WarningType.NO_BREAK)
        assert filt.accepts(warning(warning_type=WarningType.NO_BREAK))

    def test_set_hidden_can_target_the_none_employee(self):
        """None is a real value here, so it needs a sentinel of its own."""
        filt = WarningFilter()
        filt.set_hidden(True, employee_id=None)

        assert filt.hidden_employee_ids == {None}
        assert filt.hidden_weekdays == set()
        assert filt.hidden_types == set()

    def test_set_hidden_can_target_the_none_weekday(self):
        filt = WarningFilter()
        filt.set_hidden(True, weekday=None)

        assert filt.hidden_weekdays == {None}
        assert filt.hidden_employee_ids == set()

    def test_omitted_dimensions_are_untouched(self):
        filt = WarningFilter(hidden_employee_ids={3}, hidden_weekdays={Weekday.FRIDAY})
        filt.set_hidden(True, warning_type=WarningType.NO_BREAK)

        assert filt.hidden_employee_ids == {3}
        assert filt.hidden_weekdays == {Weekday.FRIDAY}

    def test_clear_restores_everything(self):
        filt = WarningFilter(
            hidden_types={WarningType.NO_BREAK}, hidden_employee_ids={0}, hidden_weekdays={Weekday.MONDAY}
        )
        filt.clear()

        assert not filt.is_active
        assert filt.accepts(warning())

    def test_apply_keeps_order(self):
        warnings = [
            warning(warning_type=WarningType.NO_BREAK, message="first"),
            warning(warning_type=WarningType.LONG_BREAK, message="second"),
            warning(warning_type=WarningType.NO_BREAK, message="third"),
        ]
        kept = WarningFilter(hidden_types={WarningType.LONG_BREAK}).apply(warnings)

        assert [w.message for w in kept] == ["first", "third"]

    def test_an_unknown_employee_is_visible_by_default(self):
        """The filter stores exclusions, so somebody added later is never
        silently filtered out."""
        filt = WarningFilter(hidden_employee_ids={0, 1})
        assert filt.accepts(warning(employee_id=99))


class TestWarningDimensions:
    """compute_warnings has to tag each warning with what it is about."""

    def _model(self) -> ScheduleModel:
        model = ScheduleModel()
        model.add_employee(employee("Anna", hours=1))
        model.add_task(Weekday.MONDAY, task("Kasse", [slot("08:00", "17:00", min_people=1)]))
        return model

    def test_hours_warnings_carry_an_employee_but_no_day(self):
        model = self._model()
        model.add_assignment(Weekday.MONDAY, assignment(0, 0, "08:00", "15:00"))

        hours = [
            w
            for w in model.compute_warnings()
            if w.warning_type in (WarningType.EMPLOYEE_OVER_HOURS, WarningType.EMPLOYEE_UNDER_HOURS)
        ]
        assert hours
        for w in hours:
            assert w.employee_id == 0
            assert w.weekday is None

    def test_understaffing_carries_a_day_but_no_employee(self):
        model = self._model()

        understaffed = [w for w in model.compute_warnings() if w.warning_type is WarningType.SLOT_UNDERSTAFFED]
        assert understaffed
        for w in understaffed:
            assert w.weekday is Weekday.MONDAY
            assert w.employee_id is None

    def test_break_warnings_carry_both(self):
        model = self._model()
        model.add_assignment(Weekday.MONDAY, assignment(0, 0, "08:00", "15:00"))  # 7h, no break

        no_break = [w for w in model.compute_warnings() if w.warning_type is WarningType.NO_BREAK]
        assert no_break
        for w in no_break:
            assert w.employee_id == 0
            assert w.weekday is Weekday.MONDAY

    def test_warnings_are_tagged_with_the_right_day(self):
        model = self._model()
        model.add_task(Weekday.THURSDAY, task("Lager", [slot("08:00", "17:00", min_people=1)]))

        days = {w.weekday for w in model.compute_warnings() if w.warning_type is WarningType.SLOT_UNDERSTAFFED}
        assert days == {Weekday.MONDAY, Weekday.THURSDAY}


class TestWarningPanel:
    @pytest.fixture
    def panel(self) -> WarningPanel:
        panel = WarningPanel()
        panel.set_employees([(0, employee("Anna")), (1, employee("Ben"))])
        panel.set_warnings(
            [
                warning(WarningType.NO_BREAK, "Anna ohne Pause", employee_id=0, weekday=Weekday.MONDAY),
                warning(WarningType.LONG_BREAK, "Ben lange Pause", employee_id=1, weekday=Weekday.TUESDAY),
                warning(WarningType.SLOT_UNDERSTAFFED, "Kasse unterbesetzt", employee_id=None, weekday=Weekday.MONDAY),
                warning(WarningType.EMPLOYEE_UNDER_HOURS, "Anna zu wenig", employee_id=0, weekday=None),
            ]
        )
        return panel

    def rows(self, panel: WarningPanel) -> list[str]:
        return [panel._warning_list.item(i).text() for i in range(panel._warning_list.count())]

    def test_everything_is_shown_unfiltered(self, panel):
        assert len(panel.visible_warnings()) == 4
        assert len(self.rows(panel)) == 4

    def test_the_count_shows_the_total(self, panel):
        assert panel._count_label.text() == "(4)"

    def test_reset_is_disabled_while_nothing_is_filtered(self, panel):
        assert panel._reset_button.isEnabled() is False

    def test_hiding_a_type_removes_its_rows(self, panel):
        panel.filter.set_hidden(True, warning_type=WarningType.NO_BREAK)
        panel._render()

        assert len(panel.visible_warnings()) == 3
        assert not any("ohne Pause" in row for row in self.rows(panel))

    def test_the_count_shows_both_numbers_when_filtered(self, panel):
        panel.filter.set_hidden(True, warning_type=WarningType.NO_BREAK)
        panel._render()

        assert panel._count_label.text() == "(3 von 4)"
        assert panel._reset_button.isEnabled() is True

    def test_hiding_an_employee(self, panel):
        panel.filter.set_hidden(True, employee_id=0)
        panel._render()

        messages = [w.message for w in panel.visible_warnings()]
        assert messages == ["Ben lange Pause", "Kasse unterbesetzt"]

    def test_hiding_the_general_entry_removes_understaffing(self, panel):
        panel.filter.set_hidden(True, employee_id=None)
        panel._render()

        assert "Kasse unterbesetzt" not in [w.message for w in panel.visible_warnings()]

    def test_hiding_the_whole_week_entry_removes_hours_warnings(self, panel):
        panel.filter.set_hidden(True, weekday=None)
        panel._render()

        assert "Anna zu wenig" not in [w.message for w in panel.visible_warnings()]

    def test_an_empty_result_says_it_is_the_filter(self, panel):
        """An empty list from filtering looks identical to a clean plan."""
        for warning_type in WarningType:
            panel.filter.set_hidden(True, warning_type=warning_type)
        panel._render()

        assert self.rows(panel) == ["Keine Warnungen für die aktuelle Filterauswahl."]

    def test_an_empty_result_without_a_filter_says_all_clear(self):
        panel = WarningPanel()
        panel.set_warnings([])
        assert self.rows(panel) == ["Keine Warnungen!"]

    def test_clear_filter_restores_everything(self, panel):
        panel.filter.set_hidden(True, warning_type=WarningType.NO_BREAK)
        panel.filter.set_hidden(True, employee_id=0)
        panel.clear_filter()

        assert len(panel.visible_warnings()) == 4
        assert panel._reset_button.isEnabled() is False


class TestPanelMenus:
    @pytest.fixture
    def panel(self) -> WarningPanel:
        panel = WarningPanel()
        panel.set_employees([(0, employee("Anna")), (1, employee("Ben"))])
        panel.set_warnings(
            [
                warning(WarningType.NO_BREAK, "a", employee_id=0, weekday=Weekday.MONDAY),
                warning(WarningType.SLOT_UNDERSTAFFED, "b", employee_id=None, weekday=Weekday.MONDAY),
            ]
        )
        return panel

    def checkable(self, menu) -> list:
        return [action for action in menu.actions() if action.isCheckable()]

    def test_the_type_menu_lists_every_warning_type(self, panel):
        assert len(self.checkable(panel._type_menu)) == len(WarningType)

    def test_the_employee_menu_lists_employees_plus_the_general_entry(self, panel):
        actions = self.checkable(panel._employee_menu)
        assert [a.text() for a in actions] == ["Anna", "Ben", GENERAL_EMPLOYEE_LABEL]

    def test_the_weekday_menu_lists_days_plus_the_whole_week_entry(self, panel):
        actions = self.checkable(panel._weekday_menu)
        assert [a.text() for a in actions] == [d.value for d in Weekday] + [WHOLE_WEEK_LABEL]

    def test_everything_starts_checked(self, panel):
        for menu in (panel._type_menu, panel._employee_menu, panel._weekday_menu):
            assert all(action.isChecked() for action in self.checkable(menu))

    def test_triggering_an_action_filters(self, panel):
        action = next(a for a in self.checkable(panel._employee_menu) if a.text() == "Anna")
        action.trigger()

        assert [w.message for w in panel.visible_warnings()] == ["b"]

    def test_triggering_it_again_restores(self, panel):
        action = next(a for a in self.checkable(panel._employee_menu) if a.text() == "Anna")
        action.trigger()
        action.trigger()

        assert len(panel.visible_warnings()) == 2

    def test_keine_hides_everything_in_that_dimension(self, panel):
        select_none = next(a for a in panel._type_menu.actions() if a.text() == "Keine")
        select_none.trigger()

        assert panel.visible_warnings() == []
        assert all(not action.isChecked() for action in self.checkable(panel._type_menu))

    def test_alle_brings_them_back(self, panel):
        next(a for a in panel._type_menu.actions() if a.text() == "Keine").trigger()
        next(a for a in panel._type_menu.actions() if a.text() == "Alle").trigger()

        assert len(panel.visible_warnings()) == 2
        assert all(action.isChecked() for action in self.checkable(panel._type_menu))

    def test_the_button_label_reports_how_many_are_left(self, panel):
        assert panel._type_button.text() == "Typen"

        next(a for a in self.checkable(panel._type_menu) if a.text() != "").trigger()
        assert panel._type_button.text() == f"Typen ({len(WarningType) - 1}/{len(WarningType)})"

    def test_clear_filter_rechecks_every_box(self, panel):
        next(a for a in panel._type_menu.actions() if a.text() == "Keine").trigger()
        panel.clear_filter()

        assert all(action.isChecked() for action in self.checkable(panel._type_menu))


class TestEmployeeListChanges:
    def test_a_new_employee_is_visible_by_default(self):
        panel = WarningPanel()
        panel.set_employees([(0, employee("Anna"))])
        panel.filter.set_hidden(True, employee_id=0)

        panel.set_employees([(0, employee("Anna")), (1, employee("Ben"))])
        panel.set_warnings([warning(WarningType.NO_BREAK, "Ben", employee_id=1)])

        assert [w.message for w in panel.visible_warnings()] == ["Ben"]

    def test_a_new_employee_appears_in_the_menu(self):
        panel = WarningPanel()
        panel.set_employees([(0, employee("Anna"))])
        panel.set_employees([(0, employee("Anna")), (1, employee("Ben"))])

        labels = [a.text() for a in panel._employee_menu.actions() if a.isCheckable()]
        assert labels == ["Anna", "Ben", GENERAL_EMPLOYEE_LABEL]

    def test_a_removed_employee_is_dropped_from_the_filter(self):
        """Otherwise a stale id would linger and could hide a reused id."""
        panel = WarningPanel()
        panel.set_employees([(0, employee("Anna")), (1, employee("Ben"))])
        panel.filter.set_hidden(True, employee_id=1)

        panel.set_employees([(0, employee("Anna"))])

        assert panel.filter.hidden_employee_ids == set()

    def test_hiding_the_general_entry_survives_an_employee_change(self):
        panel = WarningPanel()
        panel.set_employees([(0, employee("Anna"))])
        panel.filter.set_hidden(True, employee_id=None)

        panel.set_employees([(0, employee("Anna")), (1, employee("Ben"))])

        assert panel.filter.hidden_employee_ids == {None}


class TestMenuStaysOpen:
    """Ticking several boxes should not mean reopening the menu each time."""

    @pytest.fixture
    def panel(self) -> WarningPanel:
        panel = WarningPanel()
        panel.set_warnings(
            [
                warning(WarningType.NO_BREAK, "a"),
                warning(WarningType.LONG_BREAK, "b"),
            ]
        )
        return panel

    def _click(self, menu, action) -> None:
        menu.setActiveAction(action)
        rect = menu.actionGeometry(action)
        QApplication.sendEvent(
            menu,
            QMouseEvent(
                QEvent.Type.MouseButtonRelease,
                QPointF(rect.center()),
                QPointF(menu.mapToGlobal(rect.center())),
                Qt.MouseButton.LeftButton,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
            ),
        )

    def test_clicking_an_entry_toggles_it_and_keeps_the_menu_open(self, panel):
        menu = panel._type_menu
        menu.popup(panel.mapToGlobal(panel.rect().center()))
        action = next(a for a in menu.actions() if a.text() == WARNING_TYPE_LABELS[WarningType.NO_BREAK])

        self._click(menu, action)

        assert action.isChecked() is False
        assert menu.isVisible()
        assert [w.message for w in panel.visible_warnings()] == ["b"]
        menu.close()

    def test_several_entries_can_be_toggled_in_one_visit(self, panel):
        menu = panel._type_menu
        menu.popup(panel.mapToGlobal(panel.rect().center()))

        for warning_type in (WarningType.NO_BREAK, WarningType.LONG_BREAK):
            label = WARNING_TYPE_LABELS[warning_type]
            self._click(menu, next(a for a in menu.actions() if a.text() == label))

        assert panel.visible_warnings() == []
        assert menu.isVisible()
        menu.close()


class TestHeaderLabelling:
    """The dropdowns have to say what they are for, not just name a category."""

    @pytest.fixture
    def panel(self) -> WarningPanel:
        panel = WarningPanel()
        panel.set_warnings([warning(WarningType.NO_BREAK, "a")])
        return panel

    def test_the_group_is_labelled_as_a_filter(self, panel):
        assert panel._filter_label.text() == "Filter:"

    def test_the_label_sits_directly_before_the_dropdowns(self, panel):
        header = panel._layout.itemAt(0).layout()
        widgets = [header.itemAt(i).widget() for i in range(header.count())]
        order = [w for w in widgets if w is not None]

        assert order.index(panel._filter_label) == order.index(panel._type_button) - 1

    @pytest.mark.parametrize("button_name", ["_type_button", "_employee_button", "_weekday_button"])
    def test_every_dropdown_explains_itself(self, panel, button_name):
        tooltip = getattr(panel, button_name).toolTip()
        assert tooltip
        assert "anzeigen" in tooltip

    def test_the_reset_button_explains_itself(self, panel):
        assert panel._reset_button.toolTip()

    def test_the_labels_survive_a_filter_change(self, panel):
        panel.filter.set_hidden(True, warning_type=WarningType.NO_BREAK)
        panel._render()

        assert panel._filter_label.text() == "Filter:"
        assert panel._type_button.toolTip()
