from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from ..types import Weekday


class CopyDayDialog(QDialog):
    """Copy one weekday's tasks and assignments onto other weekdays."""

    def __init__(self, current_day: Weekday, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Tag kopieren")

        layout = QVBoxLayout(self)

        form = QFormLayout()
        self._source_input = QComboBox()
        for weekday in Weekday:
            self._source_input.addItem(weekday.value, weekday.name)
        self._source_input.setCurrentIndex(list(Weekday).index(current_day))
        self._source_input.currentIndexChanged.connect(self._on_source_changed)
        form.addRow(QLabel("Quelltag:"), self._source_input)
        layout.addLayout(form)

        target_group = QGroupBox("Zieltage")
        target_layout = QVBoxLayout()
        target_group.setLayout(target_layout)

        self._target_checkboxes: list[tuple[Weekday, QCheckBox]] = []
        for weekday in Weekday:
            checkbox = QCheckBox(weekday.value)
            checkbox.toggled.connect(self._update_ok_button)
            target_layout.addWidget(checkbox)
            self._target_checkboxes.append((weekday, checkbox))
        layout.addWidget(target_group)

        # Said plainly: this is a replace, not a merge.
        warning = QLabel("Die ausgewählten Zieltage werden vollständig ersetzt.")
        warning.setWordWrap(True)
        layout.addWidget(warning)

        button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self._ok_button = button_box.button(QDialogButtonBox.StandardButton.Ok)
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)

        self._on_source_changed()
        self.adjustSize()

    def _on_source_changed(self) -> None:
        """A day cannot be its own target, so that entry is taken out of play."""
        source = self.source_day()
        for weekday, checkbox in self._target_checkboxes:
            is_source = weekday is source
            if is_source:
                checkbox.setChecked(False)
            checkbox.setEnabled(not is_source)
        self._update_ok_button()

    def _update_ok_button(self) -> None:
        if self._ok_button is not None:
            self._ok_button.setEnabled(bool(self.target_days()))

    def source_day(self) -> Weekday:
        return Weekday[self._source_input.currentData()]

    def target_days(self) -> list[Weekday]:
        return [weekday for weekday, checkbox in self._target_checkboxes if checkbox.isChecked()]
