from PySide6.QtGui import QColor, Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QSpacerItem, QWidget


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

        self._hours_label = QLabel(
            f"{assigned_minutes//60:02d}:{assigned_minutes%60:02d}h / {total_minutes//60:02d}:{total_minutes%60:02d}h"
        )

        self._hours_label.setAlignment(Qt.AlignmentFlag.AlignRight)

        layout = QHBoxLayout()
        layout.addWidget(self._name_label)
        layout.addSpacerItem(QSpacerItem(40, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum))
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
