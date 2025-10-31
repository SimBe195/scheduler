import sys
from PySide6.QtCore import QTime
from PySide6.QtWidgets import QApplication
from src import database
from src.timespan import GroupTimespan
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

    schedule_model.employee_manager.add(Employee(name="Anne", total_minutes=20 * 60))
    schedule_model.employee_manager.add(Employee(name="Bob", total_minutes=15 * 60))

    schedule_model.get_daily_schedule(Weekday.MONDAY).task_manager.add(
        Task(
            name="Schulhof",
            slots=[
                GroupTimespan(start=QTime(10, 0), end=QTime(12, 0), min_people=1, max_people=3),
                GroupTimespan(start=QTime(13, 0), end=QTime(15, 30), min_people=1, max_people=3),
                GroupTimespan(start=QTime(15, 30), end=QTime(16, 30), min_people=1, max_people=2),
            ],
        )
    )
    schedule_model.get_daily_schedule(Weekday.MONDAY).task_manager.add(
        Task(
            name="Mensa",
            slots=[
                GroupTimespan(start=QTime(12, 0), end=QTime(14, 0), min_people=1, max_people=1),
            ],
        )
    )

    app = QApplication(sys.argv)
    window = MainWindow(schedule_model=schedule_model)

    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
