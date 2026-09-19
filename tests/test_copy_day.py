"""Copying one weekday's tasks and assignments onto other weekdays."""

import pytest

from src.io.serialize import schedule_model_to_dict
from src.types import Weekday
from src.views.copy_day_dialog import CopyDayDialog
from src.views.main_window import MainWindow

from .conftest import assignment, sample_model, slot, task


@pytest.fixture(autouse=True)
def _silence_dialogs(monkeypatch):
    for name in ("critical", "warning", "information", "question"):
        monkeypatch.setattr(f"src.views.main_window.QMessageBox.{name}", lambda *a, **k: None)


@pytest.fixture
def window() -> MainWindow:
    window = MainWindow(schedule_model=sample_model())
    window.show()
    return window


class TestCopyDay:
    def test_a_day_is_copied_with_its_tasks(self):
        model = sample_model()
        copied = model.copy_day(Weekday.MONDAY, [Weekday.FRIDAY])

        assert copied == 2
        assert [t.name for _, t in model.all_tasks(Weekday.FRIDAY)] == ["Kasse"]
        assert len(model.all_assignments(Weekday.FRIDAY)) == 2

    def test_the_copy_matches_the_source(self):
        model = sample_model()
        model.copy_day(Weekday.MONDAY, [Weekday.FRIDAY])

        def content(day):
            return [(a.employee_id, a.timespan, a.note) for _, a in model.all_assignments(day)]

        assert content(Weekday.FRIDAY) == content(Weekday.MONDAY)

    def test_the_target_is_replaced_not_merged(self):
        model = sample_model()
        model.add_task(Weekday.FRIDAY, task("Altlast", [slot("08:00", "16:00", 0, 3)]))
        model.add_assignment(Weekday.FRIDAY, assignment(0, 0, "08:00", "09:00"))

        model.copy_day(Weekday.MONDAY, [Weekday.FRIDAY])

        assert [t.name for _, t in model.all_tasks(Weekday.FRIDAY)] == ["Kasse"]
        assert len(model.all_assignments(Weekday.FRIDAY)) == 2

    def test_several_targets_at_once(self):
        model = sample_model()
        copied = model.copy_day(Weekday.MONDAY, [Weekday.WEDNESDAY, Weekday.FRIDAY])

        assert copied == 4
        assert len(model.all_assignments(Weekday.WEDNESDAY)) == 2
        assert len(model.all_assignments(Weekday.FRIDAY)) == 2

    def test_copying_onto_itself_does_nothing(self):
        model = sample_model()
        before = schedule_model_to_dict(model)

        assert model.copy_day(Weekday.MONDAY, [Weekday.MONDAY]) == 0
        assert schedule_model_to_dict(model) == before

    def test_the_copied_slots_are_independent(self):
        """A shared slot object would let one day's edit change another."""
        model = sample_model()
        model.copy_day(Weekday.MONDAY, [Weekday.FRIDAY])

        monday_slot = model.all_tasks(Weekday.MONDAY)[0][1].slots[0]
        friday_slot = model.all_tasks(Weekday.FRIDAY)[0][1].slots[0]

        assert monday_slot is not friday_slot
        assert monday_slot.start == friday_slot.start

    def test_an_empty_source_clears_the_target(self):
        model = sample_model()
        model.copy_day(Weekday.TUESDAY, [Weekday.MONDAY])

        assert model.all_assignments(Weekday.MONDAY) == []
        assert model.all_tasks(Weekday.MONDAY) == []

    def test_copying_is_undoable(self, window, monkeypatch):
        class FakeDialog:
            def __init__(self, **kwargs):
                pass

            def exec(self):
                from PySide6.QtWidgets import QDialog

                return QDialog.DialogCode.Accepted

            def source_day(self):
                return Weekday.MONDAY

            def target_days(self):
                return [Weekday.FRIDAY]

        monkeypatch.setattr("src.views.main_window.CopyDayDialog", FakeDialog)
        monkeypatch.setattr("src.views.main_window.confirm", lambda *a, **k: True)

        window._on_copy_day()
        assert len(window._schedule_model.all_assignments(Weekday.FRIDAY)) == 2

        window._on_undo()
        assert window._schedule_model.all_assignments(Weekday.FRIDAY) == []


class TestCopyDayDialog:
    def test_it_opens_on_the_current_day(self):
        dialog = CopyDayDialog(current_day=Weekday.WEDNESDAY)
        assert dialog.source_day() is Weekday.WEDNESDAY

    def test_the_source_cannot_be_a_target(self):
        dialog = CopyDayDialog(current_day=Weekday.MONDAY)
        disabled = [weekday for weekday, box in dialog._target_checkboxes if not box.isEnabled()]

        assert disabled == [Weekday.MONDAY]

    def test_changing_the_source_moves_the_block(self):
        dialog = CopyDayDialog(current_day=Weekday.MONDAY)
        dialog._source_input.setCurrentIndex(list(Weekday).index(Weekday.FRIDAY))

        disabled = [weekday for weekday, box in dialog._target_checkboxes if not box.isEnabled()]
        assert disabled == [Weekday.FRIDAY]

    def test_ok_needs_a_target(self):
        dialog = CopyDayDialog(current_day=Weekday.MONDAY)
        assert dialog._ok_button.isEnabled() is False

        dict(dialog._target_checkboxes)[Weekday.TUESDAY].setChecked(True)
        assert dialog._ok_button.isEnabled() is True
        assert dialog.target_days() == [Weekday.TUESDAY]

    def test_switching_source_unchecks_it_as_a_target(self):
        dialog = CopyDayDialog(current_day=Weekday.MONDAY)
        dict(dialog._target_checkboxes)[Weekday.FRIDAY].setChecked(True)

        dialog._source_input.setCurrentIndex(list(Weekday).index(Weekday.FRIDAY))
        assert dialog.target_days() == []
