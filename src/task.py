from dataclasses import dataclass

from .timespan import GroupTimespan


@dataclass
class Task:
    name: str
    slots: list[GroupTimespan]

    @property
    def min_people(self) -> int:
        if not self.slots:
            return 0
        return min(slot.min_people for slot in self.slots)

    @property
    def max_people(self) -> int:
        if not self.slots:
            return 0
        return max(slot.max_people for slot in self.slots)
