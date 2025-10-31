import functools
from PySide6.QtCore import QMetaObject, QRect, QSize, QTime, Qt
from PySide6.QtGui import (
    QFont,
)
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLayout,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenuBar,
    QPushButton,
    QSizePolicy,
    QSpacerItem,
    QStatusBar,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from src.assignment import Assignment
from src.timespan import Timespan

from .schedule_widget import ScheduleWidget
from src.schedule_model import ScheduleModel, Weekday
from src.employee import employee_color
from src.types import ID


class MainWindow(QMainWindow):
    def __init__(self, schedule_model: ScheduleModel):
        super().__init__()

        self._schedule_model = schedule_model

        self.resize(1368, 862)

        self._centralwidget = QWidget(self)
        self._centralwidget.setObjectName("centralwidget")
        self._verticalLayout = QVBoxLayout(self._centralwidget)
        self._verticalLayout.setObjectName("verticalLayout")
        self._top_layout = QHBoxLayout()
        self._top_layout.setObjectName("top_layout")
        self._title_label = QLabel(self._centralwidget)
        self._title_label.setObjectName("title_label")
        font = QFont()
        font.setPointSize(22)
        self._title_label.setFont(font)

        self._top_layout.addWidget(self._title_label)

        self._top_spacer = QSpacerItem(40, 20, hData=QSizePolicy.Policy.Expanding, vData=QSizePolicy.Policy.Minimum)

        self._top_layout.addItem(self._top_spacer)

        self._top_button_layout = QHBoxLayout()
        self._top_button_layout.setObjectName("top_button_layout")
        self._create_task_button = QPushButton(self._centralwidget)
        self._create_task_button.setObjectName("create_task_button")
        self._create_task_button.setFlat(False)

        self._top_button_layout.addWidget(self._create_task_button)

        self._modify_task_button = QPushButton(self._centralwidget)
        self._modify_task_button.setObjectName("modify_task_button")

        self._top_button_layout.addWidget(self._modify_task_button)

        self._top_layout.addLayout(self._top_button_layout)

        self._verticalLayout.addLayout(self._top_layout)

        self._main_layout = QHBoxLayout()
        self._main_layout.setObjectName("main_layout")

        self._employee_layout = QVBoxLayout()
        self._employee_layout.setObjectName("employee_layout")
        self._employee_layout.setSizeConstraint(QLayout.SizeConstraint.SetMaximumSize)

        self._employee_header_layout = QHBoxLayout()
        self._employee_header_layout.setObjectName("employee_header_layout")
        self._employee_header_layout.setSizeConstraint(QLayout.SizeConstraint.SetMaximumSize)

        self._employee_layout.addLayout(self._employee_header_layout)

        self._employee_label = QLabel(self._centralwidget)
        self._employee_label.setObjectName("employee_label")
        self._employee_label.setMaximumSize(QSize(16777215, 16777215))
        font1 = QFont()
        font1.setPointSize(16)
        self._employee_label.setFont(font1)

        self._employee_header_layout.addWidget(self._employee_label)

        self._create_employee_button = QPushButton(self._centralwidget)
        self._create_employee_button.setObjectName("create_employee_button")
        self._create_employee_button.setFlat(False)
        self._create_employee_button.setMaximumSize(QSize(25, 25))

        self._employee_header_layout.addWidget(self._create_employee_button)

        self._employee_list = QListWidget(self._centralwidget)
        self._employee_list.setObjectName("employee_list")
        sizePolicy = QSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Expanding)
        sizePolicy.setHorizontalStretch(0)
        sizePolicy.setVerticalStretch(0)
        sizePolicy.setHeightForWidth(self._employee_list.sizePolicy().hasHeightForWidth())
        self._employee_list.setSizePolicy(sizePolicy)
        self._employee_list.setMaximumSize(QSize(16777215, 16777215))
        self._employee_list.currentItemChanged.connect(self.on_employee_selection_changed)

        self._employee_layout.addWidget(self._employee_list)

        self._main_layout.addLayout(self._employee_layout)

        self._schedule_layout = QVBoxLayout()
        self._schedule_layout.setObjectName("schedule_layout")
        self._day_selection = QTabWidget(self._centralwidget)
        self._day_selection.setObjectName("day_selection")
        self._day_selection.setMinimumSize(QSize(1100, 0))
        self._tab_monday = QWidget()
        self._tab_monday.setObjectName("tab_monday")
        self._day_selection.addTab(self._tab_monday, "")
        self._tab_tuesday = QWidget()
        self._tab_tuesday.setObjectName("tab_tuesday")
        self._day_selection.addTab(self._tab_tuesday, "")
        self._tab_wednesday = QWidget()
        self._tab_wednesday.setObjectName("tab_wednesday")
        self._day_selection.addTab(self._tab_wednesday, "")
        self._tab_thursday = QWidget()
        self._tab_thursday.setObjectName("tab_thursday")
        self._day_selection.addTab(self._tab_thursday, "")
        self._tab_friday = QWidget()
        self._tab_friday.setObjectName("tab_friday")
        self._day_selection.addTab(self._tab_friday, "")

        self._schedule_layout.addWidget(self._day_selection)

        self._warning_layout = QVBoxLayout()
        self._warning_layout.setObjectName("warning_layout")
        self._warning_label = QLabel(self._centralwidget)
        self._warning_label.setObjectName("warning_label")

        self._warning_layout.addWidget(self._warning_label)

        self._warning_list = QListWidget(self._centralwidget)
        self._warning_list.setObjectName("warning_list")
        sizePolicy1 = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        sizePolicy1.setHorizontalStretch(0)
        sizePolicy1.setVerticalStretch(0)
        sizePolicy1.setHeightForWidth(self._warning_list.sizePolicy().hasHeightForWidth())
        self._warning_list.setSizePolicy(sizePolicy1)

        self._warning_layout.addWidget(self._warning_list)

        self._schedule_layout.addLayout(self._warning_layout)

        self._main_layout.addLayout(self._schedule_layout)

        self._verticalLayout.addLayout(self._main_layout)

        self.setCentralWidget(self._centralwidget)
        self._menubar = QMenuBar(self)
        self._menubar.setObjectName("menubar")
        self._menubar.setGeometry(QRect(0, 0, 1368, 27))
        self.setMenuBar(self._menubar)
        self._statusbar = QStatusBar(self)
        self._statusbar.setObjectName("statusbar")
        self.setStatusBar(self._statusbar)

        self._day_selection.setCurrentIndex(0)

        QMetaObject.connectSlotsByName(self)

        self.setWindowTitle("Zeitplan Manager")
        self._title_label.setText("Zeitplan Manager")
        self._create_task_button.setText("Neue Aufgabe")
        self._modify_task_button.setText("Aufgabe bearbeiten")
        self._employee_label.setText("Mitarbeiter")
        self._create_employee_button.setText("+")
        self._day_selection.setTabText(self._day_selection.indexOf(self._tab_monday), "Montag")
        self._day_selection.setTabText(self._day_selection.indexOf(self._tab_tuesday), "Dienstag")
        self._day_selection.setTabText(self._day_selection.indexOf(self._tab_wednesday), "Mittwoch")
        self._day_selection.setTabText(self._day_selection.indexOf(self._tab_thursday), "Donnerstag")
        self._day_selection.setTabText(self._day_selection.indexOf(self._tab_friday), "Freitag")
        self._warning_label.setText("Warnungen")

        self._monday_layout = QVBoxLayout()
        self._monday_layout.setObjectName("monday_layout")
        self._monday_schedule_view = ScheduleWidget()
        self._monday_schedule_view.setObjectName("monday_schedule_view")
        self._monday_schedule_view.assignment_created.connect(
            functools.partial(self.on_assignment_created, Weekday.MONDAY)
        )
        self._monday_schedule_view.assignment_deleted.connect(
            functools.partial(self.on_assignment_deleted, Weekday.MONDAY)
        )
        self._monday_layout.addWidget(self._monday_schedule_view)
        self._tab_monday.setLayout(self._monday_layout)

        self._tuesday_layout = QVBoxLayout()
        self._tuesday_layout.setObjectName("tuesday_layout")
        self._tuesday_schedule_view = ScheduleWidget()
        self._tuesday_schedule_view.setObjectName("tuesday_schedule_view")
        self._tuesday_schedule_view.assignment_created.connect(
            functools.partial(self.on_assignment_created, Weekday.TUESDAY)
        )
        self._tuesday_schedule_view.assignment_deleted.connect(
            functools.partial(self.on_assignment_deleted, Weekday.TUESDAY)
        )
        self._tuesday_layout.addWidget(self._tuesday_schedule_view)
        self._tab_tuesday.setLayout(self._tuesday_layout)

        self._wednesday_layout = QVBoxLayout()
        self._wednesday_layout.setObjectName("wednesday_layout")
        self._wednesday_schedule_view = ScheduleWidget()
        self._wednesday_schedule_view.setObjectName("wednesday_schedule_view")
        self._wednesday_schedule_view.assignment_created.connect(
            functools.partial(self.on_assignment_created, Weekday.WEDNESDAY)
        )
        self._wednesday_schedule_view.assignment_deleted.connect(
            functools.partial(self.on_assignment_deleted, Weekday.WEDNESDAY)
        )
        self._wednesday_layout.addWidget(self._wednesday_schedule_view)
        self._tab_wednesday.setLayout(self._wednesday_layout)

        self._thursday_layout = QVBoxLayout()
        self._thursday_layout.setObjectName("thursday_layout")
        self._thursday_schedule_view = ScheduleWidget()
        self._thursday_schedule_view.setObjectName("thursday_schedule_view")
        self._thursday_schedule_view.assignment_created.connect(
            functools.partial(self.on_assignment_created, Weekday.THURSDAY)
        )
        self._thursday_schedule_view.assignment_deleted.connect(
            functools.partial(self.on_assignment_deleted, Weekday.THURSDAY)
        )
        self._thursday_layout.addWidget(self._thursday_schedule_view)
        self._tab_thursday.setLayout(self._thursday_layout)

        self._friday_layout = QVBoxLayout()
        self._friday_layout.setObjectName("friday_layout")
        self._friday_schedule_view = ScheduleWidget()
        self._friday_schedule_view.setObjectName("friday_schedule_view")
        self._friday_schedule_view.assignment_created.connect(
            functools.partial(self.on_assignment_created, Weekday.FRIDAY)
        )
        self._friday_schedule_view.assignment_deleted.connect(
            functools.partial(self.on_assignment_deleted, Weekday.FRIDAY)
        )
        self._friday_layout.addWidget(self._friday_schedule_view)
        self._tab_friday.setLayout(self._friday_layout)

        self.refresh_all_views()

    def update_employee_list_widget(self) -> None:
        self._employee_list.clear()
        for employee_id, employee in self._schedule_model.employee_manager.all():
            item = QListWidgetItem(employee.name)
            item.setBackground(employee_color(employee_id))
            item.setData(Qt.ItemDataRole.UserRole, employee_id)
            self._employee_list.addItem(item)

    def refresh_view_for_day(self, weekday: Weekday) -> None:
        view = {
            Weekday.MONDAY: self._monday_schedule_view,
            Weekday.TUESDAY: self._tuesday_schedule_view,
            Weekday.WEDNESDAY: self._wednesday_schedule_view,
            Weekday.THURSDAY: self._thursday_schedule_view,
            Weekday.FRIDAY: self._friday_schedule_view,
        }[weekday]

        view.set_employees(self._schedule_model.employee_manager.all())

        schedule = self._schedule_model.get_daily_schedule(weekday=weekday)
        view.set_tasks(schedule.task_manager.all())
        view.set_assignments(schedule.assignment_manager.all())

    def refresh_all_views(self) -> None:
        self.update_employee_list_widget()

        for weekday in Weekday:
            self.refresh_view_for_day(weekday)

    def on_employee_selection_changed(self, current: QListWidgetItem, previous: QListWidgetItem) -> None:
        current_employee_id = current.data(Qt.ItemDataRole.UserRole)
        self._monday_schedule_view.set_current_employee_id(current_employee_id)
        self._tuesday_schedule_view.set_current_employee_id(current_employee_id)
        self._wednesday_schedule_view.set_current_employee_id(current_employee_id)
        self._thursday_schedule_view.set_current_employee_id(current_employee_id)
        self._friday_schedule_view.set_current_employee_id(current_employee_id)

    def on_assignment_created(
        self, weekday: Weekday, task_id: ID, employee_id: ID, start_time: QTime, end_time: QTime
    ) -> None:

        new_assignment = Assignment(
            employee_id=employee_id,
            task_id=task_id,
            timespan=Timespan(start=start_time, end=end_time),
        )

        self._schedule_model.get_daily_schedule(weekday=weekday).assignment_manager.add(new_assignment)
        self.refresh_view_for_day(weekday=weekday)

    def on_assignment_deleted(self, weekday: Weekday, assignment_id: ID) -> None:
        self._schedule_model.get_daily_schedule(weekday=weekday).assignment_manager.delete(assignment_id)
        self.refresh_view_for_day(weekday=weekday)
