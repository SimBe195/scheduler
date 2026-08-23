from PySide6.QtGui import QColor, QFontMetrics, Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget


class EmployeeItemWidget(QWidget):
    def __init__(
        self,
        name: str,
        assigned_minutes: float,
        total_minutes: float,
        color: QColor,
        text_color: QColor,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("employeeItem")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        self._name_label = QLabel()
        self._name_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._name_label.setText(f"<font color='{text_color.name()}'>{name}</font>")
        font = self._name_label.font()
        font.setBold(True)
        self._name_label.setFont(font)

        width = QFontMetrics(font).horizontalAdvance(name)
        self._name_label.setMinimumWidth(max(50, width))

        self._hours_label = QLabel()
        self._hours_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._hours_label.setText(
            f"<font color='{text_color.name()}'>{assigned_minutes // 60:02d}:{assigned_minutes % 60:02d} / {total_minutes // 60:02d}:{total_minutes % 60:02d} Stunden</font>"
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
