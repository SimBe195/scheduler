from typing import Any
from PySide6.QtCore import QTime
from PySide6.QtGui import QColor

from src.assignment import Assignment
from src.employee import Employee
from src.schedule_model import DailySchedule, ScheduleModel
from src.task import Task
from src.timespan import GroupTimespan, Timespan
from src.types import Weekday


def _time_to_str(time: QTime) -> str:
    return time.toString("HH:mm")


def _str_to_time(time_str: str) -> QTime:
    h, m = time_str.split(":")
    return QTime(int(h), int(m))


def timespan_to_dict(span: Timespan) -> dict[str, str]:
    return {"start": _time_to_str(span.start), "end": _time_to_str(span.end)}


def dict_to_timespan(data: dict[str, str]) -> Timespan:
    return Timespan(_str_to_time(data["start"]), _str_to_time(data["end"]))


def group_timespan_to_dict(span: GroupTimespan) -> dict[str, str]:
    return {
        "start": _time_to_str(span.start),
        "end": _time_to_str(span.end),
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


def employee_to_dict(employee: Employee) -> dict[str, str]:
    return {
        "name": employee.name,
        "total_minutes": str(employee.total_minutes),
        "color": str(employee.color.name()),
    }


def dict_to_employee(data: dict[str, str]) -> Employee:
    return Employee(
        name=data["name"],
        total_minutes=int(data["total_minutes"]),
        color=QColor(data.get("color", "red")),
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


def dict_to_daily_schedule(data: dict[str, Any], daily_schedule: DailySchedule) -> None:
    daily_schedule.clear()
    for task_id, task_data in data["tasks"]:
        daily_schedule.task_manager.set(int(task_id), dict_to_task(task_data))
    for assignment_id, assignment_data in data["assignments"]:
        assignment = dict_to_assignment(assignment_data)
        if daily_schedule.assignment_fits_a_slot(assignment):
            daily_schedule.assignment_manager.set(int(assignment_id), assignment)


def schedule_model_to_dict(schedule_model: ScheduleModel) -> dict[str, Any]:
    return {
        "employees": [[id, employee_to_dict(employee)] for id, employee in schedule_model.employee_manager.all()],
        "days": {
            weekday.value: daily_schedule_to_dict(schedule_model.get_daily_schedule(weekday=weekday))
            for weekday in Weekday
        },
    }


def dict_to_schedule_model(data: dict[str, Any], schedule_model: ScheduleModel) -> None:
    schedule_model.clear()
    for employee_id, employee_data in data["employees"]:
        schedule_model.employee_manager.set(int(employee_id), dict_to_employee(employee_data))
    for weekday_value, daily_schedule_data in data["days"].items():
        for weekday in Weekday:
            if weekday.value == weekday_value:
                dict_to_daily_schedule(daily_schedule_data, schedule_model.daily_schedules[weekday])
                break
