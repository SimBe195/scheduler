import PySide6.QtWidgets as widgets

from src.employee import Employee


class MainWindow(widgets.QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Zeitplan Manager")
        self.resize(1200, 800)

        central_widget = widgets.QWidget(self)
        self.setCentralWidget(central_widget)
        layout = widgets.QVBoxLayout(central_widget)

        title_label = widgets.QLabel("Mitarbeiter")
        font = title_label.font()
        font.setPointSize(24)
        title_label.setFont(font)

        self.employees_list = widgets.QListWidget()

        layout.addWidget(title_label)
        layout.addWidget(self.employees_list)

    def set_employee_list(self, employees: list[Employee]) -> None:
        self.employees_list.clear()
        for emp in employees:
            self.employees_list.addItem(f"{emp.name} ({emp.total_hours} Stunden)")
