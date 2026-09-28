"""One row of the employee list."""

from src.colors import Color
from src.views.employee_item_widget import EmployeeItemWidget


class TestEmployeeItemWidget:
    def _widget(self, name: str = "Anna", compact: bool = False) -> EmployeeItemWidget:
        return EmployeeItemWidget(
            name=name,
            assigned_minutes=120,
            total_minutes=1200,
            color=Color.parse("#cc3333"),
            text_color=Color.parse("#ffffff"),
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

    def test_the_tooltip_spells_out_the_hours(self):
        """The hours label is dropped in compact mode, so the tooltip is the
        only way back to the numbers."""
        widget = self._widget()

        assert "02:00" in widget.toolTip()
        assert "20:00" in widget.toolTip()

    def test_the_tooltip_survives_compact_mode(self):
        widget = self._widget()
        widget.show()
        widget.set_compact(True)

        assert "02:00" in widget.toolTip()

    def test_a_name_with_markup_characters_is_escaped(self):
        """The label renders rich text, so a name is data, not markup."""
        widget = self._widget("Müller & <Söhne>")
        assert "&amp;" in widget._name_label.text()
        assert "&lt;Söhne&gt;" in widget._name_label.text()
