"""Integration tests for the window-level file and edit handling.

Modal dialogs are stubbed out; what is under test is what MainWindow does to
the model and to files on disk.
"""

import json

import pytest
from PySide6.QtWidgets import QApplication, QDialog

from src.io.serialize import schedule_model_to_dict
from src.schedule_model import ScheduleModel
from src.types import Weekday
from src.views.main_window import MainWindow

from .conftest import assignment, employee, slot, span, task


@pytest.fixture(autouse=True)
def _silence_dialogs(monkeypatch):
    """No test here should ever pop a modal box."""
    for name in ("critical", "warning", "information", "question"):
        monkeypatch.setattr(f"src.views.main_window.QMessageBox.{name}", lambda *args, **kwargs: None)


@pytest.fixture
def populated_model() -> ScheduleModel:
    model = ScheduleModel()
    model.add_employee(employee("Anna"))
    model.add_employee(employee("Ben"))
    model.add_task(Weekday.MONDAY, task("Kasse", [slot("08:00", "16:00", 1, 1)]))
    model.add_assignment(Weekday.MONDAY, assignment(0, 0, "09:00", "10:00"))
    return model


@pytest.fixture
def window(populated_model) -> MainWindow:
    return MainWindow(schedule_model=populated_model)


class TestEmployeeActions:
    def test_add_button_stays_at_top_and_fits_on_first_show(self, window):
        panel = window._employee_panel
        for index in range(30):
            window._schedule_model.add_employee(employee(f"Person {index}"))
        window._refresh_employee_panel()
        window.resize(900, 400)
        window.show()
        QApplication.processEvents()

        button = panel._add_button
        assert button.isVisible()
        assert button.text() == "+"
        assert button.width() >= button.sizeHint().width()
        assert button.x() >= 0
        assert button.x() + button.width() <= panel._list_frame.width()
        assert button.y() + button.height() <= panel._employee_list.y()

        scrollbar = panel._employee_list.verticalScrollBar()
        assert scrollbar.maximum() > 0
        scrollbar.setValue(scrollbar.maximum())
        QApplication.processEvents()
        assert button.isVisible()
        assert button.y() + button.height() <= panel._employee_list.y()

    def test_add_row_and_menu_bar_both_create_employees(self, window, monkeypatch):
        monkeypatch.setattr("src.views.employee_panel.NewEmployeeDialog.exec", lambda self: QDialog.DialogCode.Accepted)
        monkeypatch.setattr("src.views.employee_panel.NewEmployeeDialog.get_employee", lambda self: employee("Clara"))

        window._employee_panel._add_button.click()
        window._act_new_employee.trigger()

        assert [person.name for _, person in window._schedule_model.all_employees()] == [
            "Anna",
            "Ben",
            "Clara",
            "Clara",
        ]

    def test_edit_and_remove_menu_actions_follow_selection(self, window, monkeypatch):
        assert not window._act_edit_employee.isEnabled()
        assert not window._act_remove_employee.isEnabled()

        window._employee_panel._employee_list.setCurrentRow(0)
        assert window._act_edit_employee.isEnabled()
        assert window._act_remove_employee.isEnabled()

        monkeypatch.setattr("src.views.employee_panel.NewEmployeeDialog.exec", lambda self: QDialog.DialogCode.Accepted)
        monkeypatch.setattr("src.views.employee_panel.NewEmployeeDialog.get_employee", lambda self: employee("Anja"))
        window._act_edit_employee.trigger()
        assert window._schedule_model.employee_manager.get(0).name == "Anja"

        monkeypatch.setattr("src.views.employee_panel.confirm", lambda *args: True)
        window._act_remove_employee.trigger()
        assert [person.name for _, person in window._schedule_model.all_employees()] == ["Ben"]


class TestSaving:
    def test_saving_writes_loadable_json(self, window, tmp_path):
        out = tmp_path / "plan.json"
        assert window._save_to_path(out) is True

        data = json.loads(out.read_text(encoding="utf-8"))
        assert data == schedule_model_to_dict(window._schedule_model)

    def test_saving_clears_the_dirty_flag(self, window, tmp_path):
        window._set_dirty(True)
        window._save_to_path(tmp_path / "plan.json")
        assert window._dirty is False

    def test_a_failed_save_leaves_the_previous_file_intact(self, window, tmp_path, monkeypatch):
        """The save writes to a temp file and renames, so a failure mid-write
        cannot truncate the file that is already there."""
        out = tmp_path / "plan.json"
        window._save_to_path(out)
        good_contents = out.read_text(encoding="utf-8")

        def boom(*args, **kwargs):
            raise OSError("disk full")

        monkeypatch.setattr("src.views.main_window.json.dump", boom)
        assert window._save_to_path(out) is False
        assert out.read_text(encoding="utf-8") == good_contents

    def test_a_failed_save_leaves_no_temp_files_behind(self, window, tmp_path, monkeypatch):
        out = tmp_path / "plan.json"
        monkeypatch.setattr("src.views.main_window.json.dump", lambda *a, **k: (_ for _ in ()).throw(OSError("nope")))
        window._save_to_path(out)

        assert list(tmp_path.iterdir()) == []

    def test_a_failed_save_keeps_the_document_dirty(self, window, tmp_path, monkeypatch):
        window._set_dirty(True)
        monkeypatch.setattr("src.views.main_window.json.dump", lambda *a, **k: (_ for _ in ()).throw(OSError("nope")))
        window._save_to_path(tmp_path / "plan.json")

        assert window._dirty is True

    def test_failed_save_as_keeps_the_previous_save_target(self, window, tmp_path, monkeypatch):
        previous = tmp_path / "previous.json"
        requested = tmp_path / "requested.json"
        window._current_path = previous
        monkeypatch.setattr(
            "src.views.main_window.QFileDialog.getSaveFileName",
            lambda *args, **kwargs: (str(requested), ""),
        )
        monkeypatch.setattr(window, "_save_to_path", lambda path: False)

        assert window._on_file_save_as() is False
        assert window._current_path == previous

    def test_successful_save_as_updates_the_save_target(self, window, tmp_path, monkeypatch):
        requested = tmp_path / "requested.json"
        monkeypatch.setattr(
            "src.views.main_window.QFileDialog.getSaveFileName",
            lambda *args, **kwargs: (str(requested), ""),
        )

        assert window._on_file_save_as() is True
        assert window._current_path == requested


