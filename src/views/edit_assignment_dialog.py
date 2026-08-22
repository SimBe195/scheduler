from PySide6.QtCore import QTime
from PySide6.QtGui import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)

from ..timespan import Timespan
from .time_edit_widget import TimeEditWidget


class EditAssignmentDialog(QDialog):
    def __init__(
        self,
        employee_name: str,
        task_name: str,
        slot: Timespan,
        start: QTime,
        end: QTime,
        note: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Zuteilung bearbeiten")

        main_layout = QVBoxLayout(self)

        form_layout = QFormLayout()
        form_layout.addRow(QLabel("Mitarbeiter:"), QLabel(employee_name))
        form_layout.addRow(QLabel("Aufgabe:"), QLabel(task_name))
        form_layout.addRow(
            QLabel("Slot:"),
            QLabel(f"{slot.start.toString('HH:mm')} - {slot.end.toString('HH:mm')}"),
        )

        self._start_edit = TimeEditWidget()
        self._start_edit.setTime(start)
        self._start_edit.setMinimumTime(slot.start)
        self._start_edit.setMaximumTime(slot.end)
        form_layout.addRow(QLabel("Start:"), self._start_edit)

        self._end_edit = TimeEditWidget()
        self._end_edit.setTime(end)
        self._end_edit.setMinimumTime(slot.start)
        self._end_edit.setMaximumTime(slot.end)
        form_layout.addRow(QLabel("Ende:"), self._end_edit)

        self._note_edit = QLineEdit()
        self._note_edit.setText(note)
        self._note_edit.setPlaceholderText("Notiz hinzufügen")
        form_layout.addRow(QLabel("Notiz:"), self._note_edit)

        form_layout.setLabelAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )

        main_layout.addLayout(form_layout)
        main_layout.addStretch(1)

        self.button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.button_box.accepted.connect(self._on_accept)
        self.button_box.rejected.connect(self.reject)
        main_layout.addWidget(self.button_box)

        self.adjustSize()

    def _on_accept(self) -> None:
        if self._start_edit.time() >= self._end_edit.time():
            QMessageBox.warning(
                self,
                "Ungültige Zeiteingabe",
                "Die Startzeit muss vor der Endzeit liegen",
            )
            return
        self.accept()

    def get_timespan(self) -> Timespan:
        return Timespan(self._start_edit.time(), self._end_edit.time())

    def get_note(self) -> str:
        return self._note_edit.text().strip()
