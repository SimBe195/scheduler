from dataclasses import dataclass

from PySide6.QtGui import QColor


@dataclass
class Employee:
    name: str
    total_minutes: int
    color: QColor
