import sys

from PySide6.QtWidgets import QApplication

from src.schedule_model import ScheduleModel
from src.views.main_window import MainWindow


def main():
    schedule_model = ScheduleModel()

    app = QApplication(sys.argv)
    window = MainWindow(schedule_model=schedule_model)

    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
