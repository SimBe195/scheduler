from typing import override

from PySide6.QtCore import QTime
from PySide6.QtWidgets import QDateTimeEdit, QTimeEdit

from ..timespan import STEP_MINUTES, snap_to_step


class TimeEditWidget(QTimeEdit):
    """A time field that can only ever yield whole ``increment_minutes`` steps.

    Every time in the application comes from one of these, and the staffing
    scans sample on the same grid, so this widget is what makes those scans
    exact. Arrow keys step by the increment, and a typed value is snapped both
    on read and when editing finishes, so a value off the grid cannot escape.
    """

    def __init__(self, increment_minutes: int = STEP_MINUTES, parent: QDateTimeEdit | None = None) -> None:
        super().__init__(parent)
        self._increment_minutes = increment_minutes
        self.editingFinished.connect(self._snap_displayed_time)

    @override
    def time(self) -> QTime:
        return snap_to_step(super().time(), self._increment_minutes)

    @override
    def setTime(self, time: QTime) -> None:
        super().setTime(snap_to_step(time, self._increment_minutes))

    @override
    def stepBy(self, steps: int) -> None:
        if self.currentSection() == QDateTimeEdit.Section.MinuteSection:
            stepped = self.time().addSecs(steps * 60 * self._increment_minutes)
            self.setTime(max(self.minimumTime(), min(stepped, self.maximumTime())))
            return
        super().stepBy(steps)
        self._snap_displayed_time()

    def _snap_displayed_time(self) -> None:
        snapped = self.time()
        if snapped != super().time():
            super().setTime(snapped)
