from dataclasses import dataclass

from PySide6.QtCore import QTime

# All times entered anywhere in the application are snapped to this grid.
# The tick-based scans (concurrent_overlaps, the staffing checks in
# schedule_model) sample at exactly this resolution, so they are only exact as
# long as every start and end time is a multiple of it.
STEP_MINUTES = 5


def minutes_of_day(time: QTime) -> int:
    return time.hour() * 60 + time.minute()


def snap_to_step(time: QTime, step_minutes: int = STEP_MINUTES) -> QTime:
    """Round a time to the nearest multiple of ``step_minutes``.

    Clamped to 23:59 so that rounding up near midnight cannot produce the
    invalid QTime(24, 0).
    """
    snapped = round(minutes_of_day(time) / step_minutes) * step_minutes
    snapped = min(snapped, 23 * 60 + 59)
    return QTime(snapped // 60, snapped % 60)


def is_aligned(time: QTime, step_minutes: int = STEP_MINUTES) -> bool:
    return minutes_of_day(time) % step_minutes == 0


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

    def is_aligned(self, step_minutes: int = STEP_MINUTES) -> bool:
        return is_aligned(self.start, step_minutes) and is_aligned(self.end, step_minutes)

    def concurrent_overlaps(self, others: list["Timespan"]) -> int:
        max_concurrent = 0
        tick = self.start
        while tick < self.end:
            concurrent = 0
            for other in others:
                if other.contains(tick):
                    concurrent += 1
            max_concurrent = max(max_concurrent, concurrent)
            tick = tick.addSecs(STEP_MINUTES * 60)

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
    return f"{total_minutes // 60:02d}:{total_minutes % 60:02d}"
