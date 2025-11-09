from PySide6.QtWidgets import QMessageBox, QWidget


def confirm(message: str, parent: QWidget | None = None) -> bool:
    return (
        QMessageBox.question(
            parent,
            "Aktion bestätigen",
            message,
            buttons=QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            defaultButton=QMessageBox.StandardButton.No,
        )
        == QMessageBox.StandardButton.Yes
    )
