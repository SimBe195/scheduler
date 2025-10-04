from PySide6.QtCore import (
    QMetaObject,
    QRect,
    QSize,
)
from PySide6.QtGui import (
    QFont,
)
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLayout,
    QListWidget,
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


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.resize(1368, 862)

        self.centralwidget = QWidget(self)
        self.centralwidget.setObjectName("centralwidget")
        self.verticalLayout = QVBoxLayout(self.centralwidget)
        self.verticalLayout.setObjectName("verticalLayout")
        self.top_layout = QHBoxLayout()
        self.top_layout.setObjectName("top_layout")
        self.title_label = QLabel(self.centralwidget)
        self.title_label.setObjectName("title_label")
        font = QFont()
        font.setPointSize(22)
        self.title_label.setFont(font)

        self.top_layout.addWidget(self.title_label)

        self.top_spacer = QSpacerItem(40, 20, hData=QSizePolicy.Policy.Expanding, vData=QSizePolicy.Policy.Minimum)

        self.top_layout.addItem(self.top_spacer)

        self.top_button_layout = QHBoxLayout()
        self.top_button_layout.setObjectName("top_button_layout")
        self.create_task_button = QPushButton(self.centralwidget)
        self.create_task_button.setObjectName("create_task_button")
        self.create_task_button.setFlat(False)

        self.top_button_layout.addWidget(self.create_task_button)

        self.modify_task_button = QPushButton(self.centralwidget)
        self.modify_task_button.setObjectName("modify_task_button")

        self.top_button_layout.addWidget(self.modify_task_button)

        self.top_layout.addLayout(self.top_button_layout)

        self.verticalLayout.addLayout(self.top_layout)

        self.main_layout = QHBoxLayout()
        self.main_layout.setObjectName("main_layout")
        self.employee_layout = QVBoxLayout()
        self.employee_layout.setObjectName("employee_layout")
        self.employee_layout.setSizeConstraint(QLayout.SizeConstraint.SetMaximumSize)
        self.employee_label = QLabel(self.centralwidget)
        self.employee_label.setObjectName("employee_label")
        self.employee_label.setMaximumSize(QSize(16777215, 16777215))
        font1 = QFont()
        font1.setPointSize(16)
        self.employee_label.setFont(font1)

        self.employee_layout.addWidget(self.employee_label)

        self.employee_list = QListWidget(self.centralwidget)
        self.employee_list.setObjectName("employee_list")
        sizePolicy = QSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Expanding)
        sizePolicy.setHorizontalStretch(0)
        sizePolicy.setVerticalStretch(0)
        sizePolicy.setHeightForWidth(self.employee_list.sizePolicy().hasHeightForWidth())
        self.employee_list.setSizePolicy(sizePolicy)
        self.employee_list.setMaximumSize(QSize(16777215, 16777215))

        self.employee_layout.addWidget(self.employee_list)

        self.main_layout.addLayout(self.employee_layout)

        self.schedule_layout = QVBoxLayout()
        self.schedule_layout.setObjectName("schedule_layout")
        self.day_selection = QTabWidget(self.centralwidget)
        self.day_selection.setObjectName("day_selection")
        self.day_selection.setMinimumSize(QSize(1100, 0))
        self.tab_monday = QWidget()
        self.tab_monday.setObjectName("tab_monday")
        self.day_selection.addTab(self.tab_monday, "")
        self.tab_tuesday = QWidget()
        self.tab_tuesday.setObjectName("tab_tuesday")
        self.day_selection.addTab(self.tab_tuesday, "")
        self.tab_wednesday = QWidget()
        self.tab_wednesday.setObjectName("tab_wednesday")
        self.day_selection.addTab(self.tab_wednesday, "")
        self.tab_thursday = QWidget()
        self.tab_thursday.setObjectName("tab_thursday")
        self.day_selection.addTab(self.tab_thursday, "")
        self.tab_friday = QWidget()
        self.tab_friday.setObjectName("tab_friday")
        self.day_selection.addTab(self.tab_friday, "")

        self.schedule_layout.addWidget(self.day_selection)

        self.warning_layout = QVBoxLayout()
        self.warning_layout.setObjectName("warning_layout")
        self.warning_label = QLabel(self.centralwidget)
        self.warning_label.setObjectName("warning_label")

        self.warning_layout.addWidget(self.warning_label)

        self.warning_list = QListWidget(self.centralwidget)
        self.warning_list.setObjectName("warning_list")
        sizePolicy1 = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        sizePolicy1.setHorizontalStretch(0)
        sizePolicy1.setVerticalStretch(0)
        sizePolicy1.setHeightForWidth(self.warning_list.sizePolicy().hasHeightForWidth())
        self.warning_list.setSizePolicy(sizePolicy1)

        self.warning_layout.addWidget(self.warning_list)

        self.schedule_layout.addLayout(self.warning_layout)

        self.main_layout.addLayout(self.schedule_layout)

        self.verticalLayout.addLayout(self.main_layout)

        self.setCentralWidget(self.centralwidget)
        self.menubar = QMenuBar(self)
        self.menubar.setObjectName("menubar")
        self.menubar.setGeometry(QRect(0, 0, 1368, 27))
        self.setMenuBar(self.menubar)
        self.statusbar = QStatusBar(self)
        self.statusbar.setObjectName("statusbar")
        self.setStatusBar(self.statusbar)

        self.day_selection.setCurrentIndex(0)

        QMetaObject.connectSlotsByName(self)

        self.setWindowTitle("Zeitplan Manager")
        self.title_label.setText("Zeitplan Manager")
        self.create_task_button.setText("Neue Aufgabe")
        self.modify_task_button.setText("Aufgabe bearbeiten")
        self.employee_label.setText("Mitarbeiter")
        self.day_selection.setTabText(self.day_selection.indexOf(self.tab_monday), "Montag")
        self.day_selection.setTabText(self.day_selection.indexOf(self.tab_tuesday), "Dienstag")
        self.day_selection.setTabText(self.day_selection.indexOf(self.tab_wednesday), "Mittwoch")
        self.day_selection.setTabText(self.day_selection.indexOf(self.tab_thursday), "Donnerstag")
        self.day_selection.setTabText(self.day_selection.indexOf(self.tab_friday), "Freitag")
        self.warning_label.setText("Warnungen")
