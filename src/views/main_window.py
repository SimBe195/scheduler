import json
import os
import tempfile
from contextlib import contextmanager
from functools import partial
from pathlib import Path
from typing import override

from PySide6.QtCore import QMetaObject, QRect, QSettings, Qt
from PySide6.QtGui import (
    QCloseEvent,
    QKeySequence,
)
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QMainWindow,
    QMenuBar,
    QMessageBox,
    QSplitter,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from ..assignment import Assignment
from ..employee import Employee
from ..history import SnapshotHistory
from ..io.export_pdf import export_employee_overviews_to_pdf, export_schedule_to_pdf
from ..io.serialize import (
    LoadReport,
    ScheduleFileError,
    dict_to_schedule_model,
    load_schedule_model,
    schedule_model_to_dict,
)
from ..schedule_model import AssignmentFailedException, ScheduleModel
from ..types import ID, Weekday
from ..views.assignment_cleanup_dialog import AssignmentCleanupDialog
from ..views.confirm_dialog import confirm
from ..views.copy_day_dialog import CopyDayDialog
from ..views.day_selection_panel import DaySelectionPanel
from ..views.employee_export_dialog import EmployeeExportDialog
from ..views.employee_overview_dialog import EmployeeOverviewDialog
from .employee_panel import EmployeePanel
from .task_entry_dialog import TaskEntryDialog
from .task_picker_dialog import pick_task
from .warning_panel import WarningPanel

# Wide enough that the half-hour time labels are not shoulder to shoulder
# once the employee panel and the task name column have taken their share.
WIDTH = 1600
HEIGHT = 862
EMPLOYEE_PANEL_WIDTH = 250
MAX_RECENT_FILES = 8
WARNING_PANEL_HEIGHT = 240


