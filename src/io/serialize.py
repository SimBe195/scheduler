from dataclasses import dataclass, field
from typing import Any

from ..assignment import Assignment
from ..colors import DEFAULT_EMPLOYEE_COLOR, Color
from ..employee import Employee
from ..manager import Manager
from ..schedule_model import AssignmentFailedException, DailySchedule, ScheduleModel
from ..task import Task
from ..timespan import GroupTimespan, Time, Timespan
from ..types import Weekday

CURRENT_FORMAT_VERSION = 1


class ScheduleFileError(Exception):
    """The file is readable JSON but not a schedule."""


@dataclass
class LoadReport:
    """What a load had to throw away, so the caller can say so out loud."""

    rejected_assignments: list[str] = field(default_factory=list)

    @property
    def has_losses(self) -> bool:
        return bool(self.rejected_assignments)


def _str_to_time(time_str: str) -> Time:
    try:
        return Time.parse(time_str)
    except ValueError as error:
        raise ScheduleFileError(f"Ungültige Zeitangabe: {time_str!r}") from error


def timespan_to_dict(span: Timespan) -> dict[str, str]:
    return {"start": str(span.start), "end": str(span.end)}


def dict_to_timespan(data: dict[str, str]) -> Timespan:
    return Timespan(_str_to_time(data["start"]), _str_to_time(data["end"]))


def group_timespan_to_dict(span: GroupTimespan) -> dict[str, str]:
    return {
        "start": str(span.start),
        "end": str(span.end),
        "min_people": str(span.min_people),
        "max_people": str(span.max_people),
    }


def dict_to_group_timespan(data: dict[str, str]) -> GroupTimespan:
    return GroupTimespan(
        _str_to_time(data["start"]),
        _str_to_time(data["end"]),
        int(data["min_people"]),
        int(data["max_people"]),
    )


def _str_to_color(color_str: str | None) -> Color:
    if color_str is None:
        return DEFAULT_EMPLOYEE_COLOR
    try:
        return Color.parse(color_str)
    except ValueError as error:
        raise ScheduleFileError(str(error)) from error


def employee_to_dict(employee: Employee) -> dict[str, str]:
    return {
        "name": employee.name,
        "total_minutes": str(employee.total_minutes),
        "color": employee.color.hex,
    }


def dict_to_employee(data: dict[str, str]) -> Employee:
    return Employee(
        name=data["name"],
        total_minutes=int(data["total_minutes"]),
        color=_str_to_color(data.get("color")),
    )


def task_to_dict(task: Task) -> dict[str, Any]:
    return {
        "name": task.name,
        "slots": [group_timespan_to_dict(slot) for slot in task.slots],
    }


def dict_to_task(data: dict[str, Any]) -> Task:
    return Task(
        name=data["name"],
        slots=[dict_to_group_timespan(slot) for slot in data["slots"]],
    )


def assignment_to_dict(assignment: Assignment) -> dict[str, Any]:
    return {
        "employee_id": str(assignment.employee_id),
        "task_id": str(assignment.task_id),
        "timespan": timespan_to_dict(assignment.timespan),
        "note": assignment.note,
    }


def dict_to_assignment(data: dict[str, Any]) -> Assignment:
    return Assignment(
        employee_id=int(data["employee_id"]),
        task_id=int(data["task_id"]),
        timespan=dict_to_timespan(data["timespan"]),
        note=str(data.get("note", "")),
    )


def daily_schedule_to_dict(daily_schedule: DailySchedule) -> dict[str, Any]:
    return {
        "tasks": [[id, task_to_dict(task)] for id, task in daily_schedule.task_manager.all()],
        "assignments": [
            [id, assignment_to_dict(assignment)] for id, assignment in daily_schedule.assignment_manager.all()
        ],
    }


def dict_to_daily_schedule(
    data: dict[str, Any],
    daily_schedule: DailySchedule,
    weekday: Weekday,
    employee_manager: Manager[Employee] | None = None,
    report: LoadReport | None = None,
) -> None:
    daily_schedule.clear()

    for task_id, task_data in data["tasks"]:
        daily_schedule.task_manager.set(int(task_id), dict_to_task(task_data))

    for assignment_id, assignment_data in data["assignments"]:
        assignment = dict_to_assignment(assignment_data)
        try:
            daily_schedule.restore_assignment(int(assignment_id), assignment, employee_manager=employee_manager)
        except AssignmentFailedException as error:
            if report is not None:
                report.rejected_assignments.append(f"{weekday.value}: {error}")


def schedule_model_to_dict(schedule_model: ScheduleModel) -> dict[str, Any]:
    return {
        "format_version": CURRENT_FORMAT_VERSION,
        "employees": [[id, employee_to_dict(employee)] for id, employee in schedule_model.employee_manager.all()],
        "days": {
            weekday.value: daily_schedule_to_dict(schedule_model.get_daily_schedule(weekday=weekday))
            for weekday in Weekday
        },
    }


def dict_to_schedule_model(data: dict[str, Any], schedule_model: ScheduleModel) -> LoadReport:
    """Populate ``schedule_model`` from ``data``.

    Raises ScheduleFileError if the data is not a schedule. Callers that must
    not lose the current schedule on a bad file should use
    :func:`load_schedule_model` instead, which builds a throwaway model first.
    """
    if not isinstance(data, dict):
        raise ScheduleFileError("Die Datei enthält keinen Zeitplan.")

    format_version = data.get("format_version", 0)
    if type(format_version) is not int or not 0 <= format_version <= CURRENT_FORMAT_VERSION:
        raise ScheduleFileError(f"Nicht unterstützte Dateiformat-Version: {format_version!r}")

    report = LoadReport()

    try:
        employees = data["employees"]
        days = data["days"]
    except (KeyError, TypeError) as error:
        raise ScheduleFileError(f"Die Datei enthält keinen Zeitplan (fehlender Eintrag {error}).") from error

    by_value = {weekday.value: weekday for weekday in Weekday}
    if format_version >= 1:
        if not isinstance(days, dict):
            raise ScheduleFileError("Die Datei enthält keine Wochentage.")
        missing_days = by_value.keys() - days.keys()
        if missing_days:
            raise ScheduleFileError(f"Die Datei enthält nicht alle Wochentage: {', '.join(sorted(missing_days))}.")

    try:
        schedule_model.clear()
        for employee_id, employee_data in employees:
            schedule_model.employee_manager.set(int(employee_id), dict_to_employee(employee_data))

        for weekday_value, daily_schedule_data in days.items():
            weekday = by_value.get(weekday_value)
            if weekday is None:
                continue
            dict_to_daily_schedule(
                daily_schedule_data,
                schedule_model.daily_schedules[weekday],
                weekday=weekday,
                employee_manager=schedule_model.employee_manager,
                report=report,
            )
    except ScheduleFileError:
        raise
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        raise ScheduleFileError(f"Die Datei ist beschädigt oder hat ein unbekanntes Format: {error}") from error

    return report


def load_schedule_model(data: dict[str, Any]) -> tuple[ScheduleModel, LoadReport]:
    """Build a new model from ``data``, leaving any existing model untouched.

    Nothing is mutated unless the whole file parses, so a broken file can never
    destroy the schedule the user already has open.
    """
    schedule_model = ScheduleModel()
    report = dict_to_schedule_model(data, schedule_model)
    return schedule_model, report
