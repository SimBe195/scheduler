from PySide6.QtCore import QTime

from .assignment import Assignment
from .employee import Employee
from .manager import Manager
from .task import Task
from .timespan import STEP_MINUTES, GroupTimespan, Timespan, format_minutes
from .types import ID, Weekday
from .warnings import ScheduleWarning, WarningType


class AssignmentFailedException(Exception):
    pass


MAX_RUN_MINUTES = 6 * 60
SHORT_RUN_MINUTES = 60
LONG_BREAK_MINUTES = 30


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

    def employee_assigned_minutes(self, employee_id: ID) -> int:
        total_minutes = 0
        for _, assignment in self.assignment_manager.all():
            if assignment.employee_id == employee_id:
                total_minutes += assignment.timespan.total_minutes()

        return total_minutes

    def slot_for(self, task_id: ID, timespan: Timespan) -> GroupTimespan | None:
        """The slot that fully contains ``timespan``, or None if there is none."""
        if not self.task_manager.has_id(task_id):
            return None
        for slot in self.task_manager.get(task_id).slots:
            if slot.start <= timespan.start and slot.end >= timespan.end:
                return slot
        return None

    def assignment_fits_a_slot(self, assignment: Assignment) -> bool:
        return self.slot_for(assignment.task_id, assignment.timespan) is not None

    def validate_assignment(
        self,
        assignment: Assignment,
        employee_manager: "Manager[Employee] | None" = None,
        ignore_ids: frozenset[ID] = frozenset(),
    ) -> None:
        """Raise AssignmentFailedException unless ``assignment`` may be stored.

        ``ignore_ids`` excludes existing assignments from the conflict checks,
        which is what lets an assignment be edited in place.
        """
        if not self.task_manager.has_id(assignment.task_id):
            raise AssignmentFailedException("Zuteilung verweist auf eine unbekannte Aufgabe.")

        if employee_manager is not None and not employee_manager.has_id(assignment.employee_id):
            raise AssignmentFailedException("Zuteilung verweist auf einen unbekannten Mitarbeiter.")

        timespan = assignment.timespan

        if timespan.start >= timespan.end:
            raise AssignmentFailedException(
                f"Ungültiger Zeitraum {timespan}: Die Startzeit muss vor der Endzeit liegen."
            )

        if not timespan.is_aligned():
            raise AssignmentFailedException(
                f"Ungültiger Zeitraum {timespan}: Zeiten müssen in {STEP_MINUTES}-Minuten-Schritten angegeben werden."
            )

        task = self.task_manager.get(assignment.task_id)
        slot = self.slot_for(assignment.task_id, timespan)
        if slot is None:
            raise AssignmentFailedException(f"Zeitraum {timespan} für Zuteilung passt in keinen Slot der Aufgabe.")

        # No employee may be in two places at once. Because `overlaps` is true
        # for any shared minute, this also rules out one assignment nested
        # inside another.
        for other_id, other in self.assignment_manager.all():
            if other_id in ignore_ids:
                continue
            if other.employee_id != assignment.employee_id:
                continue
            if not timespan.overlaps(other.timespan):
                continue
            other_task = self.task_manager.get(other.task_id)
            raise AssignmentFailedException(
                f'Zuteilung nicht möglich, da bereits eine andere Zuteilung zu Aufgabe "{other_task.name}" '
                f"im Zeitraum {other.timespan} vorliegt."
            )

        # The slot's maximum head count must hold at every point in time.
        # Only assignments belonging to this same slot are counted.
        concurrent_candidates = [
            other
            for other_id, other in self.assignment_manager.all()
            if other_id not in ignore_ids
            and other.task_id == assignment.task_id
            and self.slot_for(assignment.task_id, other.timespan) is slot
        ]

        tick = timespan.start
        while tick < timespan.end:
            overlapped = sum(1 for other in concurrent_candidates if other.timespan.contains(tick))
            if overlapped >= slot.max_people:
                raise AssignmentFailedException(
                    f'Zuteilung zu Aufgabe "{task.name}" nicht möglich, da zu Zeitpunkt '
                    f"{tick.toString('HH:mm')} bereits die maximale Personenzahl von "
                    f"{slot.max_people} erreicht ist."
                )
            tick = tick.addSecs(STEP_MINUTES * 60)

    def add_assignment(self, assignment: Assignment, employee_manager: "Manager[Employee] | None" = None) -> ID:
        self.validate_assignment(assignment, employee_manager=employee_manager)
        return self.assignment_manager.add(assignment)

    def replace_assignment(
        self,
        assignment_id: ID,
        assignment: Assignment,
        employee_manager: "Manager[Employee] | None" = None,
    ) -> None:
        """Validate ``assignment`` and, only if it holds, swap it in place.

        Keeping this a single operation is what stops a rejected edit from
        destroying the assignment it was meant to change.
        """
        if not self.assignment_manager.has_id(assignment_id):
            raise AssignmentFailedException("Die zu bearbeitende Zuteilung existiert nicht mehr.")
        self.validate_assignment(assignment, employee_manager=employee_manager, ignore_ids=frozenset({assignment_id}))
        self.assignment_manager.set(assignment_id, assignment)

    def restore_assignment(
        self,
        assignment_id: ID,
        assignment: Assignment,
        employee_manager: "Manager[Employee] | None" = None,
    ) -> None:
        """Validate ``assignment`` and store it under a caller-chosen id.

        Used when loading a file, where the stored ids are kept.
        """
        self.validate_assignment(assignment, employee_manager=employee_manager)
        self.assignment_manager.set(assignment_id, assignment)

    def edit_task(self, task_id: ID, task: Task) -> int:
        """Apply new task data, re-cutting existing assignments to the new slots.

        Returns the number of assignments that could not be kept.
        """
        if not self.task_manager.has_id(task_id):
            self.task_manager.set(task_id, task)
            return 0

        removed_assignments = []
        recut_assignments = []
        for assignment_id, assignment in self.assignment_manager.all():
            if assignment.task_id != task_id:
                continue
            removed_assignments.append(assignment_id)

            for slot in task.slots:
                intersection = assignment.timespan.intersection(slot)
                if intersection is not None:
                    recut_assignments.append(
                        Assignment(
                            employee_id=assignment.employee_id,
                            task_id=task_id,
                            timespan=intersection,
                            note=assignment.note,
                        )
                    )

        for assignment_id in removed_assignments:
            self.assignment_manager.remove(assignment_id)

        self.task_manager.set(task_id, task)

        dropped = len(removed_assignments)
        for assignment in recut_assignments:
            try:
                self.add_assignment(assignment)
            except AssignmentFailedException:
                continue
            dropped -= 1

        return max(0, dropped)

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
        self.daily_schedules = {weekday: DailySchedule() for weekday in Weekday}

    def employee_assigned_minutes(self, employee_id: ID) -> int:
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

    def add_employee(self, employee: Employee) -> ID:
        return self.employee_manager.add(employee)

    def set_employee(self, employee_id: ID, employee: Employee) -> None:
        self.employee_manager.set(employee_id, employee)

    def remove_employee(self, employee_id: ID) -> None:
        self.employee_manager.remove(employee_id)

        for weekday in Weekday:
            self.get_daily_schedule(weekday=weekday).remove_employee(employee_id)

    def add_task(self, weekday: Weekday, task: Task) -> ID:
        return self.get_daily_schedule(weekday=weekday).task_manager.add(task)

    def edit_task(self, weekday: Weekday, task_id: ID, task: Task) -> int:
        return self.get_daily_schedule(weekday=weekday).edit_task(task_id, task)

    def remove_task(self, weekday: Weekday, task_id: ID) -> None:
        self.get_daily_schedule(weekday=weekday).remove_task(task_id)

    def set_task_order(self, weekday: Weekday, order: list[ID]) -> None:
        self.get_daily_schedule(weekday=weekday).task_manager.set_order(order)

    def add_assignment(self, weekday: Weekday, assignment: Assignment) -> ID:
        return self.get_daily_schedule(weekday=weekday).add_assignment(
            assignment, employee_manager=self.employee_manager
        )

    def replace_assignment(self, weekday: Weekday, assignment_id: ID, assignment: Assignment) -> None:
        self.get_daily_schedule(weekday=weekday).replace_assignment(
            assignment_id, assignment, employee_manager=self.employee_manager
        )

    def remove_assignment(self, weekday: Weekday, assignment_id: ID) -> None:
        self.get_daily_schedule(weekday=weekday).assignment_manager.remove(assignment_id)

    def assignment_error(self, weekday: Weekday, assignment: Assignment, assignment_id: ID | None = None) -> str | None:
        """Why ``assignment`` could not be stored, or None if it could.

        Lets the grid colour a drag preview and the dialog explain a refusal,
        both using the rules the commit will actually be checked against.
        ``assignment_id`` is the assignment being replaced, if any, so an edit
        does not conflict with itself.
        """
        ignore_ids = frozenset() if assignment_id is None else frozenset({assignment_id})
        try:
            self.get_daily_schedule(weekday=weekday).validate_assignment(
                assignment, employee_manager=self.employee_manager, ignore_ids=ignore_ids
            )
        except AssignmentFailedException as error:
            return str(error)
        return None

    def can_replace_assignment(self, weekday: Weekday, assignment_id: ID, assignment: Assignment) -> bool:
        """Whether replace_assignment would succeed, without doing it."""
        return self.assignment_error(weekday, assignment, assignment_id) is None

    def copy_day(self, source: Weekday, targets: list[Weekday]) -> int:
        """Replace each target day with a copy of the source day.

        Tasks belong to a day, so the copy has to bring them along and remap
        the assignments onto the new task ids. Replacing wholesale rather than
        merging keeps the result predictable: the target ends up looking
        exactly like the source. Undo covers a mistake.

        Returns the number of assignments copied.
        """
        source_schedule = self.get_daily_schedule(weekday=source)
        copied = 0

        for target in targets:
            if target is source:
                continue

            daily_schedule = self.get_daily_schedule(weekday=target)
            daily_schedule.clear()

            task_id_map: dict[ID, ID] = {}
            for task_id, task in source_schedule.task_manager.all():
                # Deep copy: slots are mutable dataclasses, and a shared one
                # would let an edit on one day change another.
                slots = [GroupTimespan(s.start, s.end, s.min_people, s.max_people) for s in task.slots]
                task_id_map[task_id] = daily_schedule.task_manager.add(Task(name=task.name, slots=slots))

            for _, assignment in source_schedule.assignment_manager.all():
                copy = Assignment(
                    employee_id=assignment.employee_id,
                    task_id=task_id_map[assignment.task_id],
                    timespan=Timespan(assignment.timespan.start, assignment.timespan.end),
                    note=assignment.note,
                )
                try:
                    daily_schedule.add_assignment(copy, employee_manager=self.employee_manager)
                except AssignmentFailedException:
                    continue
                copied += 1

        return copied

    def set_assignment_order(self, weekday: Weekday, order: list[ID]) -> None:
        """Reorder the day's assignments.

        The schedule grid packs overlapping assignments into rows in this
        order, so it is what "which bar sits on top" means. It is persisted
        with the file like the task and employee order.
        """
        self.get_daily_schedule(weekday=weekday).assignment_manager.set_order(order)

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

    def _employee_hours_warnings(self) -> list[ScheduleWarning]:
        warnings = []
        for employee_id, employee in self.employee_manager.all():
            delta = self.employee_assigned_minutes(employee_id) - employee.total_minutes

            if delta < 0:
                warnings.append(
                    ScheduleWarning(
                        warning_type=WarningType.EMPLOYEE_UNDER_HOURS,
                        employee_id=employee_id,
                        message=f'Mitarbeiter "{employee.name}" unterschreitet die Soll-Stunden um '
                        f"{format_minutes(-delta)} Stunden.",
                    )
                )
            elif delta > 0:
                warnings.append(
                    ScheduleWarning(
                        warning_type=WarningType.EMPLOYEE_OVER_HOURS,
                        employee_id=employee_id,
                        message=f'Mitarbeiter "{employee.name}" überschreitet die Soll-Stunden um '
                        f"{format_minutes(delta)} Stunden.",
                    )
                )
        return warnings

    def _understaffing_warnings(self, weekday: Weekday, daily_schedule: DailySchedule) -> list[ScheduleWarning]:
        warnings = []

        task_assigns: dict[ID, list[Assignment]] = {}
        for _, assignment in daily_schedule.assignment_manager.all():
            task_assigns.setdefault(assignment.task_id, []).append(assignment)

        for task_id, task in daily_schedule.task_manager.all():
            for slot in task.slots:
                if slot.min_people <= 0:
                    continue

                understaffed_timespans: list[Timespan] = []
                curr_span_start: QTime | None = None
                curr_time = slot.start
                while curr_time < slot.end:
                    assigns_at_time = sum(
                        1 for assignment in task_assigns.get(task_id, []) if assignment.timespan.contains(curr_time)
                    )

                    if assigns_at_time < slot.min_people:
                        if curr_span_start is None:
                            curr_span_start = curr_time
                    elif curr_span_start is not None:
                        understaffed_timespans.append(Timespan(curr_span_start, curr_time))
                        curr_span_start = None

                    curr_time = curr_time.addSecs(STEP_MINUTES * 60)

                if curr_span_start is not None:
                    understaffed_timespans.append(Timespan(curr_span_start, curr_time))

                for span in understaffed_timespans:
                    warnings.append(
                        ScheduleWarning(
                            warning_type=WarningType.SLOT_UNDERSTAFFED,
                            weekday=weekday,
                            message=f'Aufgabe "{task.name}" am {weekday.value} ist von '
                            f"{span.start.toString('HH:mm')} Uhr bis {span.end.toString('HH:mm')} Uhr unterbesetzt.",
                        )
                    )

        return warnings

    def _employee_day_warnings(self, weekday: Weekday, daily_schedule: DailySchedule) -> list[ScheduleWarning]:
        warnings = []

        for employee_id, employee in self.employee_manager.all():
            assignments = [assignment for _, assignment in daily_schedule.assignments_for_employee(employee_id)]
            if not assignments:
                continue

            assignments.sort(key=lambda assignment: assignment.timespan.start)

            runs: list[Timespan] = []
            breaks: list[Timespan] = []

            curr_run_start = assignments[0].timespan.start
            curr_run_end = assignments[0].timespan.end

            for assignment in assignments[1:]:
                if assignment.timespan.start < curr_run_end:
                    warnings.append(
                        ScheduleWarning(
                            warning_type=WarningType.EMPLOYEE_DUAL_ASSIGNED,
                            employee_id=employee_id,
                            weekday=weekday,
                            message=f'Mitarbeiter "{employee.name}" hat am {weekday.value} von '
                            f"{assignment.timespan.start.toString('HH:mm')} Uhr bis "
                            f"{curr_run_end.toString('HH:mm')} Uhr zwei Aufgaben gleichzeitig zugewiesen.",
                        )
                    )
                elif assignment.timespan.start > curr_run_end:
                    runs.append(Timespan(curr_run_start, curr_run_end))
                    breaks.append(Timespan(curr_run_end, assignment.timespan.start))
                    curr_run_start = assignment.timespan.start
                # An assignment nested inside the current run must not shorten
                # it, so the run always extends to the latest end seen so far.
                curr_run_end = max(curr_run_end, assignment.timespan.end)

            runs.append(Timespan(curr_run_start, curr_run_end))

            for run in runs:
                if run.total_minutes() > MAX_RUN_MINUTES:
                    warnings.append(
                        ScheduleWarning(
                            warning_type=WarningType.NO_BREAK,
                            employee_id=employee_id,
                            weekday=weekday,
                            message=f'Mitarbeiter "{employee.name}" arbeitet am {weekday.value} von '
                            f"{run.start.toString('HH:mm')} Uhr bis {run.end.toString('HH:mm')} Uhr ohne Pause.",
                        )
                    )

                if run.total_minutes() <= SHORT_RUN_MINUTES:
                    warnings.append(
                        ScheduleWarning(
                            warning_type=WarningType.SHORT_WORKTIME,
                            employee_id=employee_id,
                            weekday=weekday,
                            message=f'Mitarbeiter "{employee.name}" hat am {weekday.value} einen kurzen '
                            f"Arbeitsabschnitt von {run.start.toString('HH:mm')} Uhr bis "
                            f"{run.end.toString('HH:mm')} Uhr.",
                        )
                    )

            if len(breaks) > 1:
                warnings.append(
                    ScheduleWarning(
                        warning_type=WarningType.MULTIPLE_BREAKS,
                        employee_id=employee_id,
                        weekday=weekday,
                        message=f'Mitarbeiter "{employee.name}" hat am {weekday.value} {len(breaks)} Pausen.',
                    )
                )

            for break_span in breaks:
                if break_span.total_minutes() > LONG_BREAK_MINUTES:
                    warnings.append(
                        ScheduleWarning(
                            warning_type=WarningType.LONG_BREAK,
                            employee_id=employee_id,
                            weekday=weekday,
                            message=f'Mitarbeiter "{employee.name}" hat am {weekday.value} eine Pause mit einer '
                            f"Dauer von {break_span.total_minutes()} Minuten.",
                        )
                    )

        return warnings

    def compute_warnings(self) -> list[ScheduleWarning]:
        warnings = self._employee_hours_warnings()

        for weekday, daily_schedule in self.daily_schedules.items():
            warnings.extend(self._understaffing_warnings(weekday, daily_schedule))
            warnings.extend(self._employee_day_warnings(weekday, daily_schedule))

        return warnings
