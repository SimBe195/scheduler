"""Resizing the panels by dragging, and what the employee list does when it
gets too thin to show both a name and the hours."""

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from src.schedule_model import ScheduleModel
from src.types import Weekday
from src.views.collapsible import ElidingLabel
from src.views.employee_item_widget import EmployeeItemWidget
from src.views.employee_panel import COMPACT_BELOW_PX, EmployeePanel
from src.views.main_window import MainWindow

from .conftest import assignment, employee, slot, task

WIDE = 400
NARROW = 160


def resize(widget, width: int, height: int = 300) -> None:
    """Resize and let Qt run the layout pass the resize triggers."""
    widget.resize(width, height)
    QApplication.processEvents()


def shown_name(widget) -> str:
    """The visible name, without the colour markup wrapped around it."""
    text = widget._name_label.text()
    return text.split(">", 1)[1].rsplit("<", 1)[0] if ">" in text else text


class TestElidingLabel:
    def test_it_keeps_the_full_text(self):
        label = ElidingLabel("Mitarbeiter")
        assert label.fullText() == "Mitarbeiter"

    def test_it_shortens_when_there_is_no_room(self):
        label = ElidingLabel("Ein sehr langer Titel")
        label.show()
        resize(label, 40, 20)

        assert label.text() != label.fullText()
        assert label.toolTip() == label.fullText()

    def test_it_shows_everything_when_there_is_room(self):
        label = ElidingLabel("Kurz")
        label.show()
        resize(label, 400, 20)

        assert label.text() == "Kurz"
        assert label.toolTip() == ""

    def test_it_does_not_force_the_layout_wider(self):
        """A plain QLabel's minimum is its full text, which would pin the
        panel open."""
        label = ElidingLabel("Ein ausgesprochen langer Titel")
        assert label.minimumWidth() <= 20

        label.show()
        resize(label, 30, 20)
        assert label.width() == 30
        assert label.text() != label.fullText()


class TestEmployeeItemWidget:
    def _widget(self, name: str = "Anna", compact: bool = False) -> EmployeeItemWidget:
        from PySide6.QtGui import QColor

        return EmployeeItemWidget(
            name=name,
            assigned_minutes=120,
            total_minutes=1200,
            color=QColor("#cc3333"),
            text_color=QColor("#ffffff"),
            compact=compact,
        )

    def test_hours_are_shown_by_default(self):
        widget = self._widget()
        widget.show()
        assert widget._hours_label.isVisible()
        assert "02:00" in widget._hours_label.text()
        assert "20:00" in widget._hours_label.text()

    def test_compact_drops_the_hours(self):
        widget = self._widget()
        widget.show()
        widget.set_compact(True)

        assert widget.is_compact()
        assert not widget._hours_label.isVisible()

    def test_it_can_be_born_compact(self):
        widget = self._widget(compact=True)
        widget.show()
        assert not widget._hours_label.isVisible()

    def test_the_name_always_stays(self):
        widget = self._widget("Anna")
        widget.show()
        widget.set_compact(True)

        assert widget._name_label.isVisible()
        assert "Anna" in widget._name_label.text()

    def test_toggling_back_restores_the_hours(self):
        widget = self._widget()
        widget.show()
        widget.set_compact(True)
        widget.set_compact(False)

        assert widget._hours_label.isVisible()

    def test_a_name_with_markup_characters_is_escaped(self):
        """The label renders rich text, so a name is data, not markup."""
        widget = self._widget("Müller & <Söhne>")
        assert "&amp;" in widget._name_label.text()
        assert "&lt;Söhne&gt;" in widget._name_label.text()