class MainWindow(QMainWindow):
    def __init__(self, schedule_model: ScheduleModel):
        super().__init__()

        self._schedule_model = schedule_model

        self._setup_ui()

        self._current_path: Path | None = None
        self._dirty = False
        self._history = SnapshotHistory()
        self._setup_file_menu()
        self._setup_edit_menu()

        self._connect_signals()

        self._refresh(dirty=False)

    def _setup_ui(self):
        self.setWindowTitle("Zeitplan Manager")
        self.resize(WIDTH, HEIGHT)

        self._centralwidget = QWidget()
        self.setCentralWidget(self._centralwidget)

        self._verticalLayout = QVBoxLayout(self._centralwidget)

        # Panels manage their own collapsed rails.
        self._main_splitter = QSplitter(Qt.Orientation.Horizontal)
        self._verticalLayout.addWidget(self._main_splitter, 1)

        self._employee_panel = EmployeePanel()
        self._main_splitter.addWidget(self._employee_panel)

        self._schedule_splitter = QSplitter(Qt.Orientation.Vertical)
        self._main_splitter.addWidget(self._schedule_splitter)

        self._day_selection_panel = DaySelectionPanel()
        self._schedule_splitter.addWidget(self._day_selection_panel)

        self._warning_panel = WarningPanel()
        self._schedule_splitter.addWidget(self._warning_panel)

        # Extra space goes to the schedule, not to the panels around it.
        self._main_splitter.setStretchFactor(0, 0)
        self._main_splitter.setStretchFactor(1, 1)
        self._schedule_splitter.setStretchFactor(0, 1)
        self._schedule_splitter.setStretchFactor(1, 0)
        for splitter in (self._main_splitter, self._schedule_splitter):
            splitter.setChildrenCollapsible(False)
        self._main_splitter.setSizes([EMPLOYEE_PANEL_WIDTH, WIDTH - EMPLOYEE_PANEL_WIDTH])
        self._schedule_splitter.setSizes([HEIGHT - WARNING_PANEL_HEIGHT, WARNING_PANEL_HEIGHT])

        self._remembered_sizes: dict[QSplitter, int] = {
            self._main_splitter: EMPLOYEE_PANEL_WIDTH,
            self._schedule_splitter: WARNING_PANEL_HEIGHT,
        }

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

    def _setup_file_menu(self) -> None:
        file_menu = self._menubar.addMenu("&Datei")
        self._act_new = file_menu.addAction("Neu")
        self._act_new.setShortcut(QKeySequence.New)  # type: ignore
        self._act_open = file_menu.addAction("Öffnen")
        self._act_open.setShortcut(QKeySequence.Open)  # type: ignore
        file_menu.addSeparator()
        self._act_save = file_menu.addAction("Speichern")
        self._act_save.setShortcut(QKeySequence.Save)  # type: ignore
        self._act_save_as = file_menu.addAction("Speichern unter...")
        self._act_save_as.setShortcut(QKeySequence.SaveAs)  # type: ignore
        file_menu.addSeparator()
        self._recent_menu = file_menu.addMenu("Zuletzt geöffnet")
        self._rebuild_recent_menu()

        file_menu.addSeparator()
        self._act_export_pdf = file_menu.addAction("Gesamtübersicht exportieren")
        self._act_export_employee_pdf = file_menu.addAction("Mitarbeiter-Übersichten exportieren")
        file_menu.addSeparator()
        self._act_quit = file_menu.addAction("Beenden")
        self._act_quit.setShortcut(QKeySequence.Quit)  # type: ignore

    @staticmethod
    def _settings() -> QSettings:
        return QSettings("Zeitplaner", "Zeitplan Manager")

    def _recent_files(self) -> list[Path]:
        """Remembered paths that still exist, newest first."""
        raw = self._settings().value("recent_files", [], list)
        if not isinstance(raw, list):
            return []
        paths = []
        for entry in raw:
            try:
                path = Path(str(entry))
            except (TypeError, ValueError):
                continue
            if path.exists() and path not in paths:
                paths.append(path)
        return paths[:MAX_RECENT_FILES]

    def _remember_recent_file(self, path: Path) -> None:
        paths = [path] + [other for other in self._recent_files() if other != path]
        self._settings().setValue("recent_files", [str(p) for p in paths[:MAX_RECENT_FILES]])
        self._rebuild_recent_menu()

    def _rebuild_recent_menu(self) -> None:
        self._recent_menu.clear()
        paths = self._recent_files()
        self._recent_menu.setEnabled(bool(paths))
        for path in paths:
            action = self._recent_menu.addAction(path.name)
            action.setToolTip(str(path))
            action.triggered.connect(partial(self._open_path, path))

    def _setup_edit_menu(self) -> None:
        edit_menu = self._menubar.addMenu("&Bearbeiten")
        self._act_undo = edit_menu.addAction("Rückgängig")
        self._act_undo.setShortcut(QKeySequence.StandardKey.Undo)
        self._act_redo = edit_menu.addAction("Wiederherstellen")
        self._act_redo.setShortcut(QKeySequence.StandardKey.Redo)
        self._act_undo.setEnabled(False)
        self._act_redo.setEnabled(False)

        edit_menu.addSeparator()
        self._act_new_employee = edit_menu.addAction("Mitarbeiter hinzufügen...")
        self._act_edit_employee = edit_menu.addAction("Mitarbeiter bearbeiten...")
        self._act_remove_employee = edit_menu.addAction("Mitarbeiter entfernen...")
        self._act_edit_employee.setEnabled(False)
        self._act_remove_employee.setEnabled(False)

        edit_menu.addSeparator()
        self._act_new_task = edit_menu.addAction("Neue Aufgabe...")
        self._act_edit_task = edit_menu.addAction("Aufgabe bearbeiten...")
        self._act_remove_task = edit_menu.addAction("Aufgabe löschen...")

        edit_menu.addSeparator()
        self._act_copy_day = edit_menu.addAction("Tag kopieren...")
        self._act_cleanup_assignments = edit_menu.addAction("Zuteilungen löschen...")

    def _connect_signals(self) -> None:
        self._day_selection_panel.current_day_changed.connect(self._refresh_view_for_day)
        self._day_selection_panel.assignment_created.connect(self._on_assignment_created)
        self._day_selection_panel.assignment_edited.connect(self._on_assignment_edited)
        self._day_selection_panel.assignment_deleted.connect(self._on_assignment_deleted)
        self._day_selection_panel.tasks_reordered.connect(self._on_tasks_reordered)
        self._day_selection_panel.assignments_reordered.connect(self._on_assignments_reordered)
        self._day_selection_panel.employee_required.connect(self._on_employee_required)
        self._day_selection_panel.set_placement_validator(self._assignment_error)

        self._employee_panel.employee_selected.connect(self._on_employee_selection_changed)
        self._employee_panel.employee_created.connect(self._on_employee_created)
        self._employee_panel.employee_edited.connect(self._on_employee_edited)
        self._employee_panel.employee_removed.connect(self._on_employee_removed)
        self._employee_panel.employees_reordered.connect(self._on_employees_reordered)
        self._employee_panel.show_employee_overview.connect(self._on_employee_overview)
        self._employee_panel.collapsed_changed.connect(self._on_employee_panel_collapsed)
        self._warning_panel.collapsed_changed.connect(self._on_warning_panel_collapsed)

        self._act_new.triggered.connect(self._on_file_new)
        self._act_open.triggered.connect(self._on_file_open)
        self._act_save.triggered.connect(self._on_file_save)
        self._act_save_as.triggered.connect(self._on_file_save_as)
        self._act_export_pdf.triggered.connect(self._on_export_pdf)
        self._act_export_employee_pdf.triggered.connect(self._on_export_employee_pdf)
        self._act_quit.triggered.connect(self.close)

        self._act_undo.triggered.connect(self._on_undo)
        self._act_redo.triggered.connect(self._on_redo)
        self._act_new_employee.triggered.connect(self._employee_panel._on_create)
        self._act_edit_employee.triggered.connect(self._employee_panel._on_edit)
        self._act_remove_employee.triggered.connect(self._employee_panel._on_remove)
        self._act_copy_day.triggered.connect(self._on_copy_day)

        self._day_selection_panel.task_create_requested.connect(self._on_task_created)
        self._day_selection_panel.task_edit_requested.connect(self._on_task_edit_requested)
        self._day_selection_panel.task_delete_requested.connect(self._on_task_delete_requested)

        self._act_new_task.triggered.connect(self._on_task_created)
        self._act_edit_task.triggered.connect(self._on_task_edited)
        self._act_remove_task.triggered.connect(self._on_task_removed)
        self._act_cleanup_assignments.triggered.connect(self._on_assignments_cleanup)

    def _on_employee_panel_collapsed(self, collapsed: bool) -> None:
        self._resize_pane(self._main_splitter, 0, collapsed, self._employee_panel.sizeHint().width())

    def _on_warning_panel_collapsed(self, collapsed: bool) -> None:
        self._resize_pane(self._schedule_splitter, 1, collapsed, self._warning_panel.sizeHint().height())

    def _resize_pane(self, splitter: QSplitter, index: int, collapsed: bool, collapsed_size: int) -> None:
        """Collapse a pane to its rail and restore its previous size."""
        sizes = splitter.sizes()
        other = 1 - index

        if collapsed:
            self._remembered_sizes[splitter] = sizes[index]
            target = collapsed_size
        else:
            target = self._remembered_sizes.get(splitter, sizes[index])

        sizes[other] += sizes[index] - target
        sizes[index] = target
        splitter.setSizes(sizes)
        splitter.handle(1).setEnabled(not collapsed)

    @contextmanager
    def _undoable(self):
        """Record the pre-edit state when the model changes."""
        before = schedule_model_to_dict(self._schedule_model)
        yield
        if schedule_model_to_dict(self._schedule_model) != before:
            self._history.push(before)
            self._update_history_actions()

    def _update_history_actions(self) -> None:
        self._act_undo.setEnabled(self._history.can_undo)
        self._act_redo.setEnabled(self._history.can_redo)

    def _restore(self, snapshot: dict | None) -> None:
        if snapshot is None:
            return
        dict_to_schedule_model(snapshot, self._schedule_model)
        self._refresh(dirty=True)
        self._update_history_actions()

    def _on_undo(self) -> None:
        self._restore(self._history.undo(schedule_model_to_dict(self._schedule_model)))

    def _on_redo(self) -> None:
        self._restore(self._history.redo(schedule_model_to_dict(self._schedule_model)))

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
            return self._on_file_save()
        elif btn == QMessageBox.StandardButton.No:
            return True
        return False

    def _save_to_path(self, path: Path) -> bool:
        data = schedule_model_to_dict(self._schedule_model)

        # Write beside the target and rename into place, so an interrupted save
        # cannot leave a truncated, unloadable schedule behind.
        tmp_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=path.parent,
                prefix=f".{path.name}.",
                suffix=".tmp",
                delete=False,
            ) as f:
                tmp_path = Path(f.name)
                json.dump(data, f, ensure_ascii=False, indent=4)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_path, path)
            tmp_path = None
        except (OSError, TypeError, ValueError) as e:
            # OSError covers the file system; TypeError/ValueError cover a model
            # that json.dump cannot represent.
            QMessageBox.critical(self, "Fehler beim Speichern der Datei", str(e))
            return False
        finally:
            if tmp_path is not None:
                tmp_path.unlink(missing_ok=True)

        self._set_dirty(False)
        self._remember_recent_file(path)
        return True

    def _refresh_employee_panel(self) -> None:
        employees = []
        for employee_id, employee in self._schedule_model.all_employees():
            employees.append(
                (
                    employee_id,
                    employee,
                    self._schedule_model.employee_assigned_minutes(employee_id),
                )
            )
        self._employee_panel.set_employees(employees)

    def _refresh_warning_panel(self) -> None:
        # Employees first: the filter menu lists them by name.
        self._warning_panel.set_employees(self._schedule_model.all_employees())
        self._warning_panel.set_warnings(self._schedule_model.compute_warnings())

    def _refresh_view_for_day(self, weekday: Weekday) -> None:
        self._day_selection_panel.set_employees(self._schedule_model.all_employees(), update=False)
        self._day_selection_panel.set_tasks(weekday, self._schedule_model.all_tasks(weekday), update=False)
        self._day_selection_panel.set_assignments(weekday, self._schedule_model.all_assignments(weekday), update=True)

        self.updateGeometry()

    def _refresh_all_views(self) -> None:
        for weekday in Weekday:
            self._refresh_view_for_day(weekday)

    def _refresh(self, weekday: Weekday | None = None, dirty: bool | None = None) -> None:
        self._refresh_employee_panel()

        if weekday is not None:
            self._refresh_view_for_day(weekday)
        else:
            self._refresh_all_views()
        self._refresh_warning_panel()
        if dirty is not None:
            self._set_dirty(dirty)

    def _on_employee_selection_changed(self, employee_id: ID) -> None:
        self._day_selection_panel.set_current_employee(employee_id)
        self._act_edit_employee.setEnabled(employee_id != -1)
        self._act_remove_employee.setEnabled(employee_id != -1)

    def _on_assignment_created(self, weekday: Weekday, assignment: Assignment) -> None:
        with self._undoable():
            try:
                self._schedule_model.add_assignment(weekday, assignment)
                self._refresh(weekday=weekday, dirty=True)
            except AssignmentFailedException as e:
                QMessageBox.warning(self, "Fehler bei Zuteilung", str(e))
                self._refresh(weekday=weekday)

    def _on_assignment_edited(self, weekday: Weekday, assignment_id: ID, assignment: Assignment) -> None:
        with self._undoable():
            try:
                self._schedule_model.replace_assignment(weekday, assignment_id, assignment)
                self._refresh(weekday=weekday, dirty=True)
            except AssignmentFailedException as e:
                QMessageBox.warning(self, "Fehler bei Zuteilung", str(e))
                self._refresh(weekday=weekday)

    def _on_assignment_deleted(self, weekday: Weekday, assignment_id: ID) -> None:
        with self._undoable():
            self._schedule_model.remove_assignment(weekday, assignment_id)
            self._refresh(weekday=weekday, dirty=True)

    def _on_employee_required(self) -> None:
        QMessageBox.warning(
            self,
            "Kein Mitarbeiter ausgewählt",
            "Bitte links einen Mitarbeiter auswählen oder anlegen, bevor eine Zuteilung angelegt wird.",
        )

    def _assignment_error(self, weekday: Weekday, assignment_id: ID | None, assignment: Assignment) -> str | None:
        return self._schedule_model.assignment_error(weekday, assignment, assignment_id)

    def _on_assignments_reordered(self, weekday: Weekday, assignment_order: list[ID]) -> None:
        with self._undoable():
            self._schedule_model.set_assignment_order(weekday, assignment_order)
            self._refresh(weekday=weekday, dirty=True)

    def _on_tasks_reordered(self, weekday: Weekday, task_order: list[ID]) -> None:
        with self._undoable():
            self._schedule_model.set_task_order(weekday, task_order)
            self._refresh(weekday=weekday, dirty=True)

    def _on_employee_edited(self, employee_id: ID, employee: Employee) -> None:
        with self._undoable():
            self._schedule_model.set_employee(employee_id, employee)
            self._refresh(dirty=True)

    def _on_employee_removed(self, employee_id: ID) -> None:
        with self._undoable():
            self._schedule_model.remove_employee(employee_id)
            self._refresh(dirty=True)

    def _on_employees_reordered(self, order: list[ID]) -> None:
        with self._undoable():
            self._schedule_model.set_employee_order(order)
            self._refresh(dirty=True)

    def _on_employee_created(self, employee: Employee) -> None:
        with self._undoable():
            self._schedule_model.add_employee(employee)
            self._refresh(dirty=True)

    def _on_employee_overview(self, employee_id: ID) -> None:
        EmployeeOverviewDialog(schedule_model=self._schedule_model, employee_id=employee_id, parent=self).exec()

    def _on_task_created(self, weekday: Weekday | None = None) -> None:
        """From the menu (current day) or the grid's "+" row (its own day)."""
        weekday = weekday or self._day_selection_panel.get_current_day()
        with self._undoable():
            dialog = TaskEntryDialog(parent=self)
            if dialog.exec() == QDialog.DialogCode.Accepted:
                self._schedule_model.add_task(weekday=weekday, task=dialog.get_task())
                self._refresh(weekday=weekday, dirty=True)

    def _on_task_edit_requested(self, weekday: Weekday, task_id: ID) -> None:
        daily_schedule = self._schedule_model.get_daily_schedule(weekday=weekday)
        if not daily_schedule.task_manager.has_id(task_id):
            return

        with self._undoable():
            dialog = TaskEntryDialog(task=daily_schedule.task_manager.get(task_id), parent=self)
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return

            dropped = daily_schedule.edit_task(task_id, dialog.get_task())
            self._refresh(weekday=weekday, dirty=True)

        if dropped:
            QMessageBox.information(
                self,
                "Zuteilungen angepasst",
                f"{dropped} Zuteilung(en) passten nicht mehr in die geänderten Slots und wurden entfernt.",
            )

    def _on_task_delete_requested(self, weekday: Weekday, task_id: ID) -> None:
        daily_schedule = self._schedule_model.get_daily_schedule(weekday=weekday)
        if not daily_schedule.task_manager.has_id(task_id):
            return

        if not confirm(f'Aufgabe "{daily_schedule.task_manager.get(task_id).name}" wirklich entfernen?', self):
            return

        with self._undoable():
            daily_schedule.remove_task(task_id)
            self._refresh(weekday=weekday, dirty=True)

    def _pick_task_on_current_day(self) -> tuple[Weekday, ID] | None:
        """The menu entries still ask which task; the grid already knows."""
        weekday = self._day_selection_panel.get_current_day()
        tasks = self._schedule_model.get_daily_schedule(weekday=weekday).task_manager.all()
        task_id = pick_task(tasks=tasks)
        return None if task_id is None else (weekday, task_id)

    def _on_task_edited(self) -> None:
        picked = self._pick_task_on_current_day()
        if picked is not None:
            self._on_task_edit_requested(*picked)

    def _on_task_removed(self) -> None:
        picked = self._pick_task_on_current_day()
        if picked is not None:
            self._on_task_delete_requested(*picked)

    def _on_assignments_cleanup(self) -> None:
        with self._undoable():
            dialog = AssignmentCleanupDialog(employees=self._schedule_model.all_employees(), parent=self)
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return

            employee_ids = dialog.selected_employee_ids()
            weekdays = dialog.selected_weekdays()
            if not employee_ids or not weekdays:
                return

            if not confirm(
                "Zuteilungen der ausgewählten Mitarbeiter an den ausgewählten Tagen wirklich löschen?",
                self,
            ):
                return

            removed = self._schedule_model.remove_assignments_for_employees(employee_ids, weekdays)
            if removed:
                self._refresh(dirty=True)

            QMessageBox.information(
                self,
                "Zuteilungen gelöscht",
                f"{removed} Zuteilungen wurden gelöscht.",
            )

    def _report_load_losses(self, report: LoadReport) -> None:
        if not report.has_losses:
            return

        shown = report.rejected_assignments[:10]
        detail = "\n".join(f"\u2022 {line}" for line in shown)
        if len(report.rejected_assignments) > len(shown):
            detail += f"\n\u2022 ... und {len(report.rejected_assignments) - len(shown)} weitere"

        QMessageBox.warning(
            self,
            "Zuteilungen verworfen",
            f"{len(report.rejected_assignments)} Zuteilung(en) aus der Datei waren "
            f"ungültig und wurden nicht geladen:\n\n{detail}",
        )

    def _on_copy_day(self) -> None:
        dialog = CopyDayDialog(current_day=self._day_selection_panel.get_current_day(), parent=self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        source, targets = dialog.source_day(), dialog.target_days()
        if not targets:
            return

        day_names = ", ".join(weekday.value for weekday in targets)
        if not confirm(f"{day_names} durch eine Kopie von {source.value} ersetzen?", self):
            return

        with self._undoable():
            copied = self._schedule_model.copy_day(source, targets)
            self._refresh(dirty=True)

        QMessageBox.information(
            self,
            "Tag kopiert",
            f"{copied} Zuteilungen von {source.value} nach {day_names} kopiert.",
        )

    def _on_file_new(self) -> None:
        if not self._maybe_save():
            return

        self._schedule_model.clear()
        self._day_selection_panel.clear_all_filters()
        self._day_selection_panel.expand_all_tasks()
        self._current_path = None
        self._history.clear()
        self._update_history_actions()
        self._refresh(dirty=False)

    def _on_file_open(self) -> None:
        if not self._maybe_save():
            return

        path, _ = QFileDialog.getOpenFileName(self, "Öffnen", "", "Zeitpläne (*.json)")

        if not path:
            return

        self._open_path(Path(path))

    def _open_path(self, path: Path) -> None:
        """Load a file, leaving the current schedule alone if it cannot be read."""
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            schedule_model, report = load_schedule_model(data)
        except (OSError, json.JSONDecodeError, ScheduleFileError) as e:
            # Nothing has been touched yet, so the open schedule survives.
            QMessageBox.critical(self, "Fehler beim Öffnen der Datei", str(e))
            self._rebuild_recent_menu()
            return

        self._schedule_model = schedule_model
        self._day_selection_panel.clear_all_filters()
        self._day_selection_panel.expand_all_tasks()
        self._current_path = path
        self._history.clear()
        self._update_history_actions()
        self._refresh(dirty=False)
        self._remember_recent_file(path)
        self._report_load_losses(report)

    def _on_file_save(self) -> bool:
        if self._current_path is None:
            return self._on_file_save_as()

        return self._save_to_path(self._current_path)

    def _on_file_save_as(self) -> bool:
        path, _ = QFileDialog.getSaveFileName(self, "Speichern unter", "", "Zeitpläne (*.json)")

        if not path:
            return False

        if not path.endswith(".json"):
            path += ".json"

        new_path = Path(path)
        if not self._save_to_path(new_path):
            return False

        self._current_path = new_path
        return True

    def _on_export_pdf(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Exportieren als PDF", "", "PDF (*.pdf)")
        if not path:
            return

        if not path.endswith(".pdf"):
            path += ".pdf"

        if export_schedule_to_pdf(self._schedule_model, Path(path)):
            QMessageBox.information(self, "Export", "PDF wurde exportiert.")
        else:
            QMessageBox.critical(self, "Export", "PDF Export fehlgeschlagen.")

    def _on_export_employee_pdf(self) -> None:
        employees = self._schedule_model.all_employees()
        dialog = EmployeeExportDialog(employees=employees, parent=self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        selected_ids = dialog.selected_employee_ids()
        if not selected_ids:
            QMessageBox.information(self, "Export", "Keine Mitarbeiter ausgewählt.")
            return

        path, _ = QFileDialog.getSaveFileName(self, "Mitarbeiter-Übersichten exportieren", "", "PDF (*.pdf)")
        if not path:
            return

        if not path.endswith(".pdf"):
            path += ".pdf"

        if export_employee_overviews_to_pdf(self._schedule_model, Path(path), selected_ids):
            QMessageBox.information(self, "Export", "Mitarbeiter-Übersichten wurden exportiert.")
        else:
            QMessageBox.critical(self, "Export", "Export fehlgeschlagen.")
