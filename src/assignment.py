from dataclasses import dataclass

from .employee import Employee
from .task import Task
from datetime import time


@dataclass
class Assignment:
    employee: Employee
    task: Task
    timespan: tuple[time, time]
