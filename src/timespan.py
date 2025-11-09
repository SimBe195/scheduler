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

    def intersection(self, other: "Timespan") -> "Timespan | None":
        start = max(self.start, other.start)
        end = min(self.end, other.end)

        if start >= end:
            return None

        return Timespan(start, end)

    def overlap_minutes(self, other: "Timespan") -> float:
        return max(self.start, other.start).secsTo(min(self.end, other.end)) / 60

    def __lt__(self, other: "Timespan") -> bool:
        return self.start < other.start

    def __str__(self) -> str:
        return f"{self.start.toString('HH:mm')} - {self.end.toString('HH:mm')} Uhr"


@dataclass
class GroupTimespan(Timespan):
    min_people: int
    max_people: int
