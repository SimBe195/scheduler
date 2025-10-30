from dataclasses import dataclass
from .timespan import Timespan

TaskId = int


@dataclass
class Task:
    name: str
    timeslots: list[Timespan]


class TaskManager:
    def __init__(self) -> None:
        self._tasks: dict[TaskId, Task] = {}

    def _get_next_id(self) -> TaskId:
        if not self._tasks:
            return 0
        return max(self._tasks.keys()) + 1

    def add_task(self, task: Task) -> None:
        self._tasks[self._get_next_id()] = task

    def get_task(self, task_id: TaskId) -> Task:
        return self._tasks[task_id]

    def all_tasks(self) -> list[tuple[TaskId, Task]]:
        return list(self._tasks.items())

    def has_id(self, task_id: TaskId) -> bool:
        return task_id in self._tasks
