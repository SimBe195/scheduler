from .assignment import Assignment
from .employee import Employee
from .manager import Manager
from .task import Task
from .types import ID, Weekday


class DailySchedule:
    def __init__(self):
        self.task_manager = Manager[Task]()
        self.assignment_manager = Manager[Assignment]()

    def employee_assigned_minutes(self, employee_id: ID) -> float:
        total_minutes = 0
        for _, assignment in self.assignment_manager.all():
            if assignment.employee_id == employee_id:
                total_minutes += assignment.timespan.total_minutes()

        return total_minutes

    def assignment_is_possible(self, assignment: Assignment) -> bool:
        # Check whether the employee is assigned somewhere else at the same time
        for _, other_assignment in self.assignment_manager.all():
            if not assignment.timespan.overlaps(other_assignment.timespan):
                continue
            if assignment.employee_id == other_assignment.employee_id:
                return False

        # Check whether the maximum people count of the assigned task is broken
        task = self.task_manager.get(assignment.task_id)
        for slot in task.slots:
            if not slot.overlaps(assignment.timespan):
                continue
            if slot.start > assignment.timespan.start or slot.end < assignment.timespan.end:
                return False
            max_allowed = slot.max_people
            overlapped_assignments = 0
            for _, other_assignment in self.assignment_manager.all():
                if other_assignment.task_id != assignment.task_id:
                    continue
                if assignment.timespan.overlaps(other_assignment.timespan):
                    overlapped_assignments += 1
            if overlapped_assignments >= max_allowed:
                return False

        return True


class ScheduleModel:
    def __init__(self):
        self.employee_manager = Manager[Employee]()
        self.daily_schedules = {
            Weekday.MONDAY: DailySchedule(),
            Weekday.TUESDAY: DailySchedule(),
            Weekday.WEDNESDAY: DailySchedule(),
            Weekday.THURSDAY: DailySchedule(),
            Weekday.FRIDAY: DailySchedule(),
        }

    def employee_assigned_minutes(self, employee_id: ID) -> float:
        return sum(
            daily_schedule.employee_assigned_minutes(employee_id) for daily_schedule in self.daily_schedules.values()
        )

    def get_daily_schedule(self, weekday: Weekday) -> DailySchedule:
        return self.daily_schedules[weekday]
