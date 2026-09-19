from collections.abc import Callable

from PySide6.QtCore import QTime
from PySide6.QtGui import QBrush, QColor, Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)

from ..colors import legible_text_color
from ..employee import Employee
from ..timespan import Timespan
from ..types import ID
from .time_edit_widget import TimeEditWidget

_SWATCH_SIZE = 16


class EditAssignmentDialog(QDialog):
    def __init__(
        self,
        employees: list[tuple[ID, Employee]],
        task_name: str,
        slot: Timespan,
        start: QTime,
        end: QTime,
        employee_id: ID | None = None,
        note: str = "",
        assignment_error: Callable[[ID, Timespan], str | None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)

        # Checked before accepting, so a refusal keeps the dialog open with the
        # entered values instead of closing and discarding them.
        self._assignment_error = assignment_error
        self.setWindowTitle("Zuteilung bearbeiten")

        main_layout = QVBoxLayout(self)

        form_layout = QFormLayout()

        # A dropdown rather than a label, so the employee can be chosen here
        # instead of only via the selection in the left-hand panel.
        self._employee_input = QComboBox()
        self._employee_colors: dict[ID, QColor] = {}
        for index, (candidate_id, employee) in enumerate(employees):
            self._employee_input.addItem(employee.name, candidate_id)
            # Same colour coding as the schedule bars and the employee list.
            self._employee_input.setItemData(index, QBrush(employee.color), Qt.ItemDataRole.BackgroundRole)
            self._employee_input.setItemData(
                index, QBrush(legible_text_color(employee.color)), Qt.ItemDataRole.ForegroundRole
            )
            self._employee_colors[candidate_id] = employee.color

        if employee_id is not None:
            index = self._employee_input.findData(employee_id)
            if index >= 0:
                self._employee_input.setCurrentIndex(index)

        # A swatch beside the box rather than a stylesheet on it: any
        # stylesheet on a QComboBox makes its popup use the stylesheet's own
        # `color` for every row, which overrides the per-item ForegroundRole
        # and leaves half the names unreadable on their backgrounds.
        self._employee_swatch = QFrame()
        self._employee_swatch.setFixedSize(_SWATCH_SIZE, _SWATCH_SIZE)
        self._employee_swatch.setFrameShape(QFrame.Shape.Box)

        employee_row = QHBoxLayout()
        employee_row.setContentsMargins(0, 0, 0, 0)
        employee_row.addWidget(self._employee_input, 1)
        employee_row.addWidget(self._employee_swatch, 0)

        self._employee_input.currentIndexChanged.connect(self._apply_employee_color)
        self._apply_employee_color()
        form_layout.addRow(QLabel("Mitarbeiter:"), employee_row)
        form_layout.addRow(QLabel("Aufgabe:"), QLabel(task_name))
        form_layout.addRow(
            QLabel("Slot:"),
            QLabel(f"{slot.start.toString('HH:mm')} - {slot.end.toString('HH:mm')}"),
        )

        # Deliberately not range-limited to the slot. A QTimeEdit applies its
        # range to every intermediate state, so with a slot of 11:50-12:45 you
        # could not type 11:50 at all: getting there from 12:45 needs either
        # 11:45 or 12:50 on the way, and both are rejected keystroke by
        # keystroke. The slot is shown above and enforced on OK instead.
        self._start_edit = TimeEditWidget()
        self._start_edit.setTime(start)
        form_layout.addRow(QLabel("Start:"), self._start_edit)

        self._end_edit = TimeEditWidget()
        self._end_edit.setTime(end)
        form_layout.addRow(QLabel("Ende:"), self._end_edit)

        self._note_edit = QLineEdit()
        self._note_edit.setText(note)
        self._note_edit.setPlaceholderText("Notiz hinzufügen")
        form_layout.addRow(QLabel("Notiz:"), self._note_edit)

        form_layout.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        main_layout.addLayout(form_layout)
        main_layout.addStretch(1)

        self.button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.button_box.accepted.connect(self._on_accept)
        self.button_box.rejected.connect(self.reject)
        main_layout.addWidget(self.button_box)

        self.adjustSize()

    def _on_accept(self) -> None:
        employee_id = self.get_employee_id()
        if employee_id is None:
            QMessageBox.warning(
                self,
                "Kein Mitarbeiter",
                "Bitte einen Mitarbeiter für die Zuteilung auswählen.",
            )
            return
        if self._start_edit.time() >= self._end_edit.time():
            QMessageBox.warning(
                self,
                "Ungültige Zeiteingabe",
                "Die Startzeit muss vor der Endzeit liegen",
            )
            return

        if self._assignment_error is not None:
            error = self._assignment_error(employee_id, self.get_timespan())
            if error is not None:
                QMessageBox.warning(self, "Zuteilung nicht möglich", error)
                return

        self.accept()

    def _apply_employee_color(self) -> None:
        """Show the chosen employee's colour next to the box."""
        employee_id = self.get_employee_id()
        color = self._employee_colors.get(employee_id) if employee_id is not None else None

        self._employee_swatch.setVisible(color is not None)
        if color is not None:
            self._employee_swatch.setStyleSheet(f"background-color: {color.name()};")

    def get_employee_id(self) -> ID | None:
        data = self._employee_input.currentData()
        return None if data is None else int(data)

    def get_timespan(self) -> Timespan:
        return Timespan(self._start_edit.time(), self._end_edit.time())

    def get_note(self) -> str:
        return self._note_edit.text().strip()
