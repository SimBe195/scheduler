from dataclasses import dataclass

from PySide6.QtGui import QColor

EmployeeId = int


@dataclass
class Employee:
    name: str
    total_hours: int


class EmployeeManager:
    def __init__(self) -> None:
        self._employees: dict[EmployeeId, Employee] = {}

    def _get_next_id(self) -> EmployeeId:
        if not self._employees:
            return 0
        return max(self._employees.keys()) + 1

    def add_employee(self, employee: Employee) -> None:
        self._employees[self._get_next_id()] = employee

    def get_employee(self, employee_id: EmployeeId) -> Employee:
        return self._employees[employee_id]

    def all_employees(self) -> list[tuple[EmployeeId, Employee]]:
        return list(self._employees.items())


def employee_color(employee_id: EmployeeId) -> QColor:
    return QColor.fromHsv((employee_id * 55) % 255, 150, 220)
