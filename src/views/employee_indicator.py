from PySide6.QtGui import QColor
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QWidget

from ..colors import legible_text_color
from ..employee import Employee

NO_SELECTION_TEXT = "kein Mitarbeiter ausgewählt"
PREFIX_TEXT = "Zuteilen für:"

_SWATCH_SIZE = 16


class EmployeeIndicator(QWidget):
    """Shows who a new assignment would be created for.

    The selection is a mode that spans every day tab and survives collapsing
    the employee list, so it needs to be visible next to the grid where the
    assigning actually happens.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 0, 4, 0)
        layout.setSpacing(6)

        layout.addWidget(QLabel(PREFIX_TEXT))

        self._swatch = QFrame()
        self._swatch.setFixedSize(_SWATCH_SIZE, _SWATCH_SIZE)
        self._swatch.setFrameShape(QFrame.Shape.Box)
        layout.addWidget(self._swatch)

        self._name_label = QLabel()
        layout.addWidget(self._name_label)

        layout.addStretch(1)

        self.set_employee(None)

    def set_employee(self, employee: Employee | None) -> None:
        if employee is None:
            self._swatch.setVisible(False)
            self._name_label.setText(NO_SELECTION_TEXT)
            self._name_label.setEnabled(False)
            self.setToolTip("Zum Zuteilen zuerst links einen Mitarbeiter auswählen.")
            return

        self._swatch.setVisible(True)
        self._swatch.setStyleSheet(f"background-color: {employee.color.name()};")
        self._name_label.setText(employee.name)
        self._name_label.setEnabled(True)
        self.setToolTip(f"Neue Zuteilungen werden für {employee.name} angelegt.")

    def has_selection(self) -> bool:
        return self._swatch.isVisibleTo(self)

    def employee_text(self) -> str:
        return self._name_label.text()


def employee_badge_text(employee: Employee) -> str:
    """The short form used where there is only room for a couple of letters."""
    return employee.name.strip()[:2]


def badge_stylesheet(color: QColor) -> str:
    return (
        f"background-color: {color.name()};"
        f" color: {legible_text_color(color).name()};"
        " border-radius: 3px;"
        " padding: 2px;"
    )
