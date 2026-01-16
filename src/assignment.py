from dataclasses import dataclass

from .timespan import Timespan
from .types import ID


@dataclass
class Assignment:
    employee_id: ID
    task_id: ID
    timespan: Timespan
    note: str = ""
