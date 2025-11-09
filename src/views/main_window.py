import json
from pathlib import Path
from typing import override

from PySide6.QtCore import QMetaObject, QRect
from PySide6.QtGui import (
    QCloseEvent,
    QFont,
    QResizeEvent,
)
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenuBar,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSpacerItem,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from src.assignment import Assignment
from src.employee import Employee
from src.io.export_pdf import export_schedule_to_pdf
from src.io.serialize import dict_to_schedule_model, schedule_model_to_dict
from src.schedule_model import ScheduleModel
from src.types import ID, Weekday
from src.views.day_selection_panel import DaySelectionPanel

from .employee_panel import EmployeePanel
from .new_task_dialog import NewTaskDialog
from .task_picker_dialog import TaskPickerDialog
from .warning_panel import WarningPanel

WIDTH = 1368
HEIGHT = 862


class MainWindow(QMainWindow):
    def __init__(self, schedule_model: ScheduleModel):
        super().__init__()

        self._schedule_model = schedule_model

        self._setup_ui()

        self._current_path: Path | None = None
        self._dirty = False
        self._setup_file_menu()

        self._translate_ui()

        self._connect_signals()

        self.refresh(dirty=False)

    def _setup_ui(self):
        self.resize(WIDTH, HEIGHT)

        self._centralwidget = QWidget(self)
        self._verticalLayout = QVBoxLayout(self._centralwidget)

        self._setup_top_panel()

        self._main_layout = QHBoxLayout()
        self._verticalLayout.addLayout(self._main_layout)

        self._employee_panel = EmployeePanel()
        self._main_layout.addWidget(self._employee_panel)

        self._schedule_layout = QVBoxLayout()
        self._main_layout.addLayout(self._schedule_layout)

        self._day_selection_panel = DaySelectionPanel()
        self._schedule_layout.addWidget(self._day_selection_panel)

        self._warning_panel = WarningPanel(self._centralwidget)
        self._schedule_layout.addWidget(self._warning_panel)

        self.setCentralWidget(self._centralwidget)
        self._menubar = QMenuBar(self)
        self._menubar.setGeometry(QRect(0, 0, WIDTH, 27))
        self.setMenuBar(self._menubar)
        self._statusbar = QStatusBar(self)
        self.setStatusBar(self._statusbar)

        QMetaObject.connectSlotsByName(self)

    @override
    def closeEvent(self, event: QCloseEvent) -> None:
        if self._maybe_save():
            event.accept()
        else:
            event.ignore()

    @override
    def resizeEvent(self, event: QResizeEvent) -> None:
        self.refresh(dirty=False)
        event.accept()

    def _setup_file_menu(self) -> None:
        file_menu = self._menubar.addMenu("&Datei")
        self._act_new = file_menu.addAction("Neu")
        self._act_open = file_menu.addAction("Öffnen")
        file_menu.addSeparator()
        self._act_save = file_menu.addAction("Speichern")
        self._act_save_as = file_menu.addAction("Speichern unter...")
        file_menu.addSeparator()
        self._act_export_pdf = file_menu.addAction("Als PDF exportieren")
        file_menu.addSeparator()
        self._act_quit = file_menu.addAction("Beenden")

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

    def _translate_ui(self):
        self.setWindowTitle("Zeitplan Manager")
        self._title_label.setText("Zeitplan Manager")
        self._create_task_button.setText("Neue Aufgabe")
        self._modify_task_button.setText("Aufgabe bearbeiten")
        self._remove_task_button.setText("Aufgabe löschen")

    def _connect_signals(self) -> None:
        self._day_selection_panel.current_day_changed.connect(self._refresh_view_for_day)
        self._day_selection_panel.assignment_created.connect(self._on_assignment_created)
        self._day_selection_panel.assignment_deleted.connect(self._on_assignment_deleted)

        self._employee_panel.employee_selected.connect(self._on_employee_selection_changed)
        self._employee_panel.employee_created.connect(self._on_employee_created)
        self._employee_panel.employee_modified.connect(self._on_employee_modified)
        self._employee_panel.employee_removed.connect(self._on_employee_removed)

        self._act_new.triggered.connect(self.on_file_new)
        self._act_open.triggered.connect(self.on_file_open)
        self._act_save.triggered.connect(self.on_file_save)
        self._act_save_as.triggered.connect(self.on_file_save_as)
        self._act_export_pdf.triggered.connect(self.on_export_pdf)
        self._act_quit.triggered.connect(self.close)

        self._create_task_button.clicked.connect(self.on_new_task_clicked)
        self._modify_task_button.clicked.connect(self.on_modify_task_clicked)
        self._remove_task_button.clicked.connect(self.on_remove_task_clicked)

    def _set_dirty(self, dirty: bool) -> None:
        self._dirty = dirty
        if self._dirty:
            self.setWindowTitle("Zeitplan Manager *")
        else:
            self.setWindowTitle("Zeitplan Manager")

    def _maybe_save(self) -> bool:
        if not self._dirty:
            return True

        btn = QMessageBox.question(
            self,
            "Nicht gespeicherte Änderungen",
            "Möchten Sie die Änderungen speichern?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Yes,
        )

        if btn == QMessageBox.StandardButton.Yes:
            return self.on_file_save()
        elif btn == QMessageBox.StandardButton.No:
            return True
        return False

    def _save_to_path(self, path: Path) -> bool:
        data = schedule_model_to_dict(self._schedule_model)
        try:
            with path.open("w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=4)
        except Exception as e:
            QMessageBox.critical(self, "Fehler beim Speichern der Datei", str(e))
            return False
        self._dirty = False
        return True

    def _refresh_employee_panel(self) -> None:
        employees = []
        for employee_id, employee in self._schedule_model.employee_manager.all():
            employees.append((employee_id, employee, self._schedule_model.employee_assigned_minutes(employee_id)))
        self._employee_panel.set_employees(employees)

    def _refresh_warning_panel(self) -> None:
        self._warning_panel.set_warnings(self._schedule_model.compute_warnings())

    def _refresh_view_for_day(self, weekday: Weekday) -> None:
        self._day_selection_panel.set_employees(self._schedule_model.employee_manager.all())
        schedule = self._schedule_model.get_daily_schedule(weekday=weekday)
        self._day_selection_panel.set_tasks(weekday, schedule.task_manager.all())
        self._day_selection_panel.set_assignments(weekday, schedule.assignment_manager.all())

        self.updateGeometry()

    def _refresh_all_views(self) -> None:
        for weekday in Weekday:
            self._refresh_view_for_day(weekday)

    def refresh(self, weekday: Weekday | None = None, dirty: bool = True) -> None:
        self._refresh_employee_panel()

        if weekday is not None:
            self._refresh_view_for_day(weekday)
        else:
            self._refresh_all_views()
        self._refresh_warning_panel()
        self._set_dirty(dirty)

    def _on_employee_selection_changed(self, employee_id: ID) -> None:
        self._day_selection_panel.set_current_employee(employee_id)

    def _on_assignment_created(self, weekday: Weekday, assignment: Assignment) -> None:
        daily_schedule = self._schedule_model.get_daily_schedule(weekday=weekday)
        if daily_schedule.assignment_is_possible(assignment):
            daily_schedule.assignment_manager.add(assignment)
        self.refresh(weekday=weekday, dirty=True)

    def _on_assignment_deleted(self, weekday: Weekday, assignment_id: ID) -> None:
        self._schedule_model.get_daily_schedule(weekday=weekday).assignment_manager.remove(assignment_id)
        self.refresh(weekday=weekday, dirty=True)

    def _on_employee_modified(self, employee_id: ID, employee: Employee) -> None:
        self._schedule_model.set_employee(employee_id, employee)
        self.refresh(dirty=True)

    def _on_employee_removed(self, employee_id: ID) -> None:
        self._schedule_model.remove_employee(employee_id)
        self.refresh(dirty=True)

    def _on_employee_created(self, employee: Employee) -> None:
        self._schedule_model.add_employee(employee)
        self.refresh(dirty=True)

    def on_new_task_clicked(self) -> None:
        current_day = self._day_selection_panel.get_current_day()

        dialog = NewTaskDialog()
        if dialog.exec() == QDialog.DialogCode.Accepted:
            task = dialog.get_task()

            self._schedule_model.get_daily_schedule(weekday=current_day).task_manager.add(task)
            self.refresh(weekday=current_day, dirty=True)

    def on_modify_task_clicked(self) -> None:
        current_day = self._day_selection_panel.get_current_day()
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
                daily_schedule.assignment_manager.remove(id)

            self._schedule_model.get_daily_schedule(weekday=current_day).task_manager.set(task_id, task)

            self.refresh(weekday=current_day, dirty=True)

    def on_remove_task_clicked(self) -> None:
        current_day = self._day_selection_panel.get_current_day()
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
            daily_schedule.assignment_manager.remove(id)

        daily_schedule.task_manager.remove(task_id)

        self.refresh(weekday=current_day, dirty=True)

    def on_file_new(self) -> None:
        if not self._maybe_save():
            return

        self._schedule_model.clear()
        self._current_path = None
        self.refresh(dirty=False)

    def on_file_open(self) -> None:
        if not self._maybe_save():
            return

        path, _ = QFileDialog.getOpenFileName(self, "Öffnen", "", "Zeitpläne (*.json)")

        if not path:
            return

        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:
            QMessageBox.critical(self, "Fehler beim Öffnen der Datei", str(e))
            return
        dict_to_schedule_model(data, self._schedule_model)
        self._current_path = Path(path)
        self.refresh(dirty=False)

    def on_file_save(self) -> bool:
        if self._current_path is None:
            return self.on_file_save_as()

        return self._save_to_path(self._current_path)

    def on_file_save_as(self) -> bool:
        path, _ = QFileDialog.getSaveFileName(self, "Speichern unter", "", "Zeitpläne (*.json)")

        if not path:
            return False

        if not path.endswith(".json"):
            path += ".json"

        self._current_path = Path(path)
        return self._save_to_path(self._current_path)

    def on_export_pdf(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Exportieren als PDF", "", "PDF (*.pdf)")
        if not path:
            return

        if not path.endswith(".pdf"):
            path += ".pdf"

        if export_schedule_to_pdf(self._schedule_model, Path(path)):
            QMessageBox.information(self, "Export", "PDF wurde eportiert.")
        else:
            QMessageBox.critical(self, "Export", "PDF Export fehlgeschlagen.")

    def on_day_changed(self, current: int) -> None:
        current_day = list(Weekday)[current]
        self._refresh_view_for_day(current_day)
