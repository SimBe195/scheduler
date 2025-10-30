from dataclasses import dataclass

from .employee import EmployeeId
from .task import TaskId
from .timespan import Timespan


@dataclass
class Assignment:
    employee_id: EmployeeId
    task_id: TaskId
    timespan: Timespan
