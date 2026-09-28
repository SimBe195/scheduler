"""Times and spans of time, with no dependency on the UI toolkit."""

from dataclasses import dataclass

# Resolution used for input snapping and staffing scans.
STEP_MINUTES = 5

MINUTES_PER_HOUR = 60
MINUTES_PER_DAY = 24 * MINUTES_PER_HOUR
LAST_MINUTE_OF_DAY = MINUTES_PER_DAY - 1


@dataclass(frozen=True, order=True)
class Time:
    """A time of day, held as minutes since midnight.

    The schedule never needs dates or seconds, and counting in minutes means
    arithmetic cannot silently wrap past midnight the way ``QTime.addSecs``
    does.
    """

    minutes: int

    def __post_init__(self) -> None:
        if not 0 <= self.minutes <= LAST_MINUTE_OF_DAY:
            raise ValueError(f"{self.minutes} is not a minute of the day")

    @classmethod
    def of(cls, hour: int, minute: int = 0) -> "Time":
        return cls(hour * MINUTES_PER_HOUR + minute)

    @classmethod
    def parse(cls, text: str) -> "Time":
        """Read ``"HH:mm"``. Raises ValueError on anything else."""
        hours, _, minutes = text.partition(":")
        return cls.of(int(hours), int(minutes))

    @property
    def hour(self) -> int:
        return self.minutes // MINUTES_PER_HOUR

    @property
    def minute(self) -> int:
        return self.minutes % MINUTES_PER_HOUR

    def shifted(self, minutes: int) -> "Time":
        """Move by whole minutes, stopping at either end of the day."""
        return Time(max(0, min(self.minutes + minutes, LAST_MINUTE_OF_DAY)))

    def minutes_until(self, other: "Time") -> int:
        """Minutes from this time to ``other``; negative if it is earlier."""
        return other.minutes - self.minutes

    def snapped(self, step_minutes: int = STEP_MINUTES) -> "Time":
        """Round to the nearest multiple of ``step_minutes``."""
        snapped = round(self.minutes / step_minutes) * step_minutes
        return Time(min(snapped, LAST_MINUTE_OF_DAY))

    def is_aligned(self, step_minutes: int = STEP_MINUTES) -> bool:
        return self.minutes % step_minutes == 0

    def __str__(self) -> str:
        return f"{self.hour:02d}:{self.minute:02d}"


@dataclass
class Timespan:
    start: Time
    end: Time

    def total_minutes(self) -> int:
        return self.start.minutes_until(self.end)

    def contains(self, time: Time) -> bool:
        return self.start <= time < self.end

    def overlaps(self, other: "Timespan") -> bool:
        return self.overlap_minutes(other) > 0

    def is_aligned(self, step_minutes: int = STEP_MINUTES) -> bool:
        return self.start.is_aligned(step_minutes) and self.end.is_aligned(step_minutes)

    def concurrent_overlaps(self, others: list["Timespan"]) -> int:
        max_concurrent = 0
        tick = self.start
        while tick < self.end:
            concurrent = sum(1 for other in others if other.contains(tick))
            max_concurrent = max(max_concurrent, concurrent)
            tick = tick.shifted(STEP_MINUTES)

        return max_concurrent

    def intersection(self, other: "Timespan") -> "Timespan | None":
        start = max(self.start, other.start)
        end = min(self.end, other.end)

        if start >= end:
            return None

        return Timespan(start, end)

    def overlap_minutes(self, other: "Timespan") -> int:
        return max(self.start, other.start).minutes_until(min(self.end, other.end))

    def __lt__(self, other: "Timespan") -> bool:
        return self.start < other.start

    def __str__(self) -> str:
        return f"{self.start} - {self.end} Uhr"


@dataclass
class GroupTimespan(Timespan):
    min_people: int
    max_people: int


def format_minutes(total_minutes: int) -> str:
    """A duration as ``HH:mm``; may run past 24 hours."""
    return f"{total_minutes // MINUTES_PER_HOUR:02d}:{total_minutes % MINUTES_PER_HOUR:02d}"
