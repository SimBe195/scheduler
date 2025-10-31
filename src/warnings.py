from dataclasses import dataclass
from enum import Enum, auto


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


@dataclass
class ScheduleWarning:
    warning_type: WarningType
    message: str
