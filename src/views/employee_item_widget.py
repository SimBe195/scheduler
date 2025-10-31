from PySide6.QtGui import QColor, QFontMetrics, Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget


class EmployeeItemWidget(QWidget):
    def __init__(
        self,
        name: str,
        assigned_minutes: float,
        total_minutes: float,
        color: QColor,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("employeeItem")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        self._name_label = QLabel(name)
        font = self._name_label.font()
        font.setBold(True)
        self._name_label.setFont(font)

        width = QFontMetrics(font).horizontalAdvance(name)
        self._name_label.setMinimumWidth(max(50, width))

        self._hours_label = QLabel(
            f"{assigned_minutes//60:02d}:{assigned_minutes%60:02d}h / {total_minutes//60:02d}:{total_minutes%60:02d}h"
        )

        self._hours_label.setAlignment(Qt.AlignmentFlag.AlignRight)

        layout = QHBoxLayout()
        layout.addWidget(self._name_label)
        layout.addStretch(1)
        layout.addWidget(self._hours_label)
        layout.setContentsMargins(5, 5, 5, 5)
        self.setLayout(layout)

        self.setStyleSheet(
            f"""
            #employeeItem {{
                background: {color.name()};
                border: 3px solid transparent;
                border-radius: 6px;
                padding: 2px;
            }}

            #employeeItem[selected="true"] {{
                border: 3px solid palette(highlight);
            }}
            """
        )
