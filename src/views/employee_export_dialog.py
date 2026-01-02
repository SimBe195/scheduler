from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
    QCheckBox,
)

from src.colors import legible_text_color
from src.employee import Employee
from src.types import ID


class EmployeeExportDialog(QDialog):
    _settings_key = "employee_export/selected_ids"

    def __init__(self, employees: list[tuple[ID, Employee]], parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self.setWindowTitle("Mitarbeiter auswählen")

        layout = QVBoxLayout()
        self.setLayout(layout)

        layout.addWidget(QLabel("Für welche Mitarbeiter sollen Übersichten exportiert werden?"))

        self._checkboxes: list[tuple[ID, QCheckBox]] = []

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setMinimumHeight(220)

        list_container = QWidget()
        list_layout = QVBoxLayout()
        list_container.setLayout(list_layout)

        settings = QSettings("Zeitplaner", "Zeitplan Manager")
        saved_ids = set(int(id_str) for id_str in settings.value(self._settings_key, [], list))  # type: ignore

        for employee_id, employee in employees:
            checkbox = QCheckBox(employee.name)
            checkbox.setChecked(employee_id in saved_ids or not saved_ids)
            bg_color = employee.color.name()
            text_color = legible_text_color(employee.color).name()
            checkbox.setStyleSheet(
                "QCheckBox {"
                f" background-color: {bg_color};"
                f" color: {text_color};"
                " padding: 4px 6px;"
                " border-radius: 4px;"
                " }"
            )
            list_layout.addWidget(checkbox)
            self._checkboxes.append((employee_id, checkbox))

        list_layout.addStretch(1)
        scroll.setWidget(list_container)
        layout.addWidget(scroll)

        button_row = QHBoxLayout()
        select_all_button = QPushButton("Alle auswählen")
        select_none_button = QPushButton("Keine auswählen")
        button_row.addWidget(select_all_button)
        button_row.addWidget(select_none_button)
        button_row.addStretch(1)
        layout.addLayout(button_row)

        select_all_button.clicked.connect(lambda: self._set_all(True))
        select_none_button.clicked.connect(lambda: self._set_all(False))

        button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self._ok_button = button_box.button(QDialogButtonBox.StandardButton.Ok)
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)

        for _, checkbox in self._checkboxes:
            checkbox.toggled.connect(self._update_ok_button)
        self._update_ok_button()

    def _set_all(self, checked: bool) -> None:
        for _, checkbox in self._checkboxes:
            checkbox.setChecked(checked)
        self._update_ok_button()

    def _update_ok_button(self) -> None:
        if self._ok_button is None:
            return
        self._ok_button.setEnabled(bool(self.selected_employee_ids()))

    def accept(self) -> None:
        settings = QSettings("Zeitplaner", "Zeitplan Manager")
        settings.setValue(self._settings_key, [str(id) for id in self.selected_employee_ids()])
        super().accept()

    def selected_employee_ids(self) -> list[ID]:
        return [employee_id for employee_id, checkbox in self._checkboxes if checkbox.isChecked()]
