"""Shared fixtures and builders.

Qt needs a running application instance before QFont/QFontMetrics/QWidget can
be constructed, so everything runs against the offscreen platform plugin. No
display is required.
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QTime
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication

from src.assignment import Assignment
from src.employee import Employee
from src.schedule_model import ScheduleModel
from src.task import Task
from src.timespan import GroupTimespan, Timespan
from src.types import Weekday


@pytest.fixture(scope="session")
def qt_app():
    app = QApplication.instance() or QApplication([])
    yield app


@pytest.fixture(autouse=True)
def _require_qt_app(qt_app):
    """Every test in this suite touches Qt types, so pull the app in always."""
    return qt_app


@pytest.fixture(autouse=True)
def _isolated_settings(tmp_path, monkeypatch, qt_app):
    """Never let a test write to the real user configuration.

    MainWindow remembers recently opened files and the export dialog remembers
    its selection, both through QSettings.
    """
    from PySide6.QtCore import QSettings

    from src.views.employee_export_dialog import EmployeeExportDialog
    from src.views.main_window import MainWindow

    path = str(tmp_path / "settings.ini")

    def settings() -> QSettings:
        return QSettings(path, QSettings.Format.IniFormat)

    monkeypatch.setattr(EmployeeExportDialog, "_settings", classmethod(lambda cls: settings()))
    monkeypatch.setattr(MainWindow, "_settings", staticmethod(settings))


def time(text: str) -> QTime:
    hours, minutes = text.split(":")
    return QTime(int(hours), int(minutes))


def span(start: str, end: str) -> Timespan:
    return Timespan(time(start), time(end))


def slot(start: str, end: str, min_people: int = 0, max_people: int = 5) -> GroupTimespan:
    return GroupTimespan(time(start), time(end), min_people, max_people)


def employee(name: str = "Anna", hours: float = 10, color: str = "red") -> Employee:
    return Employee(name=name, total_minutes=int(hours * 60), color=QColor(color))


def task(name: str = "Kasse", slots: list[GroupTimespan] | None = None) -> Task:
    return Task(name=name, slots=list(slots) if slots is not None else [slot("08:00", "16:00")])


def assignment(employee_id: int, task_id: int, start: str, end: str, note: str = "") -> Assignment:
    return Assignment(employee_id=employee_id, task_id=task_id, timespan=span(start, end), note=note)


def sample_model() -> ScheduleModel:
    """Two employees and a Monday task with an assignment each."""
    schedule_model = ScheduleModel()
    schedule_model.add_employee(employee("Anna"))
    schedule_model.add_employee(employee("Ben"))
    schedule_model.add_task(Weekday.MONDAY, task("Kasse", [slot("08:00", "16:00", 0, 3)]))
    schedule_model.add_assignment(Weekday.MONDAY, assignment(0, 0, "09:00", "12:00"))
    schedule_model.add_assignment(Weekday.MONDAY, assignment(1, 0, "12:00", "15:00"))
    return schedule_model


@pytest.fixture
def model() -> ScheduleModel:
    """A model with one employee and one Monday task spanning 08:00-16:00."""
    schedule_model = ScheduleModel()
    schedule_model.add_employee(employee())
    schedule_model.add_task(Weekday.MONDAY, task())
    return schedule_model


@pytest.fixture
def monday(model) -> object:
    return model.get_daily_schedule(Weekday.MONDAY)
