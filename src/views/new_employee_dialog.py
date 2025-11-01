from PySide6.QtGui import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from src.employee import Employee


class NewEmployeeDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Neuer Mitarbeiter")

        main_layout = QVBoxLayout(self)

        form_layout = QFormLayout()

        self._name_input = QLineEdit()
        self._name_input.setMinimumWidth(250)
        form_layout.addRow(QLabel("Name:"), self._name_input)

        time_layout = QHBoxLayout()
        time_layout.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        self._hours_input = QSpinBox()
        self._hours_input.setRange(1, 45)
        self._hours_input.setValue(20)
        self._hours_input.setMaximumWidth(80)
        time_layout.addWidget(self._hours_input)

        time_layout.addWidget(QLabel(":"))

        self._minutes_input = QSpinBox()
        self._minutes_input.setRange(0, 55)
        self._minutes_input.setValue(0)
        self._minutes_input.setSingleStep(5)
        self._minutes_input.setMaximumWidth(80)
        time_layout.addWidget(self._minutes_input)

        form_layout.addRow(QLabel("Stunden angestellt:"), time_layout)

        form_layout.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        main_layout.addLayout(form_layout)
        main_layout.addStretch(1)

        self.button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.button_box.accepted.connect(self.accept)
        self.button_box.rejected.connect(self.reject)
        main_layout.addWidget(self.button_box)

        self.adjustSize()

    def get_employee(self) -> Employee:
        return Employee(
            name=" ".join(self._name_input.text().strip().split()),
            total_minutes=self._hours_input.value() * 60 + self._minutes_input.value(),
        )
