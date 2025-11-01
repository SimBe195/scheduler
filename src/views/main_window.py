import functools

from PySide6.QtCore import QMetaObject, QRect, QSize, Qt, QTime
from PySide6.QtGui import (
    QColor,
    QFont,
)
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenuBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpacerItem,
    QStatusBar,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from src.assignment import Assignment
from src.employee import employee_color
from src.schedule_model import ScheduleModel
from src.timespan import Timespan
from src.types import ID, Weekday
from .task_picker_dialog import TaskPickerDialog
from src.warnings import SEVERITY_MAP, Severity
from .time_header_widget import TimeHeaderWidget
from .new_task_dialog import NewTaskDialog

from .employee_item_widget import EmployeeItemWidget
from .new_employee_dialog import NewEmployeeDialog
from .schedule_widget import ScheduleWidget

WIDTH = 1368
HEIGHT = 862


class MainWindow(QMainWindow):
    def __init__(self, schedule_model: ScheduleModel):
        super().__init__()

        self._schedule_model = schedule_model

        self._setup_ui()
        self._translate_ui()
        self._connect_signals()

        self.refresh_warnings()
        self.refresh_all_views()

    def _setup_ui(self):
        self.resize(WIDTH, HEIGHT)

        self._centralwidget = QWidget(self)
        self._verticalLayout = QVBoxLayout(self._centralwidget)

        self._setup_top_panel()

        self._main_layout = QHBoxLayout()
        self._setup_employee_panel()
        self._setup_schedule_panel()
        self._setup_warning_panel()
        self._verticalLayout.addLayout(self._main_layout)

        self.setCentralWidget(self._centralwidget)
        self._menubar = QMenuBar(self)
        self._menubar.setGeometry(QRect(0, 0, WIDTH, 27))
        self.setMenuBar(self._menubar)
        self._statusbar = QStatusBar(self)
        self.setStatusBar(self._statusbar)

        QMetaObject.connectSlotsByName(self)

    def _setup_top_panel(self) -> None:
        self._top_layout = QHBoxLayout()

        self._title_label = QLabel(self._centralwidget)
        font = QFont()
        font.setPointSize(22)
        self._title_label.setFont(font)
        self._top_layout.addWidget(self._title_label)

        self._top_spacer = QSpacerItem(40, 20, hData=QSizePolicy.Policy.Expanding, vData=QSizePolicy.Policy.Minimum)
        self._top_layout.addItem(self._top_spacer)

        self._top_button_layout = QHBoxLayout()
        self._create_task_button = QPushButton(self._centralwidget)
        self._top_button_layout.addWidget(self._create_task_button)

        self._modify_task_button = QPushButton(self._centralwidget)
        self._top_button_layout.addWidget(self._modify_task_button)

        self._remove_task_button = QPushButton(self._centralwidget)
        self._top_button_layout.addWidget(self._remove_task_button)

        self._top_layout.addLayout(self._top_button_layout)

        self._verticalLayout.addLayout(self._top_layout)

    def _setup_employee_panel(self) -> None:
        self._employee_layout = QVBoxLayout()
        self._employee_layout.setSizeConstraint(QLayout.SizeConstraint.SetMaximumSize)

        self._employee_header_layout = QHBoxLayout()
        self._employee_header_layout.setSizeConstraint(QLayout.SizeConstraint.SetMaximumSize)

        self._employee_layout.addLayout(self._employee_header_layout)

        self._employee_label = QLabel(self._centralwidget)
        self._employee_label.setMaximumSize(QSize(16777215, 16777215))
        font1 = QFont()
        font1.setPointSize(16)
        self._employee_label.setFont(font1)

        self._employee_header_layout.addWidget(self._employee_label)

        self._create_employee_button = QPushButton(self._centralwidget)
        self._create_employee_button.setFlat(False)
        self._create_employee_button.setMaximumSize(QSize(25, 25))

        self._employee_header_layout.addWidget(self._create_employee_button)

        self._remove_employee_button = QPushButton(self._centralwidget)
        self._remove_employee_button.setFlat(False)
        self._remove_employee_button.setMaximumSize(QSize(25, 25))
        self._remove_employee_button.setEnabled(False)

        self._employee_header_layout.addWidget(self._remove_employee_button)

        self._employee_list = QListWidget(self._centralwidget)
        sizePolicy = QSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Expanding)
        sizePolicy.setHorizontalStretch(0)
        sizePolicy.setVerticalStretch(0)
        sizePolicy.setHeightForWidth(self._employee_list.sizePolicy().hasHeightForWidth())
        self._employee_list.setSizePolicy(sizePolicy)
        self._employee_list.setMinimumWidth(250)
        self._employee_list.setMaximumSize(QSize(16777215, 16777215))
        self._employee_list.itemSelectionChanged.connect(
            lambda: self._remove_employee_button.setEnabled(len(self._employee_list.selectedItems()) > 0)
        )

        self._employee_layout.addWidget(self._employee_list)

        self._main_layout.addLayout(self._employee_layout)

    def _setup_warning_panel(self) -> None:
        self._warning_layout = QVBoxLayout()
        self._warning_label = QLabel(self._centralwidget)

        self._warning_layout.addWidget(self._warning_label)

        self._warning_list = QListWidget(self._centralwidget)
        sizePolicy1 = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        sizePolicy1.setHorizontalStretch(0)
        sizePolicy1.setVerticalStretch(0)
        sizePolicy1.setHeightForWidth(self._warning_list.sizePolicy().hasHeightForWidth())
        self._warning_list.setSelectionMode(QListWidget.SelectionMode.NoSelection)
        self._warning_list.setSizePolicy(sizePolicy1)

        self._warning_layout.addWidget(self._warning_list)

        self._schedule_layout.addLayout(self._warning_layout)

    def _setup_schedule_panel(self) -> None:
        self._schedule_layout = QVBoxLayout()
        self._day_selection = QTabWidget(self._centralwidget)
        self._day_selection.setMinimumSize(QSize(1100, 0))

        self._weekday_widgets = {}
        self._schedule_views = {}

        for weekday in Weekday:
            tab = QWidget()

            tab_layout = QVBoxLayout()

            schedule_view = ScheduleWidget()

            schedule_scroll_area = QScrollArea()
            schedule_scroll_area.setWidgetResizable(True)
            schedule_scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            schedule_scroll_area.setFrameShape(QFrame.Shape.NoFrame)
            schedule_scroll_area.setWidget(schedule_view)

            header = TimeHeaderWidget(schedule_view)

            tab_layout.addWidget(header)
            tab_layout.addWidget(schedule_scroll_area)

            tab.setLayout(tab_layout)
            self._day_selection.addTab(tab, "")
            self._schedule_views[weekday] = schedule_view
            self._weekday_widgets[weekday] = tab

        self._day_selection.setCurrentIndex(0)
        self._schedule_layout.addWidget(self._day_selection)
        self._main_layout.addLayout(self._schedule_layout)

    def _translate_ui(self):
        self.setWindowTitle("Zeitplan Manager")
        self._title_label.setText("Zeitplan Manager")
        self._create_task_button.setText("Neue Aufgabe")
        self._modify_task_button.setText("Aufgabe bearbeiten")
        self._remove_task_button.setText("Aufgabe löschen")
        self._employee_label.setText("Mitarbeiter")
        self._create_employee_button.setText("+")
        self._remove_employee_button.setText("-")
        for weekday in Weekday:
            self._day_selection.setTabText(self._day_selection.indexOf(self._weekday_widgets[weekday]), weekday.value)
        self._warning_label.setText("Warnungen")

    def _connect_signals(self) -> None:
        for weekday in Weekday:
            view = self._schedule_views[weekday]
            view.assignment_created.connect(functools.partial(self.on_assignment_created, weekday))
            view.assignment_deleted.connect(functools.partial(self.on_assignment_deleted, weekday))

        self._employee_list.currentItemChanged.connect(self.on_employee_selection_changed)

        self._create_employee_button.clicked.connect(self.on_new_employee_clicked)
        self._remove_employee_button.clicked.connect(self.on_remove_employee_clicked)
        self._create_task_button.clicked.connect(self.on_new_task_clicked)
        self._modify_task_button.clicked.connect(self.on_modify_task_clicked)
        self._remove_task_button.clicked.connect(self.on_remove_task_clicked)

    def update_employee_list_widget(self) -> None:
        current_id_item = self._employee_list.currentItem()
        current_id = current_id_item.data(Qt.ItemDataRole.UserRole) if current_id_item else None

        self._employee_list.clear()

        for employee_id, employee in self._schedule_model.employee_manager.all():
            assignment_minutes = self._schedule_model.employee_assigned_minutes(employee_id)
            total_minutes = employee.total_minutes

            item_widget = EmployeeItemWidget(
                name=employee.name,
                assigned_minutes=assignment_minutes,
                total_minutes=total_minutes,
                color=employee_color(employee_id),
            )

            item = QListWidgetItem(self._employee_list)
            item.setData(Qt.ItemDataRole.UserRole, employee_id)
            item.setSizeHint(item_widget.sizeHint())
            self._employee_list.setItemWidget(item, item_widget)

            if employee_id == current_id:
                self._employee_list.setCurrentItem(item)

    def refresh_warnings(self) -> None:
        self._warning_list.clear()

        warnings = self._schedule_model.compute_warnings()

        if not warnings:
            self._warning_list.addItem(QListWidgetItem("Keine Warnungen!"))
            return

        def color_for(sev: Severity) -> QColor:
            if sev == Severity.INFO:
                return QColor(90, 90, 90)
            elif sev == Severity.WARNING:
                return QColor(220, 140, 0)
            elif sev == Severity.ERROR:
                return QColor(200, 0, 0)

        def symbol_for(sev: Severity) -> str:
            if sev == Severity.INFO:
                return "ℹ️"
            elif sev == Severity.WARNING:
                return "⚠️"
            elif sev == Severity.ERROR:
                return "❌"

        for warning in warnings:
            severity = SEVERITY_MAP[warning.warning_type]
            item = QListWidgetItem(f"{symbol_for(severity)} {warning.message}")
            item.setForeground(color_for(severity))

            self._warning_list.addItem(item)

    def refresh_view_for_day(self, weekday: Weekday) -> None:
        view = self._schedule_views[weekday]

        view.set_employees(self._schedule_model.employee_manager.all())

        schedule = self._schedule_model.get_daily_schedule(weekday=weekday)
        view.set_tasks(schedule.task_manager.all())
        view.set_assignments(schedule.assignment_manager.all())

        self.updateGeometry()

    def refresh_all_views(self) -> None:
        self.update_employee_list_widget()

        for weekday in Weekday:
            self.refresh_view_for_day(weekday)

    def on_employee_selection_changed(self, current: QListWidgetItem | None, _: QListWidgetItem) -> None:
        for i in range(self._employee_list.count()):
            item = self._employee_list.item(i)
            widget = self._employee_list.itemWidget(item)
            if not widget:
                continue
            widget.setProperty("selected", current == item)
            widget.style().unpolish(widget)
            widget.style().polish(widget)

        if current is None:
            current_employee_id = -1
        else:
            current_employee_id = current.data(Qt.ItemDataRole.UserRole)
        for view in self._schedule_views.values():
            view.set_current_employee_id(current_employee_id)

    def on_assignment_created(
        self, weekday: Weekday, task_id: ID, employee_id: ID, start_time: QTime, end_time: QTime
    ) -> None:

        new_assignment = Assignment(
            employee_id=employee_id,
            task_id=task_id,
            timespan=Timespan(start=start_time, end=end_time),
        )

        daily_schedule = self._schedule_model.get_daily_schedule(weekday=weekday)
        if daily_schedule.assignment_is_possible(new_assignment):
            daily_schedule.assignment_manager.add(new_assignment)
        self.update_employee_list_widget()
        self.refresh_warnings()
        self.refresh_view_for_day(weekday=weekday)

    def on_assignment_deleted(self, weekday: Weekday, assignment_id: ID) -> None:
        self._schedule_model.get_daily_schedule(weekday=weekday).assignment_manager.delete(assignment_id)
        self.update_employee_list_widget()
        self.refresh_warnings()
        self.refresh_view_for_day(weekday=weekday)

    def on_new_employee_clicked(self) -> None:
        dialog = NewEmployeeDialog()
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._schedule_model.employee_manager.add(dialog.get_employee())
            self.update_employee_list_widget()
            self.refresh_warnings()

    def on_remove_employee_clicked(self) -> None:
        current_item = self._employee_list.currentItem()
        if current_item is None:
            return
        index = self._employee_list.row(current_item)
        employee_id = current_item.data(Qt.ItemDataRole.UserRole)
        self._schedule_model.employee_manager.delete(employee_id)
        for weekday in Weekday:
            daily_schedule = self._schedule_model.daily_schedules[weekday]
            removed_assignments = []
            for id, assignment in daily_schedule.assignment_manager.all():
                if assignment.employee_id == employee_id:
                    removed_assignments.append(id)
            for id in removed_assignments:
                daily_schedule.assignment_manager.delete(id)
        self._employee_list.takeItem(index)

        self.refresh_warnings()
        self.refresh_all_views()

    def on_new_task_clicked(self) -> None:
        dialog = NewTaskDialog()
        if dialog.exec() == QDialog.DialogCode.Accepted:
            task = dialog.get_task()

            current_day = list(Weekday)[self._day_selection.currentIndex()]
            self._schedule_model.get_daily_schedule(weekday=current_day).task_manager.add(task)

            self.refresh_warnings()
            self.refresh_view_for_day(current_day)

    def on_modify_task_clicked(self) -> None:
        current_day = list(Weekday)[self._day_selection.currentIndex()]
        daily_schedule = self._schedule_model.get_daily_schedule(weekday=current_day)

        tasks = daily_schedule.task_manager.all()
        if not tasks:
            return

        dialog = TaskPickerDialog(tasks=tasks)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        task_id = dialog.selected_task()
        if task_id is None:
            return

        task = daily_schedule.task_manager.get(task_id)

        dialog = NewTaskDialog(task=task)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            previous_slots = task.slots

            task = dialog.get_task()

            removed_slots = [slot for slot in previous_slots if slot not in task.slots]

            removed_assignments = []
            for id, assignment in daily_schedule.assignment_manager.all():
                if assignment.task_id == task_id and any(assignment.timespan.overlaps(slot) for slot in removed_slots):
                    removed_assignments.append(id)
            for id in removed_assignments:
                daily_schedule.assignment_manager.delete(id)

            current_day = list(Weekday)[self._day_selection.currentIndex()]
            self._schedule_model.get_daily_schedule(weekday=current_day).task_manager.set(task_id, task)

            self.update_employee_list_widget()
            self.refresh_warnings()
            self.refresh_view_for_day(current_day)

    def on_remove_task_clicked(self) -> None:
        current_day = list(Weekday)[self._day_selection.currentIndex()]
        daily_schedule = self._schedule_model.get_daily_schedule(weekday=current_day)

        tasks = daily_schedule.task_manager.all()
        if not tasks:
            return

        dialog = TaskPickerDialog(tasks=tasks)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        task_id = dialog.selected_task()
        if task_id is None:
            return

        removed_assignments = []
        for id, assignment in daily_schedule.assignment_manager.all():
            if assignment.task_id == task_id:
                removed_assignments.append(id)
        for id in removed_assignments:
            daily_schedule.assignment_manager.delete(id)

        daily_schedule.task_manager.delete(task_id)

        self.update_employee_list_widget()
        self.refresh_warnings()
        self.refresh_view_for_day(weekday=current_day)
