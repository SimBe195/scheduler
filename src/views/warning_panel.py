from typing import override

from PySide6.QtCore import Signal
from PySide6.QtGui import QAction, QColor, QMouseEvent, Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPushButton,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..employee import Employee
from ..types import ID, Weekday
from ..warnings import (
    GENERAL_EMPLOYEE_LABEL,
    SEVERITY_MAP,
    WARNING_TYPE_LABELS,
    WHOLE_WEEK_LABEL,
    ScheduleWarning,
    Severity,
    WarningFilter,
    WarningType,
)
from .collapsible import COLLAPSE_DOWN, EXPAND_UP, make_toggle_button

_SEVERITY_COLORS = {
    Severity.INFO: QColor(90, 90, 90),
    Severity.WARNING: QColor(220, 140, 0),
    Severity.ERROR: QColor(200, 0, 0),
}
_SEVERITY_SYMBOLS = {
    Severity.INFO: "ℹ️",
    Severity.WARNING: "⚠️",
    Severity.ERROR: "❌",
}


class FilterMenu(QMenu):
    """A menu of checkboxes that stays open while they are toggled.

    A plain QMenu closes on the first click, which makes ticking several
    entries needlessly tedious.
    """

    @override
    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        action = self.activeAction()
        if action is not None and action.isEnabled() and not action.isSeparator():
            action.trigger()
            return
        super().mouseReleaseEvent(event)


