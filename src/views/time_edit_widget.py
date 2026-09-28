from typing import override

from PySide6.QtCore import QTime
from PySide6.QtWidgets import QAbstractSpinBox, QDateTimeEdit, QTimeEdit

from ..timespan import STEP_MINUTES, Time
from .qt_adapters import from_qtime, to_qtime


def _snapped(time: QTime, increment_minutes: int) -> QTime:
    return to_qtime(from_qtime(time).snapped(increment_minutes))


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
        self.setDisplayFormat("HH:mm")
        self.editingFinished.connect(self._snap_displayed_time)

    def value(self) -> Time:
        """The field's time, for the model. Always on the step grid."""
        return from_qtime(self.time())

    def set_value(self, time: Time) -> None:
        self.setTime(to_qtime(time))

    @override
    def time(self) -> QTime:
        return _snapped(super().time(), self._increment_minutes)

    @override
    def setTime(self, time: QTime) -> None:
        super().setTime(_snapped(time, self._increment_minutes))

    @override
    def stepBy(self, steps: int) -> None:
        """Always step the minutes, whichever section has the cursor.

        The default steps whatever section is focused, which starts out being
        the hours - so the arrows jumped by an hour until you clicked past the
        colon. Here they are always worth ``increment_minutes``.
        """
        stepped = to_qtime(self.value().shifted(steps * self._increment_minutes))

        self.setTime(max(self.minimumTime(), min(stepped, self.maximumTime())))
        self.setCurrentSection(QDateTimeEdit.Section.MinuteSection)

    @override
    def stepEnabled(self) -> QAbstractSpinBox.StepEnabledFlag:
        """Arrows reflect the whole time, not the focused section.

        The default asks whether the *focused section* can step, so with the
        cursor in the hours both arrows went dead whenever a one-hour jump
        would leave the range - and at 12:00 the down arrow died even though
        11:55 was perfectly reachable.
        """
        enabled = QAbstractSpinBox.StepEnabledFlag.StepNone
        time = self.time()
        if time < self.maximumTime():
            enabled |= QAbstractSpinBox.StepEnabledFlag.StepUpEnabled
        if time > self.minimumTime():
            enabled |= QAbstractSpinBox.StepEnabledFlag.StepDownEnabled
        return enabled

    def _snap_displayed_time(self) -> None:
        snapped = self.time()
        if snapped != super().time():
            super().setTime(snapped)
