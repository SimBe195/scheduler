from PySide6.QtGui import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..task import Task
from ..timespan import GroupTimespan
from .new_timeslot_dialog import NewTimeslotDialog


class TaskEntryDialog(QDialog):
    def __init__(self, task: Task | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Aufgabe bearbeiten" if task is not None else "Neue Aufgabe")

        main_layout = QVBoxLayout(self)

        form_layout = QFormLayout()

        self._name_input = QLineEdit()
        self._name_input.setMinimumWidth(250)
        if task is not None:
            self._name_input.setText(task.name)

        form_layout.addRow(QLabel("Bezeichnung:"), self._name_input)

        form_layout.setLabelAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        main_layout.addLayout(form_layout)

        main_layout.addStretch(1)

        main_layout.addWidget(QLabel("Zeitslots:"))
        self._timeslot_list = QListWidget()
        self._timeslot_list.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        self._timeslot_list.setMinimumHeight(150)
        self._timeslot_list.itemDoubleClicked.connect(self.on_edit_slot)
        main_layout.addWidget(self._timeslot_list)

        if task is not None:
            for slot in task.slots:
                item = QListWidgetItem(self.format_timeslot(slot))
                item.setData(Qt.ItemDataRole.UserRole, slot)
                self._timeslot_list.addItem(item)

        slot_buttons_layout = QHBoxLayout()
        main_layout.addLayout(slot_buttons_layout)

        self._add_slot_button = QPushButton("Slot hinzufügen...")
        self._add_slot_button.clicked.connect(self.on_add_slot)
        slot_buttons_layout.addWidget(self._add_slot_button)

        self._edit_slot_button = QPushButton("Slot bearbeiten...")
        self._edit_slot_button.setEnabled(False)
        self._edit_slot_button.clicked.connect(
            lambda: self.on_edit_slot(self._timeslot_list.currentItem())
        )
        slot_buttons_layout.addWidget(self._edit_slot_button)

        self._remove_slot_button = QPushButton("Slot entfernen")
        self._remove_slot_button.setEnabled(False)
        self._remove_slot_button.clicked.connect(self.on_remove_slot)
        slot_buttons_layout.addWidget(self._remove_slot_button)

        self._timeslot_list.itemSelectionChanged.connect(
            lambda: self._edit_slot_button.setEnabled(
                len(self._timeslot_list.selectedItems()) > 0
            )
        )
        self._timeslot_list.itemSelectionChanged.connect(
            lambda: self._remove_slot_button.setEnabled(
                len(self._timeslot_list.selectedItems()) > 0
            )
        )

        main_layout.addStretch(1)

        self.button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.button_box.accepted.connect(self._on_accept)
        self.button_box.rejected.connect(self.reject)
        main_layout.addWidget(self.button_box)

        self.adjustSize()

    def _slot_key(self, slot: GroupTimespan) -> tuple[int, int]:
        return (
            slot.start.hour() * 60 + slot.start.minute(),
            slot.end.hour() * 60 + slot.end.minute(),
        )

    def _slot_at_index(self, index: int) -> GroupTimespan:
        return self._timeslot_list.item(index).data(Qt.ItemDataRole.UserRole)

    def _collect_slots(self, exclude_idx: int | None = None) -> list[GroupTimespan]:
        slots = []
        for i in range(self._timeslot_list.count()):
            if exclude_idx is not None and i == exclude_idx:
                continue
            slots.append(self._slot_at_index(i))
        return slots

    def _insert_slot_sorted(self, slot: GroupTimespan) -> None:
        text = self.format_timeslot(slot)

        idx = 0
        key = self._slot_key(slot)
        while idx < self._timeslot_list.count():
            if key < self._slot_key(self._slot_at_index(idx)):
                break
            idx += 1

        item = QListWidgetItem(text)
        item.setData(Qt.ItemDataRole.UserRole, slot)
        self._timeslot_list.insertItem(idx, item)

    def format_timeslot(self, timeslot: GroupTimespan) -> str:
        if timeslot.min_people == timeslot.max_people:
            return f"{timeslot} ({timeslot.min_people} Personen)"
        return f"{timeslot} ({timeslot.min_people} bis {timeslot.max_people} Personen)"

    def on_add_slot(self) -> None:
        dialog = NewTimeslotDialog(other_slots=self._collect_slots())
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        self._insert_slot_sorted(dialog.get_timeslot())

    def on_remove_slot(self) -> None:
        current_item = self._timeslot_list.currentItem()
        if current_item is None:
            return
        index = self._timeslot_list.row(current_item)
        self._timeslot_list.takeItem(index)

    def on_edit_slot(self, item: QListWidgetItem | None) -> None:
        if not item:
            return

        row = self._timeslot_list.row(item)
        slot = self._slot_at_index(row)

        dialog = NewTimeslotDialog(
            slot=slot, other_slots=self._collect_slots(exclude_idx=row)
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        new_slot = dialog.get_timeslot()

        self._timeslot_list.takeItem(row)
        self._insert_slot_sorted(new_slot)

    def _on_accept(self) -> None:
        if not self._task_name():
            QMessageBox.warning(self, "Bezeichnung fehlt", "Bitte eine Bezeichnung für die Aufgabe angeben.")
            return
        if self._timeslot_list.count() == 0:
            # A task with no slots has nothing to assign to, and the schedule
            # grid cannot place a drag on it.
            QMessageBox.warning(self, "Kein Zeitslot", "Bitte mindestens einen Zeitslot anlegen.")
            return
        self.accept()

    def _task_name(self) -> str:
        return " ".join(self._name_input.text().strip().split())

    def get_task(self) -> Task:
        return Task(
            name=self._task_name(),
            slots=[
                self._timeslot_list.item(i).data(Qt.ItemDataRole.UserRole)
                for i in range(self._timeslot_list.count())
            ],
        )
