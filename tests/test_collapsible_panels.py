"""Collapsing the employee list and the warning panel.

Neither may vanish outright: a title and a way back have to stay on screen.
"""

import pytest
from PySide6.QtCore import Qt

from src.types import Weekday
from src.views.collapsible import VerticalLabel, make_toggle_button
from src.views.employee_panel import EmployeePanel
from src.views.warning_panel import WarningPanel
from src.warnings import ScheduleWarning, WarningType

from .conftest import employee


class TestVerticalLabel:
    def test_it_keeps_its_text(self):
        label = VerticalLabel("Mitarbeiter")
        assert label.text() == "Mitarbeiter"

        label.setText("Anders")
        assert label.text() == "Anders"

    def test_it_is_taller_than_it_is_wide(self):
        """That is the point: it has to fit on a narrow rail."""
        label = VerticalLabel("Mitarbeiter")
        hint = label.sizeHint()
        assert hint.height() > hint.width()

    def test_a_longer_text_makes_it_taller_not_wider(self):
        short, long = VerticalLabel("Ab"), VerticalLabel("Ab" * 20)
        assert long.sizeHint().height() > short.sizeHint().height()
        assert long.sizeHint().width() == short.sizeHint().width()

    def test_it_paints_without_error(self):
        label = VerticalLabel("Mitarbeiter")
        label.resize(20, 200)
        label.show()
        label.repaint()


def test_toggle_button_carries_its_tooltip():
    button = make_toggle_button("▶", "Einblenden")
    assert button.text() == "▶"
    assert button.toolTip() == "Einblenden"


class TestEmployeePanelCollapse:
    @pytest.fixture
    def panel(self) -> EmployeePanel:
        panel = EmployeePanel()
        panel.set_employees([(0, employee("Anna"), 120), (1, employee("Ben"), 300)])
        panel.show()
        return panel

    def test_it_starts_expanded(self, panel):
        assert panel.is_collapsed() is False
        assert panel._content.isVisible()
        assert not panel._rail.isVisible()

    def test_collapsing_hides_the_list_and_shows_the_rail(self, panel):
        panel.set_collapsed(True)

        assert panel.is_collapsed() is True
        assert not panel._content.isVisible()
        assert panel._rail.isVisible()

    def test_the_rail_still_names_the_panel(self, panel):
        """Collapsed must not mean unidentifiable."""
        panel.set_collapsed(True)

        assert panel._rail_label.text() == "Mitarbeiter"
        assert panel._rail_label.isVisible()

    def test_the_rail_offers_a_way_back(self, panel):
        panel.set_collapsed(True)

        assert panel._expand_button.isVisible()
        assert panel._expand_button.toolTip()

    def test_the_rail_is_narrow(self, panel):
        panel.resize(250, 400)
        expanded = panel.sizeHint().width()
        panel.set_collapsed(True)

        assert panel.sizeHint().width() < expanded / 2

    def test_expanding_restores_the_list(self, panel):
        panel.set_collapsed(True)
        panel.set_collapsed(False)

        assert panel._content.isVisible()
        assert not panel._rail.isVisible()
        assert panel._employee_list.count() == 2

    def test_the_header_button_collapses_it(self, panel):
        panel._collapse_button.click()
        assert panel.is_collapsed() is True

    def test_the_rail_button_expands_it(self, panel):
        panel.set_collapsed(True)
        panel._expand_button.click()
        assert panel.is_collapsed() is False

    def test_it_announces_the_change(self, panel):
        seen = []
        panel.collapsed_changed.connect(seen.append)

        panel.set_collapsed(True)
        panel.set_collapsed(False)

        assert seen == [True, False]

    def test_setting_the_same_state_is_a_no_op(self, panel):
        seen = []
        panel.collapsed_changed.connect(seen.append)

        panel.set_collapsed(False)
        assert seen == []

    def test_the_selected_employee_survives_a_collapse(self, panel):
        """The selection drives drag-to-assign, so it must not be lost."""
        panel._employee_list.setCurrentRow(1)
        selected = panel._employee_list.currentItem().data(Qt.ItemDataRole.UserRole)

        panel.set_collapsed(True)
        panel.set_collapsed(False)

        assert panel._employee_list.currentItem().data(Qt.ItemDataRole.UserRole) == selected

    def test_employees_can_still_be_set_while_collapsed(self, panel):
        panel.set_collapsed(True)
        panel.set_employees([(0, employee("Anna"), 120)])
        panel.set_collapsed(False)

        assert panel._employee_list.count() == 1


