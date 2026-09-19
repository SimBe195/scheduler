from PySide6.QtGui import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QMessageBox,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ..timespan import GroupTimespan, Timespan
from .schedule_widget import TIME_END, TIME_START
from .time_edit_widget import TimeEditWidget


class NewTimeslotDialog(QDialog):
    def __init__(
        self,
        slot: GroupTimespan | None = None,
        other_slots: list[GroupTimespan] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Neuer Zeitslot")

        main_layout = QVBoxLayout(self)
        form_layout = QFormLayout()

        # The fields are not range-limited to the day window: a QTimeEdit
        # applies its range to every keystroke, which makes times at the edge
        # of the window impossible to type. The window is checked on OK.

        self._start_time_input = TimeEditWidget()
        self._start_time_input.setDisplayFormat("HH:mm")
        self._start_time_input.setTime(TIME_START)
        self._start_time_input.setMaximumWidth(80)
        if slot is not None:
            self._start_time_input.setTime(slot.start)
        form_layout.addRow(QLabel("Start:"), self._start_time_input)

        self._end_time_input = TimeEditWidget()
        self._end_time_input.setDisplayFormat("HH:mm")
        self._end_time_input.setTime(TIME_END)
        self._end_time_input.setMaximumWidth(80)
        if slot is not None:
            self._end_time_input.setTime(slot.end)
        form_layout.addRow(QLabel("Ende:"), self._end_time_input)

        self._min_people_input = QSpinBox()
        self._min_people_input.setRange(0, 50)
        self._min_people_input.setValue(1)
        self._min_people_input.setMaximumWidth(80)
        if slot is not None:
            self._min_people_input.setValue(slot.min_people)
        form_layout.addRow(QLabel("Min. Personen:"), self._min_people_input)

        self._max_people_input = QSpinBox()
        self._max_people_input.setRange(1, 50)
        self._max_people_input.setValue(1)
        self._max_people_input.setMaximumWidth(80)
        if slot is not None:
            self._max_people_input.setValue(slot.max_people)
        form_layout.addRow(QLabel("Max. Personen:"), self._max_people_input)

        form_layout.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        main_layout.addLayout(form_layout)
        main_layout.addStretch(1)

        self.button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.button_box.accepted.connect(self._on_accept)
        self.button_box.rejected.connect(self.reject)
        main_layout.addWidget(self.button_box)

        self.adjustSize()

        self._other_slots = other_slots or []

    def _on_accept(self) -> None:
        if self._start_time_input.time() >= self._end_time_input.time():
            QMessageBox.warning(self, "Ungültige Zeiteingabe", "Startzeit muss vor Endzeit liegen.")
            return
        if self._start_time_input.time() < TIME_START or self._end_time_input.time() > TIME_END:
            QMessageBox.warning(
                self,
                "Außerhalb des Tagesfensters",
                f"Zeitslots müssen zwischen {TIME_START.toString('HH:mm')} und "
                f"{TIME_END.toString('HH:mm')} Uhr liegen.",
            )
            return
        if self._min_people_input.value() > self._max_people_input.value():
            QMessageBox.warning(
                self,
                "Ungültige Anzahl",
                "Minimale Personenzahl darf nicht größer sein als maximale Personenzahl.",
            )
            return

        timespan = Timespan(self._start_time_input.time(), self._end_time_input.time())
        for other_slot in self._other_slots:
            if timespan.overlaps(other_slot):
                QMessageBox.warning(
                    self,
                    "Überlappung",
                    f"Der konfigurierte Zeitraum des Zeitslots überlappt mit einem bestehenden Slot von {other_slot}.",
                )
                return

        self.accept()

    def get_timeslot(self) -> GroupTimespan:
        return GroupTimespan(
            start=self._start_time_input.time(),
            end=self._end_time_input.time(),
            min_people=self._min_people_input.value(),
            max_people=self._max_people_input.value(),
        )
