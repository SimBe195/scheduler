from dataclasses import dataclass

from PySide6.QtGui import QColor

from .types import ID


@dataclass
class Employee:
    name: str
    total_minutes: int


def employee_color(employee_id: ID) -> QColor:
    return QColor.fromHsv((employee_id * 55) % 255, 150, 220)