class TestWarningPanelCollapse:
    @pytest.fixture
    def panel(self) -> WarningPanel:
        panel = WarningPanel()
        panel.set_employees([(0, employee("Anna"))])
        panel.set_warnings(
            [
                ScheduleWarning(WarningType.NO_BREAK, "a", 0, Weekday.MONDAY),
                ScheduleWarning(WarningType.LONG_BREAK, "b", 0, Weekday.MONDAY),
            ]
        )
        panel.show()
        return panel

    def test_it_starts_expanded(self, panel):
        assert panel.is_collapsed() is False
        assert panel._warning_list.isVisible()

    def test_collapsing_hides_the_list(self, panel):
        panel.set_collapsed(True)

        assert panel.is_collapsed() is True
        assert not panel._warning_list.isVisible()

    def test_collapsing_hides_the_filter_controls(self, panel):
        panel.set_collapsed(True)

        assert not panel._type_button.isVisible()
        assert not panel._employee_button.isVisible()
        assert not panel._weekday_button.isVisible()
        assert not panel._filter_label.isVisible()
        assert not panel._reset_button.isVisible()

    def test_the_title_and_count_stay(self, panel):
        """A collapsed panel still has to say how many warnings are waiting."""
        panel.set_collapsed(True)

        assert panel._label.isVisible()
        assert panel._label.text() == "Warnungen"
        assert panel._count_label.isVisible()
        assert panel._count_label.text() == "(2)"

    def test_the_count_keeps_updating_while_collapsed(self, panel):
        panel.set_collapsed(True)
        panel.set_warnings([ScheduleWarning(WarningType.NO_BREAK, "only one", 0, Weekday.MONDAY)])

        assert panel._count_label.text() == "(1)"

    def test_the_toggle_offers_a_way_back(self, panel):
        panel.set_collapsed(True)

        assert panel._collapse_button.isVisible()
        assert panel._collapse_button.text() == "▲"
        assert "einblenden" in panel._collapse_button.toolTip()

    def test_the_toggle_flips_back(self, panel):
        panel.set_collapsed(True)
        panel.set_collapsed(False)

        assert panel._collapse_button.text() == "▼"
        assert "ausblenden" in panel._collapse_button.toolTip()

    def test_it_gets_much_shorter(self, panel):
        panel.resize(600, 240)
        expanded = panel.sizeHint().height()
        panel.set_collapsed(True)

        assert panel.sizeHint().height() < expanded / 2

    def test_expanding_restores_everything(self, panel):
        panel.set_collapsed(True)
        panel.set_collapsed(False)

        assert panel._warning_list.isVisible()
        assert panel._type_button.isVisible()
        assert panel._warning_list.count() == 2

    def test_clicking_the_button_toggles(self, panel):
        panel._collapse_button.click()
        assert panel.is_collapsed() is True

        panel._collapse_button.click()
        assert panel.is_collapsed() is False

    def test_it_announces_the_change(self, panel):
        seen = []
        panel.collapsed_changed.connect(seen.append)

        panel.set_collapsed(True)
        panel.set_collapsed(False)

        assert seen == [True, False]

    def test_the_filter_survives_a_collapse(self, panel):
        panel.filter.set_hidden(True, warning_type=WarningType.NO_BREAK)
        panel._render()

        panel.set_collapsed(True)
        panel.set_collapsed(False)

        assert len(panel.visible_warnings()) == 1
        assert panel._reset_button.isVisible()
        assert panel._reset_button.isEnabled()
