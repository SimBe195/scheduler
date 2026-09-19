"""Undo and redo: the snapshot history, and the window that drives it."""

import pytest
from PySide6.QtGui import QKeySequence

from src.history import SnapshotHistory
from src.io.serialize import schedule_model_to_dict
from src.types import Weekday
from src.views.main_window import MainWindow

from .conftest import employee, sample_model


@pytest.fixture(autouse=True)
def _silence_dialogs(monkeypatch):
    for name in ("critical", "warning", "information", "question"):
        monkeypatch.setattr(f"src.views.main_window.QMessageBox.{name}", lambda *a, **k: None)


@pytest.fixture
def window() -> MainWindow:
    window = MainWindow(schedule_model=sample_model())
    window.show()
    return window


def count(window: MainWindow) -> int:
    return sum(len(window._schedule_model.all_assignments(day)) for day in Weekday)


class TestSnapshotHistory:
    def test_it_starts_empty(self):
        history = SnapshotHistory()
        assert history.can_undo is False
        assert history.can_redo is False

    def test_undo_returns_the_pushed_state(self):
        history = SnapshotHistory()
        history.push({"v": 1})

        assert history.undo({"v": 2}) == {"v": 1}
        assert history.can_redo is True

    def test_redo_returns_the_state_undone_from(self):
        history = SnapshotHistory()
        history.push({"v": 1})
        history.undo({"v": 2})

        assert history.redo({"v": 1}) == {"v": 2}

    def test_undo_on_an_empty_history_is_none(self):
        assert SnapshotHistory().undo({"v": 1}) is None

    def test_redo_on_an_empty_history_is_none(self):
        assert SnapshotHistory().redo({"v": 1}) is None

    def test_a_new_edit_abandons_the_redo_branch(self):
        history = SnapshotHistory()
        history.push({"v": 1})
        history.undo({"v": 2})
        assert history.can_redo is True

        history.push({"v": 3})
        assert history.can_redo is False

    def test_the_history_is_bounded(self):
        history = SnapshotHistory(limit=3)
        for i in range(10):
            history.push({"v": i})

        assert history.depth == (3, 0)
        assert history.undo({"v": 10}) == {"v": 9}

    def test_clear_empties_both_stacks(self):
        history = SnapshotHistory()
        history.push({"v": 1})
        history.undo({"v": 2})
        history.clear()

        assert history.depth == (0, 0)


class TestUndoInTheWindow:
    def test_undo_starts_disabled(self, window):
        assert window._act_undo.isEnabled() is False
        assert window._act_redo.isEnabled() is False

    def test_a_deletion_can_be_undone(self, window):
        first = window._schedule_model.all_assignments(Weekday.MONDAY)[0][0]
        before = count(window)

        window._on_assignment_deleted(Weekday.MONDAY, first)
        assert count(window) == before - 1

        window._on_undo()
        assert count(window) == before

    def test_undo_then_redo(self, window):
        first = window._schedule_model.all_assignments(Weekday.MONDAY)[0][0]
        window._on_assignment_deleted(Weekday.MONDAY, first)
        window._on_undo()
        window._on_redo()

        assert count(window) == 1

    def test_the_actions_track_availability(self, window):
        first = window._schedule_model.all_assignments(Weekday.MONDAY)[0][0]
        window._on_assignment_deleted(Weekday.MONDAY, first)
        assert (window._act_undo.isEnabled(), window._act_redo.isEnabled()) == (True, False)

        window._on_undo()
        assert (window._act_undo.isEnabled(), window._act_redo.isEnabled()) == (False, True)

    def test_several_edits_undo_in_order(self, window):
        for name in ("Cem", "Dana", "Eva"):
            window._on_employee_created(employee(name))
        assert len(window._schedule_model.all_employees()) == 5

        for _ in range(3):
            window._on_undo()
        assert len(window._schedule_model.all_employees()) == 2

    def test_a_rejected_edit_is_not_recorded(self, window):
        """Undo should always do something visible."""
        existing = window._schedule_model.all_assignments(Weekday.MONDAY)[0][1]
        window._on_assignment_created(Weekday.MONDAY, existing)  # duplicate: refused

        assert window._act_undo.isEnabled() is False

    def test_undo_restores_the_state_exactly(self, window):
        before = schedule_model_to_dict(window._schedule_model)
        window._on_employee_removed(0)
        window._on_undo()

        assert schedule_model_to_dict(window._schedule_model) == before

    def test_undoing_marks_the_document_dirty(self, window):
        first = window._schedule_model.all_assignments(Weekday.MONDAY)[0][0]
        window._on_assignment_deleted(Weekday.MONDAY, first)
        window._set_dirty(False)

        window._on_undo()
        assert window._dirty is True

    def test_a_new_file_clears_the_history(self, window):
        window._on_employee_created(employee("Cem"))
        window._set_dirty(False)
        window._on_file_new()

        assert window._act_undo.isEnabled() is False

    def test_undo_has_the_standard_shortcut(self, window):
        assert window._act_undo.shortcut() == QKeySequence(QKeySequence.StandardKey.Undo)
