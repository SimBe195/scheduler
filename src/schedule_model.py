from PySide6.QtCore import QTime
from .timespan import Timespan
from .assignment import Assignment
from .employee import Employee
from .manager import Manager
from .task import Task
from .types import ID, Weekday
from .warnings import ScheduleWarning, WarningType


class AssignmentFailedException(Exception):
    pass


class DailySchedule:
    def __init__(self):
        self.task_manager = Manager[Task]()
        self.assignment_manager = Manager[Assignment]()

    def assignments_for_employee(self, employee_id: ID) -> list[tuple[ID, Assignment]]:
        result = []
        for assignment_id, assignment in self.assignment_manager.all():
            if assignment.employee_id == employee_id:
                result.append((assignment_id, assignment))
        return result

    def employee_assigned_minutes(self, employee_id: ID) -> float:
        total_minutes = 0
        for _, assignment in self.assignment_manager.all():
            if assignment.employee_id == employee_id:
                total_minutes += assignment.timespan.total_minutes()

        return total_minutes

    def assignment_fits_a_slot(self, assignment: Assignment) -> bool:
        task = self.task_manager.get(assignment.task_id)
        for slot in task.slots:
            if not slot.overlaps(assignment.timespan):
                continue
            if slot.start <= assignment.timespan.start and slot.end >= assignment.timespan.end:
                return True

        return False

    def add_assignment(self, assignment: Assignment) -> None:
        # Check whether the employee is assigned somewhere else at the same time
        for _, other_assignment in self.assignment_manager.all():
            if not assignment.timespan.overlaps(other_assignment.timespan):
                continue
            if assignment.employee_id == other_assignment.employee_id:
                other_task = self.task_manager.get(other_assignment.task_id)
                raise AssignmentFailedException(
                    f'Zuteilung nicht möglich, da bereits eine andere Zuteilung zu Aufgabe "{other_task.name}" im Zeitraum {other_assignment.timespan} vorliegt.'
                )

        # Check whether the maximum people count of the assigned task is broken
        task = self.task_manager.get(assignment.task_id)
        for slot in task.slots:
            if not slot.overlaps(assignment.timespan):
                continue
            if slot.start > assignment.timespan.start or slot.end < assignment.timespan.end:
                raise AssignmentFailedException(
                    f"Zeitraum {assignment.timespan} für Zuteilung passt nicht in Slot von {slot}."
                )
            max_allowed = slot.max_people
            tick = assignment.timespan.start
            while tick < assignment.timespan.end:
                overlapped_assignments = 0
                for _, other_assignment in self.assignment_manager.all():
                    if other_assignment.task_id != assignment.task_id:
                        continue
                    if other_assignment.timespan.contains(tick):
                        overlapped_assignments += 1
                if overlapped_assignments >= max_allowed:
                    raise AssignmentFailedException(
                        f"Zuteilung nicht möglich, da zu Zeitpunkt {tick.toString('HH:mm')} bereits die maximale Personenzahl von {max_allowed} erreicht ist."
                    )
                tick = tick.addSecs(5 * 60)

        self.assignment_manager.add(assignment)

    def edit_task(self, task_id: ID, task: Task) -> None:
        if not self.task_manager.has_id(task_id):
            self.task_manager.set(task_id, task)
            return

        removed_assignments = []
        new_assignments = []
        for assignment_id, assignment in self.assignment_manager.all():
            if assignment.task_id != task_id:
                continue
            removed_assignments.append(assignment_id)

            for slot in task.slots:
                intersection = assignment.timespan.intersection(slot)
                if intersection is not None:
                    new_assignments.append(
                        Assignment(
                            employee_id=assignment.employee_id,
                            task_id=task_id,
                            timespan=intersection,
                            note=assignment.note,
                        )
                    )

        for assignment_id in removed_assignments:
            self.assignment_manager.remove(assignment_id)

        for assignment in new_assignments:
            self.assignment_manager.add(assignment)

        self.task_manager.set(task_id, task)

    def remove_task(self, task_id: ID) -> None:
        removed_assignments = []
        for assignment_id, assignment in self.assignment_manager.all():
            if assignment.task_id == task_id:
                removed_assignments.append(assignment_id)

        for assignment_id in removed_assignments:
            self.assignment_manager.remove(assignment_id)

        self.task_manager.remove(task_id)

    def remove_employee(self, employee_id: ID) -> None:
        removed_assignments = []
        for assignment_id, assignment in self.assignment_manager.all():
            if assignment.employee_id == employee_id:
                removed_assignments.append(assignment_id)

        for assignment_id in removed_assignments:
            self.assignment_manager.remove(assignment_id)

    def clear(self) -> None:
        self.task_manager.clear()
        self.assignment_manager.clear()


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

    def set_daily_schedule(self, weekday: Weekday, daily_schedule: DailySchedule) -> None:
        self.daily_schedules[weekday] = daily_schedule

    def clear(self) -> None:
        self.employee_manager.clear()
        for schedule in self.daily_schedules.values():
            schedule.clear()

    def add_employee(self, employee: Employee) -> None:
        self.employee_manager.add(employee)

    def set_employee(self, employee_id: ID, employee: Employee) -> None:
        self.employee_manager.set(employee_id, employee)

    def remove_employee(self, employee_id: ID) -> None:
        self.employee_manager.remove(employee_id)

        for weekday in Weekday:
            self.get_daily_schedule(weekday=weekday).remove_employee(employee_id)

    def add_task(self, weekday: Weekday, task: Task) -> None:
        self.get_daily_schedule(weekday=weekday).task_manager.add(task)

    def set_task(self, weekday: Weekday, task_id: ID, task: Task) -> None:
        self.get_daily_schedule(weekday=weekday).task_manager.set(task_id, task)

    def remove_task(self, weekday: Weekday, task_id: ID) -> None:
        self.get_daily_schedule(weekday=weekday).remove_task(task_id)

    def set_task_order(self, weekday: Weekday, order: list[ID]) -> None:
        self.get_daily_schedule(weekday=weekday).task_manager.set_order(order)

    def add_assignment(self, weekday: Weekday, assignment: Assignment) -> None:
        return self.get_daily_schedule(weekday=weekday).add_assignment(assignment)

    def set_employee_order(self, order: list[ID]) -> None:
        self.employee_manager.set_order(order)

    def all_employees(self) -> list[tuple[ID, Employee]]:
        return self.employee_manager.all()

    def all_tasks(self, weekday: Weekday) -> list[tuple[ID, Task]]:
        return self.get_daily_schedule(weekday=weekday).task_manager.all()

    def all_assignments(self, weekday: Weekday) -> list[tuple[ID, Assignment]]:
        return self.get_daily_schedule(weekday=weekday).assignment_manager.all()

    def remove_assignments_for_employees(self, employee_ids: list[ID], weekdays: list[Weekday]) -> int:
        if not employee_ids or not weekdays:
            return 0

        employee_set = set(employee_ids)
        removed = 0
        for weekday in weekdays:
            daily_schedule = self.get_daily_schedule(weekday=weekday)
            removed_ids = [
                assignment_id
                for assignment_id, assignment in daily_schedule.assignment_manager.all()
                if assignment.employee_id in employee_set
            ]
            for assignment_id in removed_ids:
                daily_schedule.assignment_manager.remove(assignment_id)
                removed += 1

        return removed

    def compute_warnings(self) -> list[ScheduleWarning]:
        warnings = []

        for employee_id, employee in self.employee_manager.all():
            assigned_minutes = self.employee_assigned_minutes(employee_id)
            delta = assigned_minutes - employee.total_minutes

            if delta < 0:
                warnings.append(
                    ScheduleWarning(
                        warning_type=WarningType.EMPLOYEE_UNDER_HOURS,
                        message=f'Mitarbeiter "{employee.name}" unterschreitet die Soll-Stunden um {(-delta)//60:02d}:{(-delta)%60:02d} Stunden.',
                    )
                )
            elif delta > 0:
                warnings.append(
                    ScheduleWarning(
                        warning_type=WarningType.EMPLOYEE_UNDER_HOURS,
                        message=f'Mitarbeiter "{employee.name}" überschreitet die Soll-Stunden um {delta//60:02d}:{delta%60:02d} Stunden.',
                    )
                )

        for weekday, daily_schedule in self.daily_schedules.items():
            task_assigns: dict[ID, list[ID]] = {}
            employee_assigns: dict[ID, list[ID]] = {}

            for assignment_id, assignment in daily_schedule.assignment_manager.all():
                task_assigns.setdefault(assignment.task_id, []).append(assignment_id)
                employee_assigns.setdefault(assignment.employee_id, []).append(assignment_id)

            for task_id, task in daily_schedule.task_manager.all():
                for slot in task.slots:
                    if slot.min_people <= 0:
                        continue

                    understaffed_timespans: list[Timespan] = []
                    curr_span_start: QTime | None = None
                    curr_time = slot.start
                    while curr_time < slot.end:
                        assigns_at_time = 0
                        for assignment_id in task_assigns.get(task_id, []):
                            assignment = daily_schedule.assignment_manager.get(assignment_id)
                            if assignment.timespan.contains(curr_time):
                                assigns_at_time += 1

                        if assigns_at_time < slot.min_people:
                            if curr_span_start is None:
                                curr_span_start = curr_time
                        else:
                            if curr_span_start is not None:
                                understaffed_timespans.append(Timespan(curr_span_start, curr_time))
                                curr_span_start = None

                        curr_time = curr_time.addSecs(60 * 5)

                    if curr_span_start is not None:
                        understaffed_timespans.append(Timespan(curr_span_start, curr_time))

                    for span in understaffed_timespans:
                        warnings.append(
                            ScheduleWarning(
                                warning_type=WarningType.SLOT_UNDERSTAFFED,
                                message=f"Aufgabe \"{task.name}\" am {weekday.value} ist von {span.start.toString('HH:mm')} Uhr bis {span.end.toString('HH:mm')} Uhr unterbesetzt.",
                            )
                        )

            for employee_id, employee in self.employee_manager.all():
                if employee_id not in employee_assigns:
                    continue

                assignments = list(daily_schedule.assignment_manager.get(id) for id in employee_assigns[employee_id])
                assignments.sort(key=lambda assign: assign.timespan.start)

                runs: list[Timespan] = []
                breaks: list[Timespan] = []

                curr_run_start = assignments[0].timespan.start
                curr_run_end = assignments[0].timespan.end

                for assignment in assignments[1:]:
                    if assignment.timespan.start < curr_run_end:
                        warnings.append(
                            ScheduleWarning(
                                warning_type=WarningType.EMPLOYEE_DUAL_ASSIGNED,
                                message=f"Mitarbeiter \"{employee.name}\" hat von {assignment.timespan.start.toString('HH:mm')} Uhr bis {curr_run_end.toString('HH:mm')} Uhr zwei Aufgaben gleichzeitig zugewiesen.",
                            )
                        )
                    elif assignment.timespan.start > curr_run_end:
                        runs.append(Timespan(curr_run_start, curr_run_end))
                        breaks.append(Timespan(curr_run_end, assignment.timespan.start))
                        curr_run_start = assignment.timespan.start
                    curr_run_end = assignment.timespan.end

                runs.append(Timespan(curr_run_start, curr_run_end))

                for run in runs:
                    if run.total_minutes() > 6 * 60:
                        warnings.append(
                            ScheduleWarning(
                                warning_type=WarningType.NO_BREAK,
                                message=f"Mitarbeiter \"{employee.name}\" arbeitet am {weekday.value} von {run.start.toString('HH:mm')} Uhr bis {run.end.toString('HH:mm')} Uhr ohne Pause.",
                            )
                        )

                    if run.total_minutes() <= 60:
                        warnings.append(
                            ScheduleWarning(
                                warning_type=WarningType.SHORT_WORKTIME,
                                message=f"Mitarbeiter \"{employee.name}\" hat am {weekday.value} einen kurzen Arbeitsabschnitt von {run.start.toString('HH:mm')} Uhr bis {run.end.toString('HH:mm')} Uhr.",
                            )
                        )

                if len(breaks) > 1:
                    warnings.append(
                        ScheduleWarning(
                            warning_type=WarningType.MULTIPLE_BREAKS,
                            message=f'Mitarbeiter "{employee.name}" hat am {weekday.value} {len(breaks)} Pausen.',
                        )
                    )

                for break_span in breaks:
                    if break_span.total_minutes() > 30:
                        warnings.append(
                            ScheduleWarning(
                                warning_type=WarningType.MULTIPLE_BREAKS,
                                message=f'Mitarbeiter "{employee.name}" hat am {weekday.value} eine Pause mit einer Dauer von {break_span.total_minutes()} Minuten.',
                            )
                        )

        return warnings
