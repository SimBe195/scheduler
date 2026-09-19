from collections.abc import Callable
from functools import partial

from PySide6.QtCore import QSize, Signal
from PySide6.QtGui import QKeySequence, QShortcut, Qt
from PySide6.QtWidgets import QFrame, QScrollArea, QTabWidget, QVBoxLayout, QWidget

from ..assignment import Assignment
from ..employee import Employee
from ..task import Task
from ..types import ID, Weekday
from ..views.time_header_widget import TimeHeaderWidget
from .employee_indicator import EmployeeIndicator
from .schedule_widget import ScheduleWidget


class DaySelectionPanel(QWidget):
    current_day_changed = Signal(Weekday)
    assignment_created = Signal(Weekday, Assignment)
    assignment_edited = Signal(Weekday, ID, Assignment)
    assignment_deleted = Signal(Weekday, ID)
    tasks_reordered = Signal(Weekday, list)
    assignments_reordered = Signal(Weekday, list)
    employee_required = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self._layout = QVBoxLayout()
        self.setLayout(self._layout)

        # Directly above the grid, so the assigning mode is visible where the
        # assigning happens.
        self._employee_indicator = EmployeeIndicator()
        self._layout.addWidget(self._employee_indicator)

        self._employees: dict[ID, Employee] = {}
        self._current_employee_id: ID = -1

        self._tabs = QTabWidget(self)
        # A wide floor here would freeze the surrounding splitters; the
        # schedule widget carries its own sensible minimum.
        self._tabs.setMinimumSize(QSize(400, 0))
        self._layout.addWidget(self._tabs)

        self._schedule_views = {}

        for weekday in Weekday:
            tab = QWidget()

            tab_layout = QVBoxLayout()

            schedule_view = ScheduleWidget()
            schedule_view.assignment_created.connect(self._on_assignment_created)
            schedule_view.assignment_edited.connect(self._on_assignment_edited)
            schedule_view.assignment_deleted.connect(self._on_assignment_deleted)
            schedule_view.tasks_reordered.connect(self._on_tasks_reordered)
            schedule_view.assignments_reordered.connect(self._on_assignments_reordered)
            schedule_view.employee_required.connect(self.employee_required)

            schedule_scroll_area = QScrollArea()
            schedule_scroll_area.setWidgetResizable(True)
            schedule_scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            schedule_scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
            schedule_scroll_area.setFrameShape(QFrame.Shape.NoFrame)
            schedule_scroll_area.setWidget(schedule_view)
            schedule_view.set_scroll_area(schedule_scroll_area)

            header = TimeHeaderWidget(schedule_view)

            tab_layout.addWidget(header)
            tab_layout.addWidget(schedule_scroll_area)

            tab.setLayout(tab_layout)
            self._tabs.addTab(tab, weekday.value)
            self._schedule_views[weekday] = schedule_view

        self._setup_shortcuts()

        self._tabs.setCurrentIndex(0)
        self._tabs.currentChanged.connect(self._on_current_changed)

    def _setup_shortcuts(self) -> None:
        """Ctrl+1..5 jump straight to a weekday."""
        self._day_shortcuts = []
        for index, weekday in enumerate(Weekday):
            shortcut = QShortcut(QKeySequence(f"Ctrl+{index + 1}"), self)
            shortcut.activated.connect(partial(self.show_day, weekday))
            self._day_shortcuts.append(shortcut)

    def show_day(self, weekday: Weekday) -> None:
        self._tabs.setCurrentIndex(list(Weekday).index(weekday))

    def get_current_day(self) -> Weekday:
        return list(Weekday)[self._tabs.currentIndex()]

    def _on_current_changed(self, current: int) -> None:
        self.current_day_changed.emit(list(Weekday)[current])

    def _on_assignment_created(self, assignment: Assignment) -> None:
        self.assignment_created.emit(self.get_current_day(), assignment)

    def _on_assignment_edited(self, assignment_id: ID, assignment: Assignment) -> None:
        self.assignment_edited.emit(self.get_current_day(), assignment_id, assignment)

    def _on_assignment_deleted(self, assignment_id: ID) -> None:
        self.assignment_deleted.emit(self.get_current_day(), assignment_id)

    def _on_tasks_reordered(self, task_order: list[ID]) -> None:
        self.tasks_reordered.emit(self.get_current_day(), task_order)

    def _on_assignments_reordered(self, assignment_order: list[ID]) -> None:
        self.assignments_reordered.emit(self.get_current_day(), assignment_order)

    def set_placement_validator(self, assignment_error: Callable[[Weekday, ID | None, Assignment], str | None]) -> None:
        """Give each day's grid a validity check bound to that weekday."""
        for weekday, view in self._schedule_views.items():
            view.set_placement_validator(partial(assignment_error, weekday))

    def set_current_employee(self, employee_id: ID) -> None:
        self._current_employee_id = employee_id
        for view in self._schedule_views.values():
            view.set_current_employee_id(employee_id)
        self._update_indicator()

    def _update_indicator(self) -> None:
        self._employee_indicator.set_employee(self._employees.get(self._current_employee_id))

    def set_employees(self, employees: list[tuple[ID, Employee]], update: bool = True) -> None:
        self._employees = dict(employees)
        for weekday in Weekday:
            self._schedule_views[weekday].set_employees(employees, update=update)
        self._update_indicator()

    def set_tasks(self, weekday: Weekday, tasks: list[tuple[ID, Task]], update: bool = True) -> None:
        self._schedule_views[weekday].set_tasks(tasks, update=update)

    def set_assignments(
        self,
        weekday: Weekday,
        assignments: list[tuple[ID, Assignment]],
        update: bool = True,
    ) -> None:
        self._schedule_views[weekday].set_assignments(assignments, update=update)
