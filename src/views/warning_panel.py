from PySide6.QtGui import QColor, Qt
from PySide6.QtWidgets import (
    QLabel,
    QListWidget,
    QListWidgetItem,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..warnings import SEVERITY_MAP, ScheduleWarning, Severity


class WarningPanel(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self._layout = QVBoxLayout()
        self.setLayout(self._layout)

        self._label = QLabel("Warnungen")
        self._layout.addWidget(self._label)

        self._warning_list = QListWidget()
        sizePolicy1 = QSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum
        )
        sizePolicy1.setHorizontalStretch(0)
        sizePolicy1.setVerticalStretch(0)
        sizePolicy1.setHeightForWidth(
            self._warning_list.sizePolicy().hasHeightForWidth()
        )
        self._warning_list.setSelectionMode(QListWidget.SelectionMode.NoSelection)
        self._warning_list.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._warning_list.setSizePolicy(sizePolicy1)

        self._layout.addWidget(self._warning_list)

    def set_warnings(self, warnings: list[ScheduleWarning]) -> None:
        self._warning_list.clear()

        if not warnings:
            self._warning_list.addItem(QListWidgetItem("Keine Warnungen!"))
            return

        def color_for(sev: Severity) -> QColor:
            if sev == Severity.INFO:
                return QColor(90, 90, 90)
            elif sev == Severity.WARNING:
                return QColor(220, 140, 0)
            elif sev == Severity.ERROR:
                return QColor(200, 0, 0)

        def symbol_for(sev: Severity) -> str:
            if sev == Severity.INFO:
                return "ℹ️"
            elif sev == Severity.WARNING:
                return "⚠️"
            elif sev == Severity.ERROR:
                return "❌"

        for warning in warnings:
            severity = SEVERITY_MAP[warning.warning_type]
            item = QListWidgetItem(f"{symbol_for(severity)} {warning.message}")
            item.setForeground(color_for(severity))

            self._warning_list.addItem(item)