class TestEmployeePanelCompactMode:
    @pytest.fixture
    def panel(self) -> EmployeePanel:
        panel = EmployeePanel()
        panel.set_employees(
            [
                (0, employee("Maximiliane Schusterbauer-Hoffmann"), 600),
                (1, employee("Al"), 300),
            ]
        )
        panel.show()
        return panel

    def widget(self, panel: EmployeePanel, row: int = 0) -> EmployeeItemWidget:
        widget = panel._employee_list.itemWidget(panel._employee_list.item(row))
        assert isinstance(widget, EmployeeItemWidget)
        return widget

    def test_a_wide_panel_shows_the_hours(self, panel):
        resize(panel, WIDE)

        assert panel.is_compact() is False
        assert self.widget(panel)._hours_label.isVisible()

    def test_a_narrow_panel_drops_the_hours(self, panel):
        resize(panel, NARROW)

        assert panel.is_compact() is True
        assert not self.widget(panel)._hours_label.isVisible()

    def test_every_row_switches_together(self, panel):
        resize(panel, NARROW)
        assert all(not self.widget(panel, row)._hours_label.isVisible() for row in (0, 1))

    def test_widening_brings_the_hours_back(self, panel):
        resize(panel, NARROW)
        resize(panel, WIDE)

        assert panel.is_compact() is False
        assert self.widget(panel)._hours_label.isVisible()

    def test_the_switch_follows_the_threshold(self, panel):
        resize(panel, COMPACT_BELOW_PX + 60)
        assert panel.is_compact() is False

        resize(panel, COMPACT_BELOW_PX - 40)
        assert panel.is_compact() is True

    def test_employees_added_while_narrow_are_compact(self, panel):
        resize(panel, NARROW)
        panel.set_employees([(0, employee("Neu"), 60)])

        assert not self.widget(panel)._hours_label.isVisible()

    def test_names_are_elided_rather_than_widening_the_row(self, panel):
        resize(panel, 220)
        label = self.widget(panel)._name_label

        assert label.toolTip() == "Maximiliane Schusterbauer-Hoffmann"
        assert "…" in label.text()
        assert label.text() != label.toolTip()

    def test_a_short_name_is_not_elided(self, panel):
        resize(panel, WIDE)
        label = self.widget(panel, 1)._name_label

        assert "Al" in label.text()
        assert label.toolTip() == ""

    def test_rows_never_scroll_sideways(self, panel):
        resize(panel, NARROW)
        assert panel._employee_list.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff

    def test_dropping_the_hours_gives_the_name_more_room(self, panel):
        """That is the point of compact mode, not just less clutter."""
        resize(panel, COMPACT_BELOW_PX + 20)
        roomy = len(shown_name(self.widget(panel)))

        resize(panel, COMPACT_BELOW_PX - 20)
        compact = len(shown_name(self.widget(panel)))

        assert compact > roomy

    def test_the_panel_can_be_dragged_below_the_threshold(self, panel):
        """The header used to impose a floor well above it."""
        resize(panel, NARROW)
        assert panel.width() <= NARROW


class TestMainWindowSplitters:
    @pytest.fixture
    def window(self) -> MainWindow:
        model = ScheduleModel()
        model.add_employee(employee("Anna"))
        model.add_task(Weekday.MONDAY, task("Kasse", [slot("08:00", "16:00", 0, 3)]))
        model.add_assignment(Weekday.MONDAY, assignment(0, 0, "09:00", "12:00"))
        window = MainWindow(schedule_model=model)
        window.resize(1368, 862)
        window.show()
        return window

    def test_the_panels_live_in_splitters(self, window):
        assert window._main_splitter.indexOf(window._employee_panel) == 0
        assert window._schedule_splitter.indexOf(window._day_selection_panel) == 0
        assert window._schedule_splitter.indexOf(window._warning_panel) == 1

    def test_the_employee_panel_can_be_resized(self, window):
        window._main_splitter.setSizes([320, 1048])
        assert window._employee_panel.width() == 320

        window._main_splitter.setSizes([180, 1188])
        assert window._employee_panel.width() == 180

    def test_the_warning_panel_can_be_resized(self, window):
        window._schedule_splitter.setSizes([500, 360])
        assert window._warning_panel.height() == 360

        window._schedule_splitter.setSizes([740, 120])
        assert window._warning_panel.height() == 120

    def test_resizing_the_employee_panel_reaches_compact_mode(self, window):
        window._main_splitter.setSizes([320, 1048])
        assert window._employee_panel.is_compact() is False

        window._main_splitter.setSizes([170, 1198])
        assert window._employee_panel.is_compact() is True

    def test_neither_pane_can_be_dragged_away_entirely(self, window):
        """Panels disappear via their collapse button, which leaves a rail."""
        assert window._main_splitter.childrenCollapsible() is False
        assert window._schedule_splitter.childrenCollapsible() is False

    def test_collapsing_shrinks_the_pane(self, window):
        window._main_splitter.setSizes([320, 1048])
        window._employee_panel.set_collapsed(True)

        assert window._employee_panel.width() < 60

    def test_expanding_restores_the_dragged_size(self, window):
        window._main_splitter.setSizes([320, 1048])
        window._employee_panel.set_collapsed(True)
        window._employee_panel.set_collapsed(False)

        assert window._employee_panel.width() == 320

    def test_the_warning_pane_remembers_its_size_too(self, window):
        window._schedule_splitter.setSizes([500, 360])
        window._warning_panel.set_collapsed(True)
        assert window._warning_panel.height() < 80

        window._warning_panel.set_collapsed(False)
        assert window._warning_panel.height() == 360

    def test_the_handle_is_disabled_while_collapsed(self, window):
        """A rail has nothing to resize."""
        window._employee_panel.set_collapsed(True)
        assert window._main_splitter.handle(1).isEnabled() is False

        window._employee_panel.set_collapsed(False)
        assert window._main_splitter.handle(1).isEnabled() is True

    def test_the_schedule_takes_the_extra_space(self, window):
        before = window._day_selection_panel.width()
        window.resize(1600, 862)
        assert window._day_selection_panel.width() > before


