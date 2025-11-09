from PySide6.QtCore import QPoint, QSize, Signal
from PySide6.QtGui import QFont, Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLayout,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from src.colors import legible_text_color
from src.employee import Employee
from src.types import ID
from .employee_item_widget import EmployeeItemWidget
from .new_employee_dialog import NewEmployeeDialog
from .confirm_dialog import confirm


class EmployeePanel(QWidget):
    employee_created = Signal(Employee)
    employee_modified = Signal(ID, Employee)
    employee_removed = Signal(ID)
    employee_selected = Signal(ID)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._layout = QVBoxLayout()
        self._layout.setSizeConstraint(QLayout.SizeConstraint.SetMaximumSize)

        self.setLayout(self._layout)

        self._header_layout = QHBoxLayout()
        self._header_layout.setSizeConstraint(QLayout.SizeConstraint.SetMaximumSize)

        self._layout.addLayout(self._header_layout)

        self._label = QLabel("Mitarbeiter")
        font = QFont()
        font.setPointSize(16)
        self._label.setFont(font)

        self._header_layout.addWidget(self._label)

        self._modify_button = QPushButton("✏️")
        self._modify_button.setFont(font)
        self._modify_button.setFlat(False)
        self._modify_button.setMaximumSize(QSize(25, 25))
        self._modify_button.setEnabled(False)
        self._modify_button.clicked.connect(self._on_modify_clicked)
        self._header_layout.addWidget(self._modify_button)

        self._create_button = QPushButton("+")
        self._create_button.setFont(font)
        self._create_button.setFlat(False)
        self._create_button.setMaximumSize(QSize(25, 25))
        self._create_button.clicked.connect(self._on_create_clicked)
        self._header_layout.addWidget(self._create_button)

        self._remove_button = QPushButton("-")
        self._remove_button.setFont(font)
        self._remove_button.setFlat(False)
        self._remove_button.setMaximumSize(QSize(25, 25))
        self._remove_button.setEnabled(False)
        self._remove_button.clicked.connect(self._on_remove_clicked)
        self._header_layout.addWidget(self._remove_button)

        self._employee_list = QListWidget()
        sizePolicy = QSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Expanding)
        sizePolicy.setHorizontalStretch(0)
        sizePolicy.setVerticalStretch(0)
        sizePolicy.setHeightForWidth(self._employee_list.sizePolicy().hasHeightForWidth())
        self._employee_list.setSizePolicy(sizePolicy)
        self._employee_list.setMinimumWidth(250)
        self._employee_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._employee_list.currentItemChanged.connect(self._on_selection_changed)
        self._employee_list.itemDoubleClicked.connect(self._on_item_double_clicked)
        self._employee_list.customContextMenuRequested.connect(self._on_list_context_menu)

        self._employees: dict[ID, Employee] = {}

        self._layout.addWidget(self._employee_list)

    def set_employees(self, employees: list[tuple[ID, Employee, int]]) -> None:
        current_id_item = self._employee_list.currentItem()
        current_id = current_id_item.data(Qt.ItemDataRole.UserRole) if current_id_item else None

        self._employee_list.clear()
        self._employees.clear()

        for employee_id, employee, assigned_minutes in employees:
            self._employees[employee_id] = employee

            total_minutes = employee.total_minutes

            item_widget = EmployeeItemWidget(
                name=employee.name,
                assigned_minutes=assigned_minutes,
                total_minutes=total_minutes,
                color=employee.color,
                text_color=legible_text_color(employee.color),
            )

            item = QListWidgetItem(self._employee_list)
            item.setData(Qt.ItemDataRole.UserRole, employee_id)
            item.setData(Qt.ItemDataRole.UserRole + 1, assigned_minutes)
            item.setSizeHint(item_widget.sizeHint())
            self._employee_list.setItemWidget(item, item_widget)

            if employee_id == current_id:
                self._employee_list.setCurrentItem(item)

    def _on_selection_changed(self, current: QListWidgetItem | None, _: QListWidgetItem) -> None:
        self._modify_button.setEnabled(current is not None)
        self._remove_button.setEnabled(current is not None)

        for i in range(self._employee_list.count()):
            item = self._employee_list.item(i)
            widget = self._employee_list.itemWidget(item)
            if not widget:
                continue
            widget.setProperty("selected", current == item)
            widget.style().unpolish(widget)
            widget.style().polish(widget)

        if current is None:
            current_employee_id = -1
        else:
            current_employee_id = current.data(Qt.ItemDataRole.UserRole)
        self.employee_selected.emit(current_employee_id)

    def _on_create_clicked(self) -> None:
        dialog = NewEmployeeDialog()
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.employee_created.emit(dialog.get_employee())

    def _on_modify_clicked(self) -> None:
        current_item = self._employee_list.currentItem()
        if current_item is None:
            return
        employee_id = current_item.data(Qt.ItemDataRole.UserRole)

        dialog = NewEmployeeDialog(employee=self._employees.get(employee_id))
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.employee_modified.emit(employee_id, dialog.get_employee())

    def _on_remove_clicked(self) -> None:
        current_item = self._employee_list.currentItem()
        if current_item is None:
            return
        index = self._employee_list.row(current_item)
        employee_id = current_item.data(Qt.ItemDataRole.UserRole)
        employee = self._employees[employee_id]
        if confirm(f'Mitarbeiter "{employee.name}" wirklich entfernen?'):
            self.employee_removed.emit(employee_id)
            self._employee_list.takeItem(index)

    def _on_item_double_clicked(self, item: QListWidgetItem | None) -> None:
        if not item:
            return
        self._employee_list.setCurrentItem(item)
        self._on_modify_clicked()

    def _on_list_context_menu(self, pos: QPoint) -> None:
        item = self._employee_list.itemAt(pos)
        menu = QMenu(self)

        add_act = menu.addAction("Mitarbeiter hinzufügen")
        edit_act = menu.addAction("Mitarbeiter bearbeiten")
        remove_act = menu.addAction("Mitarbeiter entfernen")

        if item is None:
            edit_act.setEnabled(False)
            remove_act.setEnabled(False)
        else:
            self._employee_list.setCurrentItem(item)

        chosen = menu.exec(self._employee_list.viewport().mapToGlobal(pos))
        if chosen == add_act:
            self._on_create_clicked()
        elif chosen == edit_act:
            self._on_modify_clicked()
        elif chosen == remove_act:
            self._on_remove_clicked()
