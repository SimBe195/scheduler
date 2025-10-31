from typing import override
from PySide6.QtWidgets import QDateTimeEdit, QTimeEdit


class TimeEditWidget(QTimeEdit):
    def __init__(self, increment_minutes: int = 5, parent: QDateTimeEdit | None = None) -> None:
        super().__init__(parent)
        self._increment_minutes = increment_minutes

    @override
    def stepBy(self, steps: int) -> None:
        if self.currentSection() == QDateTimeEdit.Section.MinuteSection:
            self.setTime(self.time().addSecs(steps * 60 * self._increment_minutes))
            return
        return super().stepBy(steps)