class TestContentFillsThePanels:
    """Growing a panel has to grow its content, not the space around it.

    Both lists were capped at their size hint by a `Maximum` size policy, so a
    widened or heightened panel only gained empty margin.
    """

    @pytest.fixture
    def window(self) -> MainWindow:
        model = ScheduleModel()
        model.add_employee(employee("Anna"))
        model.add_employee(employee("Ben"))
        model.add_task(Weekday.MONDAY, task("Kasse", [slot("08:00", "16:00", 0, 3)]))
        model.add_assignment(Weekday.MONDAY, assignment(0, 0, "09:00", "12:00"))
        window = MainWindow(schedule_model=model)
        window.resize(1368, 862)
        window.show()
        QApplication.processEvents()
        return window

    def _widen_employees(self, window: MainWindow, width: int) -> None:
        window._main_splitter.setSizes([width, 1368 - width])
        QApplication.processEvents()

    def _heighten_warnings(self, window: MainWindow, height: int) -> None:
        window._schedule_splitter.setSizes([862 - height, height])
        QApplication.processEvents()

    def test_the_employee_list_widens_with_its_panel(self, window):
        widths = []
        for width in (250, 350, 500):
            self._widen_employees(window, width)
            widths.append(window._employee_panel._employee_list.width())

        assert widths == sorted(widths)
        assert widths[-1] > widths[0] + 200

    def test_the_employee_list_keeps_filling_the_panel(self, window):
        """The gap around the list must stay put as the panel grows."""
        gaps = []
        for width in (250, 350, 500):
            self._widen_employees(window, width)
            panel = window._employee_panel
            gaps.append(panel.width() - panel._employee_list.width())

        assert len(set(gaps)) == 1

    def test_the_warning_list_heightens_with_its_panel(self, window):
        heights = []
        for height in (240, 400, 600):
            self._heighten_warnings(window, height)
            heights.append(window._warning_panel._warning_list.height())

        assert heights == sorted(heights)
        assert heights[-1] > heights[0] + 200

    def test_the_warning_list_keeps_filling_the_panel(self, window):
        gaps = []
        for height in (240, 400, 600):
            self._heighten_warnings(window, height)
            panel = window._warning_panel
            gaps.append(panel.height() - panel._warning_list.height())

        assert len(set(gaps)) == 1

    def test_the_lists_expand_in_both_directions(self, window):
        from PySide6.QtWidgets import QSizePolicy

        for widget in (window._employee_panel._employee_list, window._warning_panel._warning_list):
            policy = widget.sizePolicy()
            assert policy.horizontalPolicy() == QSizePolicy.Policy.Expanding
            assert policy.verticalPolicy() == QSizePolicy.Policy.Expanding

    def test_the_employee_layout_does_not_cap_itself(self, window):
        from PySide6.QtWidgets import QLayout

        panel = window._employee_panel
        assert panel._layout.sizeConstraint() != QLayout.SizeConstraint.SetMaximumSize
        assert panel._header_layout.sizeConstraint() != QLayout.SizeConstraint.SetMaximumSize

    def test_the_schedule_grid_grows_with_the_window(self, window):
        before = window._day_selection_panel.height()
        self._heighten_warnings(window, 120)

        assert window._day_selection_panel.height() > before
