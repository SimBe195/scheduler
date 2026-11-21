from collections.abc import Callable
from functools import partial

from PySide6.QtCore import QSize, Signal
from PySide6.QtGui import QAction, QKeySequence, QShortcut, Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..assignment import Assignment
from ..employee import Employee
from ..task import Task
from ..types import ID, Weekday
from ..views.time_header_widget import TimeHeaderWidget
from .employee_indicator import EmployeeIndicator
from .employee_timeline import EmployeeTimeline
from .schedule_widget import ScheduleWidget
from .warning_panel import FilterMenu

NEW_TASK_BUTTON_VERTICAL_MARGIN = 3
EMPLOYEE_TIMELINE_GAP = 6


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

        self._employee_indicator = EmployeeIndicator()

        self._employees: dict[ID, Employee] = {}
        self._current_employee_id: ID = -1
        self._hidden_employee_ids: set[ID] = set()
        self._tasks_by_day: dict[Weekday, dict[ID, Task]] = {day: {} for day in Weekday}
        self._hidden_task_ids: dict[Weekday, set[ID]] = {day: set() for day in Weekday}

        filter_row = QHBoxLayout()
        filter_row.addWidget(self._employee_indicator)
        filter_row.addSpacing(20)
        filter_row.addStretch(1)
        filter_row.addWidget(QLabel("Filter:"))
        self._employee_filter_button = QToolButton()
        self._employee_filter_button.setText("Mitarbeiter")
        self._employee_filter_button.setToolTip("Nur Zuteilungen der ausgewählten Mitarbeiter anzeigen")
        self._employee_filter_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self._employee_filter_menu = FilterMenu(self._employee_filter_button)
        self._employee_filter_button.setMenu(self._employee_filter_menu)
        filter_row.addWidget(self._employee_filter_button)

        self._task_filter_button = QToolButton()
        self._task_filter_button.setText("Aufgaben")
        self._task_filter_button.setToolTip("Nur ausgewählte Aufgaben im Zeitplan anzeigen")
        self._task_filter_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self._task_filter_menu = FilterMenu(self._task_filter_button)
        self._task_filter_button.setMenu(self._task_filter_menu)
        filter_row.addWidget(self._task_filter_button)

        self._reset_employee_filter_button = QPushButton("Zurücksetzen")
        self._reset_employee_filter_button.setToolTip("Alle Zeitplanfilter aufheben")
        self._reset_employee_filter_button.clicked.connect(self.clear_filters)
        self._reset_employee_filter_button.setEnabled(False)
        filter_row.addWidget(self._reset_employee_filter_button)
        self._layout.addLayout(filter_row)

        self._tabs = QTabWidget(self)
        self._tabs.setMinimumSize(QSize(400, 0))
        self._layout.addWidget(self._tabs)

        self._schedule_views = {}
        self._new_task_rows: dict[Weekday, QPushButton] = {}
        self._time_headers: dict[Weekday, TimeHeaderWidget] = {}
        self._employee_timelines: dict[Weekday, EmployeeTimeline] = {}

        for weekday in Weekday:
            tab = QWidget()

            tab_layout = QVBoxLayout()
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

            timeline = EmployeeTimeline(schedule_view)
            timeline.task_activated.connect(partial(self._jump_to_task, weekday))
            self._employee_timelines[weekday] = timeline

            new_task_row = self._build_new_task_row(weekday, header)
            self._new_task_rows[weekday] = new_task_row

            tab_layout.addWidget(header)
            tab_layout.addWidget(timeline)
            tab_layout.addSpacing(EMPLOYEE_TIMELINE_GAP)
            tab_layout.addWidget(schedule_scroll_area)

            tab.setLayout(tab_layout)
            self._tabs.addTab(tab, weekday.value)
            self._schedule_views[weekday] = schedule_view

        self._sync_new_task_row_widths()
        self._setup_shortcuts()
        self._rebuild_employee_filter_menu()
        self._rebuild_task_filter_menu()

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
        """Centre each "+" button above its task column."""
        for weekday, button in self._new_task_rows.items():
            label_width = self._schedule_views[weekday].row_label_width
            header = self._time_headers[weekday]
            inset = self._schedule_views[weekday].new_task_button_inset()
            height = max(18, header.maximumHeight() - 2 * NEW_TASK_BUTTON_VERTICAL_MARGIN)
            top = (header.maximumHeight() - height) // 2
            button.setGeometry(inset, top, label_width - 2 * inset, height)

    def _setup_shortcuts(self) -> None:
        """Ctrl+1..5 jump straight to a weekday."""
        self._day_shortcuts = []
        for index, weekday in enumerate(Weekday):
            shortcut = QShortcut(QKeySequence(f"Ctrl+{index + 1}"), self)
            shortcut.activated.connect(partial(self.show_day, weekday))
            self._day_shortcuts.append(shortcut)

    def show_day(self, weekday: Weekday) -> None:
        self._tabs.setCurrentIndex(list(Weekday).index(weekday))

    def expand_all_tasks(self) -> None:
        for view in self._schedule_views.values():
            view.expand_all_tasks()

    def get_current_day(self) -> Weekday:
        return list(Weekday)[self._tabs.currentIndex()]

    def _on_current_changed(self, current: int) -> None:
        self._rebuild_task_filter_menu()
        self.current_day_changed.emit(list(Weekday)[current])

    def _jump_to_task(self, weekday: Weekday, task_id: ID) -> None:
        if task_id not in self._tasks_by_day[weekday]:
            return
        self._set_task_hidden(weekday, task_id, False)
        if self._current_employee_id in self._hidden_employee_ids:
            self._set_employee_hidden(self._current_employee_id, False)
        self._schedule_views[weekday].scroll_to_task(task_id)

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
        employee = self._employees.get(self._current_employee_id)
        self._employee_indicator.set_employee(employee)
        for timeline in self._employee_timelines.values():
            timeline.set_employee(self._current_employee_id if employee is not None else None, employee)

    def set_employees(self, employees: list[tuple[ID, Employee]], update: bool = True) -> None:
        changed = dict(employees) != self._employees
        self._employees = dict(employees)
        if changed:
            self._hidden_employee_ids.intersection_update(self._employees)
            self._rebuild_employee_filter_menu()
        for weekday in Weekday:
            self._schedule_views[weekday].set_employees(employees, update=update)
            self._schedule_views[weekday].set_hidden_employee_ids(self._hidden_employee_ids)
        self._update_indicator()

    def _rebuild_employee_filter_menu(self) -> None:
        menu = self._employee_filter_menu
        menu.clear()
        menu.addAction("Alle").triggered.connect(lambda: self._set_all_employees_hidden(False))
        menu.addAction("Keine").triggered.connect(lambda: self._set_all_employees_hidden(True))
        menu.addSeparator()
        for employee_id, employee in self._employees.items():
            action = QAction(employee.name, menu)
            action.setCheckable(True)
            action.setChecked(employee_id not in self._hidden_employee_ids)
            action.triggered.connect(
                lambda checked, selected_id=employee_id: self._set_employee_hidden(selected_id, not checked)
            )
            menu.addAction(action)
        self._update_employee_filter_controls()

    def _update_employee_filter_controls(self) -> None:
        visible = len(self._employees) - len(self._hidden_employee_ids)
        total = len(self._employees)
        label = f"Mitarbeiter ({visible}/{total})" if self._hidden_employee_ids else "Mitarbeiter"
        self._employee_filter_button.setText(label)
        self._update_reset_filter_button()
        checkboxes = (action for action in self._employee_filter_menu.actions() if action.isCheckable())
        for employee_id, action in zip(self._employees, checkboxes):
            action.setChecked(employee_id not in self._hidden_employee_ids)

    def _apply_employee_filter(self) -> None:
        self._update_employee_filter_controls()
        for view in self._schedule_views.values():
            view.set_hidden_employee_ids(self._hidden_employee_ids)

    def _set_employee_hidden(self, employee_id: ID, hidden: bool) -> None:
        if hidden:
            self._hidden_employee_ids.add(employee_id)
        else:
            self._hidden_employee_ids.discard(employee_id)
        self._apply_employee_filter()

    def _set_all_employees_hidden(self, hidden: bool) -> None:
        self._hidden_employee_ids = set(self._employees) if hidden else set()
        self._apply_employee_filter()

    def clear_employee_filter(self) -> None:
        self._set_all_employees_hidden(False)

    def _rebuild_task_filter_menu(self) -> None:
        weekday = self.get_current_day()
        menu = self._task_filter_menu
        menu.clear()
        menu.addAction("Alle").triggered.connect(lambda: self._set_all_tasks_hidden(weekday, False))
        menu.addAction("Keine").triggered.connect(lambda: self._set_all_tasks_hidden(weekday, True))
        menu.addSeparator()
        for task_id, task in self._tasks_by_day[weekday].items():
            action = QAction(task.name, menu)
            action.setCheckable(True)
            action.setChecked(task_id not in self._hidden_task_ids[weekday])
            action.triggered.connect(
                lambda checked, selected_id=task_id: self._set_task_hidden(weekday, selected_id, not checked)
            )
            menu.addAction(action)
        self._update_task_filter_controls()

    def _update_task_filter_controls(self) -> None:
        weekday = self.get_current_day()
        hidden = self._hidden_task_ids[weekday]
        total = len(self._tasks_by_day[weekday])
        visible = total - len(hidden)
        label = f"Aufgaben ({visible}/{total})" if hidden else "Aufgaben"
        self._task_filter_button.setText(label)
        checkboxes = (action for action in self._task_filter_menu.actions() if action.isCheckable())
        for task_id, action in zip(self._tasks_by_day[weekday], checkboxes):
            action.setChecked(task_id not in hidden)
        self._update_reset_filter_button()

    def _update_reset_filter_button(self) -> None:
        weekday = self.get_current_day()
        self._reset_employee_filter_button.setEnabled(bool(self._hidden_employee_ids or self._hidden_task_ids[weekday]))

    def _apply_task_filter(self, weekday: Weekday) -> None:
        self._schedule_views[weekday].set_hidden_task_ids(self._hidden_task_ids[weekday])
        if weekday == self.get_current_day():
            self._update_task_filter_controls()

    def _set_task_hidden(self, weekday: Weekday, task_id: ID, hidden: bool) -> None:
        if hidden:
            self._hidden_task_ids[weekday].add(task_id)
        else:
            self._hidden_task_ids[weekday].discard(task_id)
        self._apply_task_filter(weekday)

    def _set_all_tasks_hidden(self, weekday: Weekday, hidden: bool) -> None:
        self._hidden_task_ids[weekday] = set(self._tasks_by_day[weekday]) if hidden else set()
        self._apply_task_filter(weekday)

    def clear_task_filter(self, weekday: Weekday | None = None) -> None:
        self._set_all_tasks_hidden(weekday or self.get_current_day(), False)

    def clear_filters(self) -> None:
        self.clear_employee_filter()
        self.clear_task_filter()

    def clear_all_filters(self) -> None:
        self.clear_employee_filter()
        for weekday in Weekday:
            self.clear_task_filter(weekday)

    def set_tasks(self, weekday: Weekday, tasks: list[tuple[ID, Task]], update: bool = True) -> None:
        changed = tasks != list(self._tasks_by_day[weekday].items())
        self._tasks_by_day[weekday] = dict(tasks)
        if changed:
            self._hidden_task_ids[weekday].intersection_update(self._tasks_by_day[weekday])
        self._schedule_views[weekday].set_tasks(tasks, update=update)
        self._employee_timelines[weekday].set_tasks(tasks)
        self._schedule_views[weekday].set_hidden_task_ids(self._hidden_task_ids[weekday])
        if changed and weekday == self.get_current_day():
            self._rebuild_task_filter_menu()

    def set_assignments(
        self,
        weekday: Weekday,
        assignments: list[tuple[ID, Assignment]],
        update: bool = True,
    ) -> None:
        self._schedule_views[weekday].set_assignments(assignments, update=update)
        self._employee_timelines[weekday].set_assignments(assignments)
