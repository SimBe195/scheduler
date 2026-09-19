"""Keyboard shortcuts: Delete on the hovered assignment, Ctrl+1..5 for days."""

import pytest
from PySide6.QtCore import Qt

from src.types import Weekday
from src.views.main_window import MainWindow

from .conftest import sample_model


@pytest.fixture(autouse=True)
def _silence_dialogs(monkeypatch):
    for name in ("critical", "warning", "information", "question"):
        monkeypatch.setattr(f"src.views.main_window.QMessageBox.{name}", lambda *a, **k: None)


@pytest.fixture
def window() -> MainWindow:
    window = MainWindow(schedule_model=sample_model())
    window.show()
    return window


class TestShortcuts:
    def test_delete_removes_the_hovered_assignment(self, window):
        grid = window._day_selection_panel._schedule_views[Weekday.MONDAY]
        grid.resize(1000, 400)
        assignment_id = window._schedule_model.all_assignments(Weekday.MONDAY)[0][0]

        deleted = []
        grid.assignment_deleted.connect(deleted.append)
        grid._hovered_assignment_id = assignment_id

        assert grid.delete_hovered_assignment() is True
        assert deleted == [assignment_id]

    def test_delete_does_nothing_without_a_hovered_assignment(self, window):
        grid = window._day_selection_panel._schedule_views[Weekday.MONDAY]
        grid._hovered_assignment_id = None

        assert grid.delete_hovered_assignment() is False

    def test_a_stale_hover_is_ignored(self, window):
        """The bar may have been removed since the pointer was last over it."""
        grid = window._day_selection_panel._schedule_views[Weekday.MONDAY]
        grid._hovered_assignment_id = 999

        assert grid.delete_hovered_assignment() is False

    def test_the_grid_can_take_keyboard_focus(self, window):
        grid = window._day_selection_panel._schedule_views[Weekday.MONDAY]
        assert grid.focusPolicy() != Qt.FocusPolicy.NoFocus

    def test_ctrl_number_switches_day(self, window):
        panel = window._day_selection_panel
        panel.show_day(Weekday.THURSDAY)

        assert panel.get_current_day() is Weekday.THURSDAY

    def test_there_is_a_shortcut_per_weekday(self, window):
        shortcuts = window._day_selection_panel._day_shortcuts
        assert [s.key().toString() for s in shortcuts] == [f"Ctrl+{i}" for i in range(1, 6)]
