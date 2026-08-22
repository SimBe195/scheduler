from PySide6.QtGui import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..schedule_model import ScheduleModel
from ..timespan import Timespan, format_minutes
from ..types import ID, Weekday


class EmployeeOverviewDialog(QDialog):
    def __init__(
        self,
        schedule_model: ScheduleModel,
        employee_id: ID,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)

        self.setWindowTitle("Mitarbeiter Übersicht")

        self._model = schedule_model
        self._employee_id = employee_id
        employee = self._model.employee_manager.get(employee_id)

        layout = QVBoxLayout()
        self.setLayout(layout)

        header = QVBoxLayout()
        layout.addLayout(header)

        name_label = QLabel(employee.name)
        font = name_label.font()
        font.setBold(True)
        font.setPointSize(22)
        name_label.setFont(font)
        header.addWidget(name_label)

        target_label = QLabel(
            f"Soll-Zeit: {format_minutes(employee.total_minutes)} Stunden"
        )
        header.addWidget(target_label)

        assigned_total = self._model.employee_assigned_minutes(employee_id)
        assigned_label = QLabel(
            f"Zugeteilt: {format_minutes(int(assigned_total))} Stunden"
        )
        header.addWidget(assigned_label)

        layout.addSpacing(20)

        weekday_layout = QHBoxLayout()
        layout.addLayout(weekday_layout)

        for weekday in Weekday:
            group = QGroupBox(weekday.value)
            weekday_layout.addWidget(group)

            group_layout = QVBoxLayout()
            group.setLayout(group_layout)

            daily_schedule = self._model.get_daily_schedule(weekday=weekday)
            employee_assignments = [
                assignment
                for _, assignment in daily_schedule.assignments_for_employee(
                    employee_id
                )
            ]
            day_total_minutes = sum(
                assignment.timespan.total_minutes()
                for assignment in employee_assignments
            )

            group_layout.addWidget(
                QLabel(f"Gesamt: {format_minutes(day_total_minutes)} Stunden")
            )

            assignment_list = QListWidget()
            assignment_list.setSelectionMode(QListWidget.SelectionMode.NoSelection)
            assignment_list.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            group_layout.addWidget(assignment_list)

            if not employee_assignments:
                assignment_list.addItem(QListWidgetItem("Keine Zuweisungen"))
                continue

            employee_assignments.sort(key=lambda assignment: assignment.timespan)
            prev_end = employee_assignments[0].timespan.start
            for assignment in employee_assignments:
                if assignment.timespan.start > prev_end:
                    assignment_list.addItem(
                        QListWidgetItem(
                            f"Pause von {Timespan(prev_end, assignment.timespan.start)}"
                        )
                    )
                prev_end = assignment.timespan.end
                task = daily_schedule.task_manager.get(assignment.task_id)
                assignment_list.addItem(
                    QListWidgetItem(f"{task.name} von {assignment.timespan}")
                )

        button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)

        self.adjustSize()
