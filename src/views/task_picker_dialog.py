from PySide6.QtGui import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..task import Task
from ..types import ID


class TaskPickerDialog(QDialog):
    def __init__(
        self, tasks: list[tuple[ID, Task]], parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Aufgabe auswählen")

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Wähle eine Aufgabe"))

        self._task_list = QListWidget(self)
        self._task_list.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        for task_id, task in tasks:
            item = QListWidgetItem(task.name)
            item.setData(Qt.ItemDataRole.UserRole, task_id)
            self._task_list.addItem(item)
        self._task_list.itemDoubleClicked.connect(self.accept)
        layout.addWidget(self._task_list)

        button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)

        layout.addStretch(1)

        layout.addWidget(button_box)

        self.adjustSize()

    def selected_task(self) -> ID | None:
        current_item = self._task_list.currentItem()
        if current_item is None:
            return None

        return current_item.data(Qt.ItemDataRole.UserRole)


def pick_task(tasks: list[tuple[ID, Task]]) -> ID | None:
    if not tasks:
        return None

    dialog = TaskPickerDialog(tasks=tasks)
    if dialog.exec() != QDialog.DialogCode.Accepted:
        return None

    return dialog.selected_task()