class WarningPanel(QWidget):
    collapsed_changed = Signal(bool)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self._collapsed = False

        self._all_warnings: list[ScheduleWarning] = []
        self._employees: list[tuple[ID, Employee]] = []
        self._filter = WarningFilter()

        self._layout = QVBoxLayout()
        self.setLayout(self._layout)

        self._setup_header()

        self._warning_list = QListWidget()
        self._warning_list.setSelectionMode(QListWidget.SelectionMode.NoSelection)
        self._warning_list.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        # `Maximum` vertically used to cap the list at its size hint, so a
        # taller panel just grew its own empty space.
        self._warning_list.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        self._layout.addWidget(self._warning_list, 1)

        self._rebuild_type_menu()
        self._rebuild_employee_menu()
        self._rebuild_weekday_menu()
        self._render()

    # ------------------------------------------------------------------
    # Header
    # ------------------------------------------------------------------

    def _setup_header(self) -> None:
        header = QHBoxLayout()
        self._layout.addLayout(header)

        self._label = QLabel("Warnungen")
        header.addWidget(self._label)

        self._count_label = QLabel()
        header.addWidget(self._count_label)

        header.addStretch(1)

        # Without this the three buttons read as bare category names, with
        # nothing saying they narrow the list down.
        self._filter_label = QLabel("Filter:")
        header.addWidget(self._filter_label)

        self._type_button, self._type_menu = self._make_filter_button(
            "Typen", "Nur die ausgewählten Warnungstypen anzeigen"
        )
        self._employee_button, self._employee_menu = self._make_filter_button(
            "Mitarbeiter", "Nur Warnungen zu den ausgewählten Mitarbeitern anzeigen"
        )
        self._weekday_button, self._weekday_menu = self._make_filter_button(
            "Tage", "Nur Warnungen zu den ausgewählten Wochentagen anzeigen"
        )
        for button in (self._type_button, self._employee_button, self._weekday_button):
            header.addWidget(button)

        self._reset_button = QPushButton("Zurücksetzen")
        self._reset_button.setToolTip("Alle Filter aufheben und wieder alle Warnungen anzeigen")
        self._reset_button.clicked.connect(self.clear_filter)
        header.addWidget(self._reset_button)

        self._collapse_button = make_toggle_button(COLLAPSE_DOWN, "Warnungen ausblenden")
        self._collapse_button.clicked.connect(lambda: self.set_collapsed(not self._collapsed))
        header.addWidget(self._collapse_button)

        # Everything that only makes sense with the list on screen.
        self._filter_widgets = [
            self._filter_label,
            self._type_button,
            self._employee_button,
            self._weekday_button,
            self._reset_button,
        ]

    def _make_filter_button(self, text: str, tooltip: str) -> tuple[QToolButton, FilterMenu]:
        button = QToolButton()
        button.setText(text)
        button.setToolTip(tooltip)
        button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = FilterMenu(button)
        button.setMenu(menu)
        return button, menu

    def _fill_menu(
        self,
        menu: FilterMenu,
        entries: list[tuple[object, str]],
        hidden_set: set,
        on_toggled,
    ) -> None:
        """Populate one filter menu with Alle/Keine plus a checkbox per entry."""
        menu.clear()

        select_all = menu.addAction("Alle")
        select_none = menu.addAction("Keine")
        select_all.triggered.connect(lambda: self._set_all(entries, on_toggled, hidden=False))
        select_none.triggered.connect(lambda: self._set_all(entries, on_toggled, hidden=True))
        menu.addSeparator()

        for value, label in entries:
            action = QAction(label, menu)
            action.setCheckable(True)
            action.setChecked(value not in hidden_set)
            # `checked` is the new state, so hidden is its inverse.
            action.triggered.connect(lambda checked, v=value: (on_toggled(v, not checked), self._render()))
            menu.addAction(action)

    def _set_all(self, entries: list[tuple[object, str]], on_toggled, hidden: bool) -> None:
        for value, _ in entries:
            on_toggled(value, hidden)
        self._refresh_menu_checks()
        self._render()

    # ------------------------------------------------------------------
    # Menu contents
    # ------------------------------------------------------------------

    def _type_entries(self) -> list[tuple[object, str]]:
        return [(warning_type, WARNING_TYPE_LABELS[warning_type]) for warning_type in WarningType]

    def _employee_entries(self) -> list[tuple[object, str]]:
        entries: list[tuple[object, str]] = [(employee_id, employee.name) for employee_id, employee in self._employees]
        # Warnings that belong to no one employee, e.g. understaffing.
        entries.append((None, GENERAL_EMPLOYEE_LABEL))
        return entries

    def _weekday_entries(self) -> list[tuple[object, str]]:
        entries: list[tuple[object, str]] = [(weekday, weekday.value) for weekday in Weekday]
        # Warnings that belong to no single day, e.g. weekly target hours.
        entries.append((None, WHOLE_WEEK_LABEL))
        return entries

    def _rebuild_type_menu(self) -> None:
        self._fill_menu(
            self._type_menu,
            self._type_entries(),
            self._filter.hidden_types,
            lambda value, hidden: self._filter.set_hidden(hidden, warning_type=value),
        )

    def _rebuild_employee_menu(self) -> None:
        self._fill_menu(
            self._employee_menu,
            self._employee_entries(),
            self._filter.hidden_employee_ids,
            lambda value, hidden: self._filter.set_hidden(hidden, employee_id=value),
        )

    def _rebuild_weekday_menu(self) -> None:
        self._fill_menu(
            self._weekday_menu,
            self._weekday_entries(),
            self._filter.hidden_weekdays,
            lambda value, hidden: self._filter.set_hidden(hidden, weekday=value),
        )

    def _refresh_menu_checks(self) -> None:
        """Push the filter back onto the checkboxes after a bulk change."""
        for menu, entries, hidden_set in (
            (self._type_menu, self._type_entries(), self._filter.hidden_types),
            (self._employee_menu, self._employee_entries(), self._filter.hidden_employee_ids),
            (self._weekday_menu, self._weekday_entries(), self._filter.hidden_weekdays),
        ):
            checkable = [action for action in menu.actions() if action.isCheckable()]
            for action, (value, _) in zip(checkable, entries):
                action.setChecked(value not in hidden_set)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def set_employees(self, employees: list[tuple[ID, Employee]]) -> None:
        if employees == self._employees:
            return
        self._employees = list(employees)
        # An employee that is gone should not stay hidden forever; a new one
        # is visible by default because the filter stores exclusions.
        known = {employee_id for employee_id, _ in self._employees} | {None}
        self._filter.hidden_employee_ids &= known
        self._rebuild_employee_menu()
        self._render()

    def set_warnings(self, warnings: list[ScheduleWarning]) -> None:
        self._all_warnings = list(warnings)
        self._render()

    def is_collapsed(self) -> bool:
        return self._collapsed

    def set_collapsed(self, collapsed: bool) -> None:
        if collapsed == self._collapsed:
            return
        self._collapsed = collapsed

        # The title and the count stay, so a collapsed panel still says how
        # many warnings are waiting.
        self._warning_list.setVisible(not collapsed)
        for widget in self._filter_widgets:
            widget.setVisible(not collapsed)

        self._collapse_button.setText(EXPAND_UP if collapsed else COLLAPSE_DOWN)
        self._collapse_button.setToolTip("Warnungen einblenden" if collapsed else "Warnungen ausblenden")

        self.updateGeometry()
        self.collapsed_changed.emit(collapsed)

    def clear_filter(self) -> None:
        self._filter.clear()
        self._refresh_menu_checks()
        self._render()

    @property
    def filter(self) -> WarningFilter:
        return self._filter

    def visible_warnings(self) -> list[ScheduleWarning]:
        return self._filter.apply(self._all_warnings)

    # ------------------------------------------------------------------
    # Rendering
    # ------------------------------------------------------------------

    def _render(self) -> None:
        visible = self.visible_warnings()
        total = len(self._all_warnings)

        self._update_counts(len(visible), total)
        self._update_button_labels()

        self._warning_list.clear()

        if not visible:
            # Saying so matters: an empty list because of a filter looks
            # exactly like an empty list because the plan is fine.
            message = (
                "Keine Warnungen für die aktuelle Filterauswahl."
                if total and self._filter.is_active
                else "Keine Warnungen!"
            )
            self._warning_list.addItem(QListWidgetItem(message))
            return

        for warning in visible:
            severity = SEVERITY_MAP[warning.warning_type]
            item = QListWidgetItem(f"{_SEVERITY_SYMBOLS[severity]} {warning.message}")
            item.setForeground(_SEVERITY_COLORS[severity])
            self._warning_list.addItem(item)

    def _update_counts(self, visible: int, total: int) -> None:
        self._count_label.setText(f"({visible} von {total})" if self._filter.is_active else f"({total})")
        self._reset_button.setEnabled(self._filter.is_active)
        self._reset_button.setVisible(not self._collapsed)

    def _update_button_labels(self) -> None:
        for button, text, entries, hidden_set in (
            (self._type_button, "Typen", self._type_entries(), self._filter.hidden_types),
            (self._employee_button, "Mitarbeiter", self._employee_entries(), self._filter.hidden_employee_ids),
            (self._weekday_button, "Tage", self._weekday_entries(), self._filter.hidden_weekdays),
        ):
            hidden = sum(1 for value, _ in entries if value in hidden_set)
            button.setText(f"{text} ({len(entries) - hidden}/{len(entries)})" if hidden else text)
