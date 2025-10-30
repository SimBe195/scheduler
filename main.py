import sys
from PySide6.QtCore import QTime
from PySide6.QtWidgets import QApplication
from src import database
from src.assignment import Assignment
from src.timespan import Timespan
from src.views.main_window import MainWindow
from src.employee import Employee
from src.task import Task
from src.schedule_model import ScheduleModel, Weekday

DB_NAME = "schedule.db"


def main():
    database.initialize_db(DB_NAME)
    database.add_employee(DB_NAME, "Alice", 40)
    database.add_employee(DB_NAME, "Bob", 20)
    database.add_employee(DB_NAME, "Charlie", 30)

    schedule_model = ScheduleModel()

    schedule_model.employee_manager.add_employee(Employee(name="Anne", total_hours=20))
    schedule_model.employee_manager.add_employee(Employee(name="Bob", total_hours=15))

    schedule_model.get_daily_schedule(Weekday.MONDAY).task_manager.add_task(
        Task(
            name="Schulhof",
            timeslots=[
                Timespan(start=QTime(10, 0), end=QTime(12, 0)),
                Timespan(start=QTime(13, 0), end=QTime(16, 30)),
            ],
        )
    )
    schedule_model.get_daily_schedule(Weekday.MONDAY).task_manager.add_task(
        Task(
            name="Mensa",
            timeslots=[
                Timespan(start=QTime(12, 0), end=QTime(14, 0)),
            ],
        )
    )

    app = QApplication(sys.argv)
    window = MainWindow(schedule_model=schedule_model)

    window.update_employees()

    schedule_model.get_daily_schedule(Weekday.MONDAY).assignments = [
        Assignment(employee_id=0, task_id=0, timespan=Timespan(start=QTime(10, 0), end=QTime(11, 0))),
        Assignment(employee_id=0, task_id=1, timespan=Timespan(start=QTime(12, 0), end=QTime(13, 30))),
        Assignment(employee_id=1, task_id=0, timespan=Timespan(start=QTime(13, 15), end=QTime(15, 30))),
    ]

    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
