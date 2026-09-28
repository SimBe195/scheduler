from PySide6.QtGui import Qt
from PySide6.QtWidgets import (
    QColorDialog,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ..colors import DEFAULT_EMPLOYEE_COLOR
from ..employee import Employee
from .qt_adapters import from_qcolor, to_qcolor


class NewEmployeeDialog(QDialog):
    def __init__(self, employee: Employee | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Mitarbeiter bearbeiten" if employee else "Neuer Mitarbeiter")

        main_layout = QVBoxLayout(self)

        form_layout = QFormLayout()

        self._name_input = QLineEdit()
        self._name_input.setMinimumWidth(250)
        if employee:
            self._name_input.setText(employee.name)
        form_layout.addRow(QLabel("Name:"), self._name_input)

        time_layout = QHBoxLayout()
        time_layout.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        self._hours_input = QSpinBox()
        self._hours_input.setRange(1, 45)
        self._hours_input.setValue(20)
        self._hours_input.setMaximumWidth(80)
        if employee:
            self._hours_input.setValue(employee.total_minutes // 60)
        time_layout.addWidget(self._hours_input)

        time_layout.addWidget(QLabel(":"))

        self._minutes_input = QSpinBox()
        self._minutes_input.setRange(0, 55)
        self._minutes_input.setValue(0)
        self._minutes_input.setSingleStep(5)
        self._minutes_input.setMaximumWidth(80)
        if employee:
            self._minutes_input.setValue(employee.total_minutes % 60)
        time_layout.addWidget(self._minutes_input)

        form_layout.addRow(QLabel("Stunden angestellt:"), time_layout)

        self._color_button = QPushButton()
        self._color_button.setFixedSize(36, 24)
        self._color_button.clicked.connect(self._pick_color)
        form_layout.addRow(QLabel("Farbe:"), self._color_button)

        self._color = employee.color if employee else DEFAULT_EMPLOYEE_COLOR
        self._apply_button_color()

        form_layout.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        main_layout.addLayout(form_layout)
        main_layout.addStretch(1)

        self.button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.button_box.accepted.connect(self.accept)
        self.button_box.rejected.connect(self.reject)
        main_layout.addWidget(self.button_box)

        self.adjustSize()

    def _apply_button_color(self) -> None:
        self._color_button.setStyleSheet(
            f"""
        QPushButton {{
            background-color: {self._color.hex};
            border: 1px solid #666;
            border-radius: 4px;
        }}
        """
        )

    def _pick_color(self) -> None:
        chosen = QColorDialog.getColor(to_qcolor(self._color), self, "Farbe wählen")
        if chosen.isValid():
            self._color = from_qcolor(chosen)
            self._apply_button_color()

    def get_employee(self) -> Employee:
        return Employee(
            name=" ".join(self._name_input.text().strip().split()),
            total_minutes=self._hours_input.value() * 60 + self._minutes_input.value(),
            color=self._color,
        )
