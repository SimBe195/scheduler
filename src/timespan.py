from dataclasses import dataclass

from PySide6.QtCore import QTime


@dataclass
class Timespan:
    start: QTime
    end: QTime

    def total_minutes(self) -> int:
        return self.start.secsTo(self.end) // 60

    def contains(self, time: QTime) -> bool:
        return self.start <= time < self.end

    def overlaps(self, other: "Timespan") -> bool:
        return self.overlap_minutes(other) > 0

    def overlap_minutes(self, other: "Timespan") -> float:
        return max(self.start, other.start).secsTo(min(self.end, other.end)) / 60

    def __lt__(self, other: "Timespan") -> bool:
        return self.start < other.start


@dataclass
class GroupTimespan(Timespan):
    min_people: int
    max_people: int
