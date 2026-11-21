"""The selected employee's fixed day timeline and its task jump."""

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QFont, QFontMetrics, QMouseEvent
from PySide6.QtWidgets import QApplication

from src.types import Weekday
from src.views.day_selection_panel import DaySelectionPanel

from .conftest import assignment, employee, slot, task


def _double_click(timeline, point) -> None:
    timeline.mouseDoubleClickEvent(
        QMouseEvent(
            QMouseEvent.Type.MouseButtonDblClick,
            QPointF(point),
            QPointF(point),
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
    )


def test_timeline_tracks_the_selected_employee_and_each_days_assignments():
    panel = DaySelectionPanel()
    panel.set_employees([(0, employee("Anna")), (1, employee("Ben"))])
    for weekday in (Weekday.MONDAY, Weekday.TUESDAY):
        panel.set_tasks(weekday, [(0, task("Kasse"))])
    panel.set_assignments(
        Weekday.MONDAY,
        [(0, assignment(0, 0, "09:00", "10:00")), (1, assignment(1, 0, "11:00", "12:00"))],
    )
    panel.set_assignments(Weekday.TUESDAY, [(0, assignment(0, 0, "13:00", "14:00"))])
    monday = panel._employee_timelines[Weekday.MONDAY]
    tuesday = panel._employee_timelines[Weekday.TUESDAY]

    assert monday._visible_assignments() == []
    panel.set_current_employee(0)
    assert monday._visible_assignments() == [assignment(0, 0, "09:00", "10:00")]
    assert tuesday._visible_assignments() == [assignment(0, 0, "13:00", "14:00")]

    panel.set_current_employee(1)
    assert monday._visible_assignments() == [assignment(1, 0, "11:00", "12:00")]
    assert tuesday._visible_assignments() == []
    panel.set_current_employee(-1)
    assert monday._visible_assignments() == []


def test_blocks_follow_the_grid_time_axis_and_shorten_long_names():
    panel = DaySelectionPanel()
    long_name = "Kassenaufsicht Eingang Nord"
    panel.set_employees([(0, employee("Anna"))])
    panel.set_tasks(Weekday.MONDAY, [(0, task(long_name))])
    panel.set_assignments(
        Weekday.MONDAY,
        [(0, assignment(0, 0, "09:00", "09:05")), (1, assignment(0, 0, "10:00", "11:00"))],
    )
    panel.set_current_employee(0)
    panel.resize(1000, 500)
    panel.show()
    QApplication.processEvents()
    timeline = panel._employee_timelines[Weekday.MONDAY]
    view = panel._schedule_views[Weekday.MONDAY]
    short, longer = timeline._visible_assignments()

    assert timeline._bar_rect(short).left() == view._layout.rect_for_timespan(short.timespan, start_row=0).left()
    metrics = QFontMetrics(QFont(timeline.font()))
    assert timeline._label_for(long_name, timeline._bar_rect(short).width(), metrics) == ""
    label = timeline._label_for(long_name, timeline._bar_rect(longer).width(), metrics)
    assert label and label != long_name


def test_timeline_stays_fixed_while_the_schedule_scrolls():
    panel = DaySelectionPanel()
    panel.set_employees([(0, employee("Anna"))])
    panel.set_tasks(Weekday.MONDAY, [(index, task(f"Aufgabe {index}")) for index in range(25)])
    panel.set_current_employee(0)
    panel.resize(800, 350)
    panel.show()
    QApplication.processEvents()
    timeline = panel._employee_timelines[Weekday.MONDAY]
    view = panel._schedule_views[Weekday.MONDAY]
    scrollbar = view._scroll_area.verticalScrollBar()
    before = timeline.mapToGlobal(timeline.rect().topLeft()).y()

    assert scrollbar.maximum() > 0
    scrollbar.setValue(scrollbar.maximum())
    QApplication.processEvents()

    assert timeline.mapToGlobal(timeline.rect().topLeft()).y() == before


def test_overview_has_its_own_accented_header_and_border():
    panel = DaySelectionPanel()
    panel.resize(800, 350)
    panel.show()
    QApplication.processEvents()
    timeline = panel._employee_timelines[Weekday.MONDAY]
    view = panel._schedule_views[Weekday.MONDAY]
    image = timeline.grab().toImage()

    assert timeline.height() > view.row_height
    assert image.pixelColor(2, timeline.height() // 2) == timeline.palette().highlight().color()
    assert image.pixelColor(view.row_label_width + 5, timeline.height() // 2) == timeline.palette().base().color()
    assert image.pixelColor(view.row_label_width + 5, 0) == timeline.palette().highlight().color()


def test_double_click_reveals_filtered_collapsed_task_and_scrolls_to_it():
    panel = DaySelectionPanel()
    last_task = 24
    panel.set_employees([(0, employee("Anna"))])
    panel.set_tasks(Weekday.MONDAY, [(index, task(f"Aufgabe {index}")) for index in range(last_task + 1)])
    panel.set_assignments(Weekday.MONDAY, [(0, assignment(0, last_task, "09:00", "10:00"))])
    panel.set_current_employee(0)
    panel.resize(800, 350)
    panel.show()
    QApplication.processEvents()

    timeline = panel._employee_timelines[Weekday.MONDAY]
    view = panel._schedule_views[Weekday.MONDAY]
    view.toggle_task(last_task)
    panel._set_task_hidden(Weekday.MONDAY, last_task, True)
    panel._set_employee_hidden(0, True)
    block = timeline._bar_rect(timeline._visible_assignments()[0])
    _double_click(timeline, block.center().toPoint())
    QApplication.processEvents()

    assert last_task not in panel._hidden_task_ids[Weekday.MONDAY]
    assert last_task not in view._collapsed_task_ids
    assert 0 not in panel._hidden_employee_ids
    assert 0 in view._layout.assignment_regions
    scrollbar = view._scroll_area.verticalScrollBar()
    task_y = view._layout.bands[last_task].start_row * view.row_height
    assert scrollbar.value() > 0
    assert scrollbar.value() <= task_y < scrollbar.value() + view._scroll_area.viewport().height()
