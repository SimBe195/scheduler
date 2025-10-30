from enum import Enum, auto
from .employee import EmployeeManager
from .assignment import Assignment
from .task import TaskManager


class Weekday(Enum):
    MONDAY = auto()
    TUESDAY = auto()
    WEDNESDAY = auto()
    THURSDAY = auto()
    FRIDAY = auto()


class DailySchedule:
    def __init__(self):
        self.task_manager = TaskManager()
        self.assignments: list[Assignment] = []


class ScheduleModel:
    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.daily_schedules = {
            Weekday.MONDAY: DailySchedule(),
            Weekday.TUESDAY: DailySchedule(),
            Weekday.WEDNESDAY: DailySchedule(),
            Weekday.THURSDAY: DailySchedule(),
            Weekday.FRIDAY: DailySchedule(),
        }

    def get_daily_schedule(self, weekday: Weekday) -> DailySchedule:
        return self.daily_schedules[weekday]
