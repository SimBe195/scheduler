from collections.abc import Callable
from functools import partial

from PySide6.QtCore import QSize, Signal
from PySide6.QtGui import QKeySequence, QShortcut, Qt
from PySide6.QtWidgets import QFrame, QPushButton, QScrollArea, QTabWidget, QVBoxLayout, QWidget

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
    task_create_requested = Signal(Weekday)
    task_edit_requested = Signal(Weekday, ID)
    task_delete_requested = Signal(Weekday, ID)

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
        self._new_task_rows: dict[Weekday, QPushButton] = {}
        self._time_headers: dict[Weekday, TimeHeaderWidget] = {}

        for weekday in Weekday:
            tab = QWidget()

            tab_layout = QVBoxLayout()
            # No gap, so the ruler's tick marks meet the grid's vertical
            # time lines instead of leaving a break between them.
            tab_layout.setSpacing(0)

            schedule_view = ScheduleWidget()
            schedule_view.assignment_created.connect(self._on_assignment_created)
            schedule_view.assignment_edited.connect(self._on_assignment_edited)
            schedule_view.assignment_deleted.connect(self._on_assignment_deleted)
            schedule_view.tasks_reordered.connect(self._on_tasks_reordered)
            schedule_view.task_edit_requested.connect(partial(self.task_edit_requested.emit, weekday))
            schedule_view.task_delete_requested.connect(partial(self.task_delete_requested.emit, weekday))
            schedule_view.geometry_changed.connect(self._sync_new_task_row_widths)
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
            self._time_headers[weekday] = header

            # Lives in the ruler's empty left corner, above the task name
            # column. A row of its own would have broken the vertical time
            # lines running from the ruler down into the grid, and cost
            # height the schedule wants.
            new_task_row = self._build_new_task_row(weekday, header)
            self._new_task_rows[weekday] = new_task_row

            tab_layout.addWidget(header)
            tab_layout.addWidget(schedule_scroll_area)

            tab.setLayout(tab_layout)
            self._tabs.addTab(tab, weekday.value)
            self._schedule_views[weekday] = schedule_view

        self._sync_new_task_row_widths()
        self._setup_shortcuts()

        self._tabs.setCurrentIndex(0)
        self._tabs.currentChanged.connect(self._on_current_changed)

    def _build_new_task_row(self, weekday: Weekday, header: TimeHeaderWidget) -> QPushButton:
        button = QPushButton("+", header)
        button.setToolTip("Neue Aufgabe anlegen")
        button.setFlat(True)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setStyleSheet(
            """
            QPushButton {
                background-color: palette(midlight);
                border: 1px solid palette(mid);
                border-radius: 4px;
                color: palette(text);
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: palette(light);
            }
            QPushButton:pressed {
                background-color: palette(mid);
            }
            """
        )
        button.clicked.connect(partial(self.task_create_requested.emit, weekday))
        return button

    def _sync_new_task_row_widths(self) -> None:
        """Centre each "+" button in the ruler corner above its task column.

        A bound method of this panel rather than a per-button closure, so
        Qt drops the connection with the panel instead of firing at a
        button whose C++ object is already gone.
        """
        for weekday, button in self._new_task_rows.items():
            label_width = self._schedule_views[weekday].row_label_width
            header = self._time_headers[weekday]
            inset = self._schedule_views[weekday].new_task_button_inset()
            # Fills the corner vertically: the insets exist to clear the
            # overhanging time label, which is a horizontal problem only.
            button.setGeometry(inset, 0, label_width - 2 * inset, header.maximumHeight())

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
