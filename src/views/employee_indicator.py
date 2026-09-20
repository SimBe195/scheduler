from PySide6.QtGui import QColor, Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget

from ..colors import legible_text_color
from ..employee import Employee

NO_SELECTION_TEXT = "kein Mitarbeiter ausgewählt"
PREFIX_TEXT = "Zuteilen für:"

# Matches the rounded colour blocks in the employee list on the left, so the
# same person reads the same way in both places.
_CHIP_STYLE = """
    #employeeChip {{
        background-color: {background};
        color: {text};
        border: 2px solid transparent;
        border-radius: 6px;
        padding: 5px 14px;
        min-width: 110px;
        font-weight: bold;
    }}
"""
_EMPTY_CHIP_STYLE = """
    #employeeChip {
        background-color: palette(midlight);
        color: palette(text);
        border: 2px dashed palette(mid);
        border-radius: 6px;
        padding: 5px 14px;
        min-width: 110px;
    }
"""


class EmployeeIndicator(QWidget):
    """Shows who a new assignment would be created for.

    The selection is a mode that spans every day tab and survives collapsing
    the employee list, so it needs to be visible next to the grid where the
    assigning actually happens.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self._has_selection = False

        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 2, 4, 2)
        layout.setSpacing(8)

        layout.addWidget(QLabel(PREFIX_TEXT))

        self._chip = QLabel()
        self._chip.setObjectName("employeeChip")
        self._chip.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._chip)

        layout.addStretch(1)

        self.set_employee(None)

    def set_employee(self, employee: Employee | None) -> None:
        self._has_selection = employee is not None

        if employee is None:
            self._chip.setText(NO_SELECTION_TEXT)
            self._chip.setStyleSheet(_EMPTY_CHIP_STYLE)
            self.setToolTip("Zum Zuteilen zuerst links einen Mitarbeiter auswählen.")
            return

        self._chip.setText(employee.name)
        self._chip.setStyleSheet(
            _CHIP_STYLE.format(background=employee.color.name(), text=legible_text_color(employee.color).name())
        )
        self.setToolTip(f"Neue Zuteilungen werden für {employee.name} angelegt.")

    def has_selection(self) -> bool:
        return self._has_selection

    def employee_text(self) -> str:
        return self._chip.text()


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
