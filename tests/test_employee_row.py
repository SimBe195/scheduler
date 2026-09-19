"""One row of the employee list: its compact mode and hours progress bar."""

import pytest
from PySide6.QtGui import QColor

from src.views.employee_item_widget import EmployeeItemWidget


class TestHoursProgressBar:
    def _widget(self, assigned: int, total: int) -> EmployeeItemWidget:
        return EmployeeItemWidget(
            name="Anna",
            assigned_minutes=assigned,
            total_minutes=total,
            color=QColor("#cc3333"),
            text_color=QColor("#ffffff"),
        )

    @pytest.mark.parametrize(
        "assigned,total,ratio",
        [(0, 1200, 0.0), (300, 1200, 0.25), (600, 1200, 0.5), (1200, 1200, 1.0)],
    )
    def test_the_ratio_tracks_the_hours(self, assigned, total, ratio):
        assert self._widget(assigned, total).progress_ratio() == ratio

    def test_over_target_fills_the_bar(self):
        widget = self._widget(1500, 1200)
        assert widget.progress_ratio() == 1.0
        assert widget.progress_percent() == 125

    def test_a_zero_target_does_not_divide_by_zero(self):
        widget = self._widget(120, 0)
        assert widget.progress_ratio() == 1.0
        assert widget.progress_percent() == 100

    def test_the_percentage_is_reported(self):
        assert self._widget(300, 1200).progress_percent() == 25

    def test_the_tooltip_spells_out_the_hours(self):
        tooltip = self._widget(300, 1200).toolTip()
        assert "05:00" in tooltip
        assert "20:00" in tooltip
        assert "25 %" in tooltip

    def test_it_paints_without_error(self):
        widget = self._widget(300, 1200)
        widget.resize(250, 40)
        widget.show()
        widget.repaint()

    def test_it_paints_when_far_too_narrow(self):
        widget = self._widget(300, 1200)
        widget.resize(4, 40)
        widget.show()
        widget.repaint()

    def test_the_bar_survives_compact_mode(self):
        widget = self._widget(300, 1200)
        widget.resize(150, 40)
        widget.show()
        widget.set_compact(True)
        widget.repaint()

        assert widget.progress_ratio() == 0.25


class TestEmployeeItemWidget:
    def _widget(self, name: str = "Anna", compact: bool = False) -> EmployeeItemWidget:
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
