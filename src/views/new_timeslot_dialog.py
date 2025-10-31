from typing import override

from PySide6.QtGui import Qt
from PySide6.QtWidgets import (
    QDateTimeEdit,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QSpinBox,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

from src.timespan import GroupTimespan
from .schedule_widget import TIME_START, TIME_END


class TimeEdit(QTimeEdit):
    @override
    def stepBy(self, steps: int) -> None:
        if self.currentSection() == QDateTimeEdit.Section.MinuteSection:
            self.setTime(self.time().addSecs(steps * 60 * 5))
            return
        return super().stepBy(steps)


class NewTimeslotDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Neuer Zeitslot")

        main_layout = QVBoxLayout(self)
        form_layout = QFormLayout()

        self._start_time_input = TimeEdit()
        self._start_time_input.setDisplayFormat("HH:mm")
        self._start_time_input.setTime(TIME_START)
        self._start_time_input.setMinimumTime(TIME_START)
        self._start_time_input.setMaximumTime(TIME_END)
        self._start_time_input.setMaximumWidth(80)
        form_layout.addRow(QLabel("Start:"), self._start_time_input)

        self._end_time_input = TimeEdit()
        self._end_time_input.setDisplayFormat("HH:mm")
        self._end_time_input.setTime(TIME_END)
        self._end_time_input.setMinimumTime(TIME_START)
        self._end_time_input.setMaximumTime(TIME_END)
        self._end_time_input.setMaximumWidth(80)
        form_layout.addRow(QLabel("Ende:"), self._end_time_input)

        self._min_people_input = QSpinBox()
        self._min_people_input.setRange(0, 50)
        self._min_people_input.setValue(1)
        self._min_people_input.setMaximumWidth(80)
        form_layout.addRow(QLabel("Min. Personen:"), self._min_people_input)

        self._max_people_input = QSpinBox()
        self._max_people_input.setRange(1, 50)
        self._max_people_input.setValue(1)
        self._max_people_input.setMaximumWidth(80)
        form_layout.addRow(QLabel("Max. Personen:"), self._max_people_input)

        form_layout.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        main_layout.addLayout(form_layout)
        main_layout.addStretch(1)

        self.button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.button_box.accepted.connect(self.accept)
        self.button_box.rejected.connect(self.reject)
        main_layout.addWidget(self.button_box)

        self.adjustSize()

    def get_timeslot(self) -> GroupTimespan:
        return GroupTimespan(
            start=self._start_time_input.time(),
            end=self._end_time_input.time(),
            min_people=self._min_people_input.value(),
            max_people=self._max_people_input.value(),
        )
