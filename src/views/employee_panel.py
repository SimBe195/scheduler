from typing import override

from PySide6.QtCore import QPoint, QSize, Signal
from PySide6.QtGui import QFont, QResizeEvent, Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..colors import legible_text_color
from ..employee import Employee
from ..types import ID
from .collapsible import COLLAPSE_LEFT, EXPAND_RIGHT, ElidingLabel, VerticalLabel, make_toggle_button
from .confirm_dialog import confirm
from .employee_indicator import badge_stylesheet, employee_badge_text
from .employee_item_widget import EmployeeItemWidget
from .new_employee_dialog import NewEmployeeDialog

# Below this list width there is no room for both a name and the hours, so
# the hours are dropped and the names keep the space.
COMPACT_BELOW_PX = 200


class EmployeePanel(QWidget):
    employee_created = Signal(Employee)
    employee_edited = Signal(ID, Employee)
    employee_removed = Signal(ID)
    employee_selected = Signal(ID)
    show_employee_overview = Signal(ID)
    employees_reordered = Signal(list)
    collapsed_changed = Signal(bool)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self._collapsed = False
        self._compact = False

        self._outer_layout = QHBoxLayout(self)
        self._outer_layout.setContentsMargins(0, 0, 0, 0)

        self._content = QWidget()
        self._layout = QVBoxLayout(self._content)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._outer_layout.addWidget(self._content)

        self._header_layout = QHBoxLayout()

        self._layout.addLayout(self._header_layout)

        self._label = ElidingLabel("Mitarbeiter")
        font = QFont()
        font.setPointSize(16)
        self._label.setFont(font)

        self._header_layout.addWidget(self._label)

        self._edit_button = QPushButton("✏️")
        self._edit_button.setFont(font)
        self._edit_button.setFlat(False)
        self._edit_button.setMaximumSize(QSize(25, 25))
        self._edit_button.setEnabled(False)
        self._edit_button.clicked.connect(self._on_edit)
        self._header_layout.addWidget(self._edit_button)

        self._create_button = QPushButton("+")
        self._create_button.setFont(font)
        self._create_button.setFlat(False)
        self._create_button.setMaximumSize(QSize(25, 25))
        self._create_button.clicked.connect(self._on_create)
        self._header_layout.addWidget(self._create_button)

        self._remove_button = QPushButton("-")
        self._remove_button.setFont(font)
        self._remove_button.setFlat(False)
        self._remove_button.setMaximumSize(QSize(25, 25))
        self._remove_button.setEnabled(False)
        self._remove_button.clicked.connect(self._on_remove)
        self._header_layout.addWidget(self._remove_button)

        self._employee_list = QListWidget()
        # Expanding in both directions: the list is the panel's content, so it
        # takes every pixel the panel is given. `Maximum` here used to cap it
        # at its size hint, leaving a widened panel full of empty margin.
        self._employee_list.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._employee_list.setMinimumWidth(120)
        # Rows are pinned to the viewport width, so nothing should ever
        # scroll sideways.
        self._employee_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._employee_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._employee_list.setDragEnabled(True)
        self._employee_list.setAcceptDrops(True)
        self._employee_list.setDropIndicatorShown(True)
        self._employee_list.setDragDropMode(QListWidget.DragDropMode.InternalMove)
        self._employee_list.currentItemChanged.connect(self._on_selection_changed)
        self._employee_list.itemDoubleClicked.connect(self._on_item_double_clicked)
        self._employee_list.customContextMenuRequested.connect(self._on_list_context_menu)
        self._employee_list.model().rowsMoved.connect(self._on_rows_moved)

        self._collapse_button = make_toggle_button(COLLAPSE_LEFT, "Mitarbeiterliste ausblenden")
        self._collapse_button.clicked.connect(lambda: self.set_collapsed(True))
        self._header_layout.addWidget(self._collapse_button)

        self._layout.addWidget(self._employee_list, 1)

        self._rail = self._build_rail()
        self._outer_layout.addWidget(self._rail)
        self._rail.hide()

        self._employees: dict[ID, Employee] = {}
        self._suppress_reorder_signal = False

        self._update_rail_badge()

    @override
    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._apply_compact_mode()
        self._sync_item_widths()

    def _apply_compact_mode(self) -> None:
        if not hasattr(self, "_employee_list"):
            return
        compact = self._employee_list.viewport().width() < COMPACT_BELOW_PX
        if compact == self._compact:
            return
        self._compact = compact

        for index in range(self._employee_list.count()):
            item = self._employee_list.item(index)
            widget = self._employee_list.itemWidget(item)
            if isinstance(widget, EmployeeItemWidget):
                widget.set_compact(compact)
                item.setSizeHint(widget.sizeHint())

    def _sync_item_widths(self) -> None:
        """Pin every row to the viewport width.

        Without this a row keeps the size hint of its full contents, so a long
        name widens the row instead of being elided inside it.
        """
        if not hasattr(self, "_employee_list"):
            return
        width = self._employee_list.viewport().width()
        for index in range(self._employee_list.count()):
            item = self._employee_list.item(index)
            widget = self._employee_list.itemWidget(item)
            if widget is None or item.sizeHint().width() == width:
                continue
            item.setSizeHint(QSize(width, widget.sizeHint().height()))

    def is_compact(self) -> bool:
        return self._compact

    def _build_rail(self) -> QWidget:
        """The sliver left behind when the panel is collapsed."""
        rail = QWidget()
        layout = QVBoxLayout(rail)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        self._expand_button = make_toggle_button(EXPAND_RIGHT, "Mitarbeiterliste einblenden")
        self._expand_button.clicked.connect(lambda: self.set_collapsed(False))
        layout.addWidget(self._expand_button, alignment=Qt.AlignmentFlag.AlignHCenter)

        # Keeps the selection visible even with the panel out of the way.
        self._rail_badge = QLabel()
        self._rail_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._rail_badge, alignment=Qt.AlignmentFlag.AlignHCenter)

        self._rail_label = VerticalLabel("Mitarbeiter")
        layout.addWidget(self._rail_label, alignment=Qt.AlignmentFlag.AlignHCenter)

        layout.addStretch(1)
        return rail

    def _update_rail_badge(self) -> None:
        employee = self.selected_employee()
        if employee is None:
            self._rail_badge.setText("–")
            self._rail_badge.setStyleSheet("")
            self._rail_badge.setToolTip("Kein Mitarbeiter ausgewählt")
            return

        self._rail_badge.setText(employee_badge_text(employee))
        self._rail_badge.setStyleSheet(badge_stylesheet(employee.color))
        self._rail_badge.setToolTip(employee.name)

    def selected_employee(self) -> Employee | None:
        item = self._employee_list.currentItem()
        if item is None:
            return None
        return self._employees.get(item.data(Qt.ItemDataRole.UserRole))

    def is_collapsed(self) -> bool:
        return self._collapsed

    def set_collapsed(self, collapsed: bool) -> None:
        if collapsed == self._collapsed:
            return
        self._collapsed = collapsed

        # The list keeps its 250px minimum, so the content has to be hidden
        # rather than merely shrunk for the panel to get out of the way.
        self._content.setVisible(not collapsed)
        self._rail.setVisible(collapsed)
        self.updateGeometry()
        self.collapsed_changed.emit(collapsed)

    def set_employees(self, employees: list[tuple[ID, Employee, int]]) -> None:
        current_id_item = self._employee_list.currentItem()
        current_id = current_id_item.data(Qt.ItemDataRole.UserRole) if current_id_item else None

        self._suppress_reorder_signal = True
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
                compact=self._compact,
            )

            item = QListWidgetItem(self._employee_list)
            item.setData(Qt.ItemDataRole.UserRole, employee_id)
            item.setData(Qt.ItemDataRole.UserRole + 1, assigned_minutes)
            item.setSizeHint(item_widget.sizeHint())
            self._employee_list.setItemWidget(item, item_widget)

            if employee_id == current_id:
                self._employee_list.setCurrentItem(item)
        self._suppress_reorder_signal = False
        self._sync_item_widths()
        self._update_rail_badge()

    def _on_rows_moved(self, *_) -> None:
        if self._suppress_reorder_signal:
            return
        order = [self._employee_list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self._employee_list.count())]
        self.employees_reordered.emit(order)

    def _on_selection_changed(self, current: QListWidgetItem | None, _: QListWidgetItem) -> None:
        self._edit_button.setEnabled(current is not None)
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
        self._update_rail_badge()
        self.employee_selected.emit(current_employee_id)

    def _on_create(self) -> None:
        dialog = NewEmployeeDialog()
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.employee_created.emit(dialog.get_employee())

    def _on_edit(self) -> None:
        current_item = self._employee_list.currentItem()
        if current_item is None:
            return
        employee_id = current_item.data(Qt.ItemDataRole.UserRole)

        dialog = NewEmployeeDialog(employee=self._employees.get(employee_id))
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.employee_edited.emit(employee_id, dialog.get_employee())

    def _on_remove(self) -> None:
        current_item = self._employee_list.currentItem()
        if current_item is None:
            return
        index = self._employee_list.row(current_item)
        employee_id = current_item.data(Qt.ItemDataRole.UserRole)
        employee = self._employees[employee_id]
        if confirm(f'Mitarbeiter "{employee.name}" wirklich entfernen?'):
            self.employee_removed.emit(employee_id)
            self._employee_list.takeItem(index)

    def _on_show_overview(self) -> None:
        current_item = self._employee_list.currentItem()
        if current_item is not None:
            self.show_employee_overview.emit(current_item.data(Qt.ItemDataRole.UserRole))

    def _on_item_double_clicked(self, item: QListWidgetItem | None) -> None:
        if not item:
            return
        self._employee_list.setCurrentItem(item)
        self._on_show_overview()

    def _on_list_context_menu(self, pos: QPoint) -> None:
        item = self._employee_list.itemAt(pos)
        menu = QMenu(self)

        add_act = menu.addAction("Mitarbeiter hinzufügen")
        edit_act = menu.addAction("Mitarbeiter bearbeiten")
        remove_act = menu.addAction("Mitarbeiter entfernen")
        show_overview_act = menu.addAction("Übersicht anzeigen")

        if item is None:
            edit_act.setEnabled(False)
            remove_act.setEnabled(False)
            show_overview_act.setEnabled(False)
        else:
            self._employee_list.setCurrentItem(item)

        chosen = menu.exec(self._employee_list.viewport().mapToGlobal(pos))
        if chosen == add_act:
            self._on_create()
        elif chosen == edit_act:
            self._on_edit()
        elif chosen == remove_act:
            self._on_remove()
        elif chosen == show_overview_act:
            self._on_show_overview()
