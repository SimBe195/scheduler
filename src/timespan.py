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

    def concurrent_overlaps(self, others: list["Timespan"]) -> int:
        max_concurrent = 0
        tick = self.start
        while tick < self.end:
            concurrent = 0
            for other in others:
                if other.contains(tick):
                    concurrent += 1
            max_concurrent = max(max_concurrent, concurrent)
            tick = tick.addSecs(5 * 60)

        return max_concurrent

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


def format_minutes(total_minutes: int) -> str:
    return f"{total_minutes//60:02d}:{total_minutes%60:02d}"
