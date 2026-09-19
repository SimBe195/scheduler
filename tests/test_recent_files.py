"""The recently-opened files remembered in QSettings."""

import json

import pytest

from src.io.serialize import schedule_model_to_dict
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


class TestRecentFiles:
    def test_saving_remembers_the_file(self, window, tmp_path):
        path = tmp_path / "plan.json"
        window._save_to_path(path)

        assert window._recent_files() == [path]

    def test_opening_remembers_the_file(self, window, tmp_path):
        path = tmp_path / "plan.json"
        path.write_text(json.dumps(schedule_model_to_dict(sample_model())), encoding="utf-8")

        window._open_path(path)
        assert path in window._recent_files()

    def test_the_newest_comes_first(self, window, tmp_path):
        first, second = tmp_path / "a.json", tmp_path / "b.json"
        window._save_to_path(first)
        window._save_to_path(second)

        assert window._recent_files() == [second, first]

    def test_a_repeat_is_moved_up_not_duplicated(self, window, tmp_path):
        first, second = tmp_path / "a.json", tmp_path / "b.json"
        window._save_to_path(first)
        window._save_to_path(second)
        window._save_to_path(first)

        assert window._recent_files() == [first, second]

    def test_files_that_no_longer_exist_are_dropped(self, window, tmp_path):
        path = tmp_path / "gone.json"
        window._save_to_path(path)
        path.unlink()

        assert window._recent_files() == []

    def test_the_list_is_bounded(self, window, tmp_path):
        from src.views.main_window import MAX_RECENT_FILES

        for index in range(MAX_RECENT_FILES + 4):
            window._save_to_path(tmp_path / f"plan{index}.json")

        assert len(window._recent_files()) == MAX_RECENT_FILES

    def test_the_menu_lists_them(self, window, tmp_path):
        window._save_to_path(tmp_path / "plan.json")

        assert [a.text() for a in window._recent_menu.actions()] == ["plan.json"]
        assert window._recent_menu.isEnabled()

    def test_the_menu_is_disabled_when_empty(self, window):
        assert window._recent_menu.isEnabled() is False

    def test_a_failed_open_does_not_remember_the_file(self, window, tmp_path):
        path = tmp_path / "broken.json"
        path.write_text("{not json", encoding="utf-8")

        window._open_path(path)
        assert window._recent_files() == []
