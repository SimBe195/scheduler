from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..colors import legible_text_color
from ..employee import Employee
from ..types import ID, Weekday


class AssignmentCleanupDialog(QDialog):
    def __init__(
        self, employees: list[tuple[ID, Employee]], parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)

        self.setWindowTitle("Zuteilungen löschen")

        layout = QVBoxLayout(self)
        layout.addWidget(
            QLabel(
                "Wähle Mitarbeiter und Wochentage, deren Zuteilungen gelöscht werden sollen."
            )
        )

        content_layout = QHBoxLayout()
        layout.addLayout(content_layout)

        employee_group = QGroupBox("Mitarbeiter")
        employee_column = QVBoxLayout()
        employee_group.setLayout(employee_column)

        self._employee_checkboxes: list[tuple[ID, QCheckBox]] = []
        employee_scroll = QScrollArea()
        employee_scroll.setWidgetResizable(True)
        employee_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        employee_scroll.setMinimumHeight(220)

        employee_container = QWidget()
        employee_list_layout = QVBoxLayout()
        employee_container.setLayout(employee_list_layout)

        for employee_id, employee in employees:
            checkbox = QCheckBox(employee.name)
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
            employee_list_layout.addWidget(checkbox)
            self._employee_checkboxes.append((employee_id, checkbox))

        employee_list_layout.addStretch(1)
        employee_scroll.setWidget(employee_container)
        employee_column.addWidget(employee_scroll)

        employee_button_row = QHBoxLayout()
        employee_select_all = QPushButton("Alle auswählen")
        employee_select_none = QPushButton("Keine auswählen")
        employee_button_row.addWidget(employee_select_all)
        employee_button_row.addWidget(employee_select_none)
        employee_column.addLayout(employee_button_row)
        content_layout.addWidget(employee_group)

        weekday_group = QGroupBox("Wochentage")
        weekday_column = QVBoxLayout()
        weekday_group.setLayout(weekday_column)

        self._weekday_checkboxes: list[tuple[Weekday, QCheckBox]] = []
        weekday_scroll = QScrollArea()
        weekday_scroll.setWidgetResizable(True)
        weekday_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )

        weekday_container = QWidget()
        weekday_list_layout = QVBoxLayout()
        weekday_container.setLayout(weekday_list_layout)

        for weekday in Weekday:
            checkbox = QCheckBox(weekday.value)
            weekday_list_layout.addWidget(checkbox)
            self._weekday_checkboxes.append((weekday, checkbox))

        weekday_list_layout.addStretch(1)
        weekday_scroll.setWidget(weekday_container)
        weekday_column.addWidget(weekday_scroll)

        weekday_button_row = QHBoxLayout()
        weekday_select_all = QPushButton("Alle auswählen")
        weekday_select_none = QPushButton("Keine auswählen")
        weekday_button_row.addWidget(weekday_select_all)
        weekday_button_row.addWidget(weekday_select_none)
        weekday_column.addLayout(weekday_button_row)
        content_layout.addWidget(weekday_group)

        button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self._ok_button = button_box.button(QDialogButtonBox.StandardButton.Ok)
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)

        for _, checkbox in self._employee_checkboxes:
            checkbox.toggled.connect(self._update_ok_button)
        for _, checkbox in self._weekday_checkboxes:
            checkbox.toggled.connect(self._update_ok_button)
        employee_select_all.clicked.connect(lambda: self._set_employees(True))
        employee_select_none.clicked.connect(lambda: self._set_employees(False))
        weekday_select_all.clicked.connect(lambda: self._set_weekdays(True))
        weekday_select_none.clicked.connect(lambda: self._set_weekdays(False))
        self._update_ok_button()

    def _set_employees(self, checked: bool) -> None:
        for _, checkbox in self._employee_checkboxes:
            checkbox.setChecked(checked)
        self._update_ok_button()

    def _set_weekdays(self, checked: bool) -> None:
        for _, checkbox in self._weekday_checkboxes:
            checkbox.setChecked(checked)
        self._update_ok_button()

    def _update_ok_button(self) -> None:
        if self._ok_button is None:
            return
        self._ok_button.setEnabled(
            bool(self.selected_employee_ids()) and bool(self.selected_weekdays())
        )

    def selected_employee_ids(self) -> list[ID]:
        return [
            employee_id
            for employee_id, checkbox in self._employee_checkboxes
            if checkbox.isChecked()
        ]

    def selected_weekdays(self) -> list[Weekday]:
        return [
            weekday
            for weekday, checkbox in self._weekday_checkboxes
            if checkbox.isChecked()
        ]