class TestOpening:
    def _open(self, window, monkeypatch, path):
        monkeypatch.setattr(
            "src.views.main_window.QFileDialog.getOpenFileName", lambda *args, **kwargs: (str(path), "")
        )
        window._on_file_open()

    def test_opening_a_valid_file_replaces_the_model(self, window, tmp_path, monkeypatch):
        other = ScheduleModel()
        other.add_employee(employee("Clara"))
        path = tmp_path / "other.json"
        path.write_text(json.dumps(schedule_model_to_dict(other)), encoding="utf-8")

        self._open(window, monkeypatch, path)

        assert [e.name for _, e in window._schedule_model.all_employees()] == ["Clara"]
        assert window._current_path == path
        assert window._dirty is False

    def test_a_malformed_file_leaves_the_open_schedule_alone(self, window, tmp_path, monkeypatch):
        before = schedule_model_to_dict(window._schedule_model)
        path = tmp_path / "broken.json"
        path.write_text(json.dumps({"employees": [], "something_else": {}}), encoding="utf-8")

        self._open(window, monkeypatch, path)

        assert schedule_model_to_dict(window._schedule_model) == before

    def test_a_malformed_file_does_not_become_the_save_target(self, window, tmp_path, monkeypatch):
        path = tmp_path / "broken.json"
        path.write_text(json.dumps({"nope": True}), encoding="utf-8")

        self._open(window, monkeypatch, path)

        assert window._current_path != path

    def test_invalid_json_leaves_the_open_schedule_alone(self, window, tmp_path, monkeypatch):
        before = schedule_model_to_dict(window._schedule_model)
        path = tmp_path / "garbage.json"
        path.write_text("{not json at all", encoding="utf-8")

        self._open(window, monkeypatch, path)

        assert schedule_model_to_dict(window._schedule_model) == before

    def test_a_missing_file_is_handled(self, window, tmp_path, monkeypatch):
        before = schedule_model_to_dict(window._schedule_model)
        self._open(window, monkeypatch, tmp_path / "does_not_exist.json")
        assert schedule_model_to_dict(window._schedule_model) == before

    def test_a_save_after_a_round_trip_is_stable(self, window, tmp_path, monkeypatch):
        path = tmp_path / "plan.json"
        window._save_to_path(path)
        original = path.read_text(encoding="utf-8")

        self._open(window, monkeypatch, path)
        window._save_to_path(path)

        assert path.read_text(encoding="utf-8") == original


class TestAssignmentEditing:
    def test_a_valid_edit_is_applied(self, window):
        window._on_assignment_edited(Weekday.MONDAY, 0, assignment(0, 0, "09:00", "11:00"))

        stored = window._schedule_model.get_daily_schedule(Weekday.MONDAY).assignment_manager.get(0)
        assert stored.timespan == span("09:00", "11:00")
        assert window._dirty is True

    def test_a_rejected_edit_keeps_the_original(self, window):
        """max_people is 1, so extending over Ben's assignment must fail - and
        must not delete Anna's assignment in the process."""
        window._schedule_model.add_assignment(Weekday.MONDAY, assignment(1, 0, "11:00", "12:00"))

        window._on_assignment_edited(Weekday.MONDAY, 0, assignment(0, 0, "09:00", "13:00"))

        stored = window._schedule_model.get_daily_schedule(Weekday.MONDAY).assignment_manager.get(0)
        assert stored.timespan == span("09:00", "10:00")
        assert len(window._schedule_model.all_assignments(Weekday.MONDAY)) == 2

    def test_a_rejected_creation_does_not_change_anything(self, window):
        before = len(window._schedule_model.all_assignments(Weekday.MONDAY))
        window._on_assignment_created(Weekday.MONDAY, assignment(1, 0, "09:00", "10:00"))
        assert len(window._schedule_model.all_assignments(Weekday.MONDAY)) == before

    def test_deleting_removes_the_assignment(self, window):
        window._on_assignment_deleted(Weekday.MONDAY, 0)
        assert window._schedule_model.all_assignments(Weekday.MONDAY) == []


class TestNewFile:
    def test_new_clears_the_model_and_the_path(self, window, tmp_path):
        window._current_path = tmp_path / "plan.json"
        window._set_dirty(False)

        window._on_file_new()

        assert window._schedule_model.all_employees() == []
        assert window._current_path is None
        assert window._dirty is False


class TestDirtyState:
    def test_the_title_marks_unsaved_changes(self, window):
        window._set_dirty(True)
        assert window.windowTitle().endswith("*")

        window._set_dirty(False)
        assert not window.windowTitle().endswith("*")


def test_resizing_does_not_rebuild_the_model_views(window, monkeypatch):
    calls = []
    monkeypatch.setattr(window, "_refresh", lambda *args, **kwargs: calls.append(True))

    window.resize(900, 600)
    window.resize(1000, 700)

    assert calls == []
