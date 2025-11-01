import sys

from PySide6.QtWidgets import QApplication

from src import database
from src.schedule_model import ScheduleModel
from src.views.main_window import MainWindow

DB_NAME = "schedule.db"


def main():
    database.initialize_db(DB_NAME)
    database.add_employee(DB_NAME, "Alice", 40)
    database.add_employee(DB_NAME, "Bob", 20)
    database.add_employee(DB_NAME, "Charlie", 30)

    schedule_model = ScheduleModel()

    app = QApplication(sys.argv)
    window = MainWindow(schedule_model=schedule_model)

    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
