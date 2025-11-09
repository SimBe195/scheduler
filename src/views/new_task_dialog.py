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
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.task import Task
from src.timespan import GroupTimespan
from .new_timeslot_dialog import NewTimeslotDialog


class TaskEntryDialog(QDialog):
    def __init__(self, task: Task | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Neue Aufgabe")

        main_layout = QVBoxLayout(self)

        form_layout = QFormLayout()

        self._name_input = QLineEdit()
        self._name_input.setMinimumWidth(250)
        if task is not None:
            self._name_input.setText(task.name)

        form_layout.addRow(QLabel("Bezeichnung:"), self._name_input)

        form_layout.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        main_layout.addLayout(form_layout)

        main_layout.addStretch(1)

        main_layout.addWidget(QLabel("Zeitslots:"))
        self._timeslot_list = QListWidget()
        self._timeslot_list.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        self._timeslot_list.setMinimumHeight(150)
        main_layout.addWidget(self._timeslot_list)

        if task is not None:
            for slot in task.slots:
                item = QListWidgetItem(self.format_timeslot(slot))
                item.setData(Qt.ItemDataRole.UserRole, slot)
                self._timeslot_list.addItem(item)

        slot_buttons_layout = QHBoxLayout()
        self._add_slot_button = QPushButton("Slot hinzufügen...")
        self._add_slot_button.clicked.connect(self.on_add_slot_clicked)
        slot_buttons_layout.addWidget(self._add_slot_button)

        self._remove_slot_button = QPushButton("Slot entfernen")
        self._remove_slot_button.clicked.connect(self.on_remove_slot_clicked)
        self._remove_slot_button.setEnabled(False)
        self._timeslot_list.itemSelectionChanged.connect(
            lambda: self._remove_slot_button.setEnabled(len(self._timeslot_list.selectedItems()) > 0)
        )
        slot_buttons_layout.addWidget(self._remove_slot_button)

        main_layout.addLayout(slot_buttons_layout)

        main_layout.addStretch(1)

        self.button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.button_box.accepted.connect(self.accept)
        self.button_box.rejected.connect(self.reject)
        main_layout.addWidget(self.button_box)

        self.adjustSize()

    def format_timeslot(self, timeslot: GroupTimespan) -> str:
        if timeslot.min_people == timeslot.max_people:
            return f"{timeslot.start.toString('hh:mm')} - {timeslot.end.toString('hh:mm')}h ({timeslot.min_people} Personen)"
        return f"{timeslot.start.toString('hh:mm')} - {timeslot.end.toString('hh:mm')} ({timeslot.min_people} bis {timeslot.max_people} Personen)"

    def on_add_slot_clicked(self) -> None:
        dialog = NewTimeslotDialog()
        if dialog.exec() == QDialog.DialogCode.Accepted:
            timeslot = dialog.get_timeslot()
            item = QListWidgetItem(self.format_timeslot(timeslot))
            item.setData(Qt.ItemDataRole.UserRole, timeslot)
            self._timeslot_list.addItem(item)

    def on_remove_slot_clicked(self) -> None:
        current_item = self._timeslot_list.currentItem()
        if current_item is None:
            return
        index = self._timeslot_list.row(current_item)
        self._timeslot_list.takeItem(index)

    def get_task(self) -> Task:
        return Task(
            name=" ".join(self._name_input.text().strip().split()),
            slots=[
                self._timeslot_list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self._timeslot_list.count())
            ],
        )
