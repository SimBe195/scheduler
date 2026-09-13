from dataclasses import dataclass, field
from enum import Enum, auto

from .types import ID, Weekday


class WarningType(Enum):
    EMPLOYEE_UNDER_HOURS = auto()
    EMPLOYEE_OVER_HOURS = auto()
    EMPLOYEE_DUAL_ASSIGNED = auto()
    SLOT_UNDERSTAFFED = auto()
    NO_BREAK = auto()
    LONG_BREAK = auto()
    MULTIPLE_BREAKS = auto()
    SHORT_WORKTIME = auto()


class Severity(Enum):
    INFO = auto()
    WARNING = auto()
    ERROR = auto()


SEVERITY_MAP = {
    WarningType.EMPLOYEE_UNDER_HOURS: Severity.WARNING,
    WarningType.EMPLOYEE_OVER_HOURS: Severity.WARNING,
    WarningType.EMPLOYEE_DUAL_ASSIGNED: Severity.ERROR,
    WarningType.SLOT_UNDERSTAFFED: Severity.WARNING,
    WarningType.NO_BREAK: Severity.ERROR,
    WarningType.LONG_BREAK: Severity.INFO,
    WarningType.MULTIPLE_BREAKS: Severity.WARNING,
    WarningType.SHORT_WORKTIME: Severity.INFO,
}

# Short labels for the filter menu; the warnings themselves carry full sentences.
WARNING_TYPE_LABELS = {
    WarningType.EMPLOYEE_UNDER_HOURS: "Soll-Stunden unterschritten",
    WarningType.EMPLOYEE_OVER_HOURS: "Soll-Stunden überschritten",
    WarningType.EMPLOYEE_DUAL_ASSIGNED: "Doppelt zugeteilt",
    WarningType.SLOT_UNDERSTAFFED: "Unterbesetzt",
    WarningType.NO_BREAK: "Keine Pause",
    WarningType.LONG_BREAK: "Lange Pause",
    WarningType.MULTIPLE_BREAKS: "Mehrere Pausen",
    WarningType.SHORT_WORKTIME: "Kurzer Arbeitsabschnitt",
}

# Shown in the filter menus for warnings that belong to no one employee
# (understaffing) or to no single day (weekly hours).
GENERAL_EMPLOYEE_LABEL = "Allgemein"
WHOLE_WEEK_LABEL = "Ganze Woche"


@dataclass
class ScheduleWarning:
    warning_type: WarningType
    message: str
    # Which employee and which day this is about, where that is meaningful.
    # Understaffing belongs to no employee, weekly hours to no single day.
    employee_id: ID | None = None
    weekday: Weekday | None = None


@dataclass
class WarningFilter:
    """Which warnings the panel is hiding.

    Stores what is *excluded* rather than what is selected, so a warning type,
    employee or day that appears later is shown by default. Storing the
    selection instead would silently swallow warnings for an employee added
    after the filter was set.
    """

    hidden_types: set[WarningType] = field(default_factory=set)
    hidden_employee_ids: set[ID | None] = field(default_factory=set)
    hidden_weekdays: set[Weekday | None] = field(default_factory=set)

    @property
    def is_active(self) -> bool:
        return bool(self.hidden_types or self.hidden_employee_ids or self.hidden_weekdays)

    def accepts(self, warning: ScheduleWarning) -> bool:
        return (
            warning.warning_type not in self.hidden_types
            and warning.employee_id not in self.hidden_employee_ids
            and warning.weekday not in self.hidden_weekdays
        )

    def apply(self, warnings: list[ScheduleWarning]) -> list[ScheduleWarning]:
        return [warning for warning in warnings if self.accepts(warning)]

    def set_hidden(self, hidden: bool, *, warning_type=None, employee_id=..., weekday=...) -> None:
        """Hide or show one entry of one dimension.

        ``employee_id`` and ``weekday`` accept None as a real value (the
        "Allgemein" / "Ganze Woche" entries), so the sentinel for "not given"
        has to be something other than None.
        """
        if warning_type is not None:
            _toggle(self.hidden_types, warning_type, hidden)
        if employee_id is not ...:
            _toggle(self.hidden_employee_ids, employee_id, hidden)
        if weekday is not ...:
            _toggle(self.hidden_weekdays, weekday, hidden)

    def clear(self) -> None:
        self.hidden_types.clear()
        self.hidden_employee_ids.clear()
        self.hidden_weekdays.clear()


def _toggle(target: set, value, hidden: bool) -> None:
    if hidden:
        target.add(value)
    else:
        target.discard(value)
