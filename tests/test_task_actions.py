"""Creating, editing and deleting tasks from the schedule view."""

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication, QDialog, QPushButton

from src.types import Weekday
from src.views.day_selection_panel import DaySelectionPanel
from src.views.main_window import MainWindow
from src.views.schedule_widget import ScheduleWidget

from .conftest import assignment, employee, sample_model, slot, task


@pytest.fixture(autouse=True)
def _silence_dialogs(monkeypatch):
    for name in ("critical", "warning", "information", "question"):
        monkeypatch.setattr(f"src.views.main_window.QMessageBox.{name}", lambda *a, **k: None)


def double_click(widget, pos: QPoint) -> None:
    widget.mouseDoubleClickEvent(
        QMouseEvent(
            QMouseEvent.Type.MouseButtonDblClick,
            QPointF(pos),
            QPointF(pos),
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
    )


@pytest.fixture
def grid() -> ScheduleWidget:
    widget = ScheduleWidget()
    widget.set_employees([(0, employee("Anna"))])
    widget.set_tasks(
        [
            (0, task("Kasse", [slot("08:00", "16:00", 0, 3)])),
            (1, task("Lager", [slot("08:00", "16:00", 0, 3)])),
        ]
    )
    widget.show()
    widget.resize(1000, 400)
    return widget


def label_point(grid: ScheduleWidget, task_id: int) -> QPoint:
    row = grid._layout.bands[task_id].start_row
    return QPoint(5, row * grid.row_height + grid.row_height // 2)


class TestTaskAtTheLabelColumn:
    def test_the_label_column_identifies_its_task(self, grid):
        assert grid._task_at_label_point(label_point(grid, 0)) == 0
        assert grid._task_at_label_point(label_point(grid, 1)) == 1

    def test_the_grid_area_is_not_a_task_label(self, grid):
        point = QPoint(grid.row_label_width + 100, grid.row_height // 2)
        assert grid._task_at_label_point(point) is None

    def test_below_the_last_row_is_not_a_task_label(self, grid):
        point = QPoint(5, grid.row_height * 50)
        assert grid._task_at_label_point(point) is None

    def test_an_empty_grid_has_no_task_labels(self):
        widget = ScheduleWidget()
        widget.show()
        assert widget._task_at_label_point(QPoint(5, 5)) is None


class TestTaskCollapse:
    def test_arrow_hides_one_tasks_bars_and_restores_them(self, grid):
        grid.set_assignments(
            [
                (0, assignment(0, 0, "09:00", "12:00")),
                (1, assignment(0, 0, "09:00", "12:00")),
                (2, assignment(0, 1, "09:00", "12:00")),
            ]
        )
        before_start = grid._layout.bands[1].start_row
        button = grid._task_toggle_buttons[0]
        assert button.text() == "▼"
        assert button.geometry().right() < grid.row_label_width

        button.click()

        assert button.text() == "▶"
        assert grid._layout.bands[0].total_rows == 1
        assert grid._layout.bands[1].start_row < before_start
        assert set(grid._layout.assignment_regions) == {2}
        assert set(grid._assignments) == {0, 1, 2}

        button.click()
        assert button.text() == "▼"
        assert set(grid._layout.assignment_regions) == {0, 1, 2}
        assert grid._layout.bands[1].start_row == before_start

    def test_collapsed_row_does_not_start_an_assignment(self, grid):
        grid.set_current_employee_id(0)
        grid._task_toggle_buttons[0].click()
        point = QPoint(grid.row_label_width + 100, grid.row_height // 2)
        created = []
        grid.assignment_created.connect(created.append)

        assert grid._task_slot_at_point(point) is None
        assert grid._cursor_for_hover(point) is None
        grid.mousePressEvent(
            QMouseEvent(
                QMouseEvent.Type.MouseButtonPress,
                QPointF(point),
                QPointF(point),
                Qt.MouseButton.LeftButton,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
            )
        )
        assert grid._drag.mode.name == "NONE"
        assert created == []

    def test_collapse_state_survives_refresh_and_is_separate_for_each_day(self):
        panel = DaySelectionPanel()
        for day in (Weekday.MONDAY, Weekday.TUESDAY):
            panel.set_tasks(day, [(0, task("Kasse", [slot("08:00", "16:00", 0, 3)]))])
        monday = panel._schedule_views[Weekday.MONDAY]
        tuesday = panel._schedule_views[Weekday.TUESDAY]

        monday._task_toggle_buttons[0].click()
        panel.set_tasks(Weekday.MONDAY, [(0, task("Kasse", [slot("08:00", "16:00", 0, 3)]))])

        assert 0 in monday._collapsed_task_ids
        assert 0 not in tuesday._collapsed_task_ids
        assert monday._task_toggle_buttons[0].text() == "▶"
        assert tuesday._task_toggle_buttons[0].text() == "▼"


class TestDoubleClickEditsTheTask:
    def test_double_clicking_a_task_label_asks_to_edit_it(self, grid):
        asked = []
        grid.task_edit_requested.connect(asked.append)

        double_click(grid, label_point(grid, 1))

        assert asked == [1]

    def test_double_clicking_the_grid_does_not_ask(self, grid):
        asked = []
        grid.task_edit_requested.connect(asked.append)

        double_click(grid, QPoint(grid.row_label_width + 100, grid.row_height // 2))

        assert asked == []

    def test_double_clicking_a_bar_still_edits_the_assignment(self, grid, monkeypatch):
        """The assignment path must not be shadowed by the task one."""
        from src.assignment import Assignment

        from .conftest import span

        grid.set_assignments([(0, Assignment(employee_id=0, task_id=0, timespan=span("09:00", "12:00")))])

        task_asks = []
        grid.task_edit_requested.connect(task_asks.append)

        class FakeDialog:
            def __init__(self, **kwargs):
                pass

            def exec(self):
                return QDialog.DialogCode.Rejected

        monkeypatch.setattr("src.views.schedule_widget.EditAssignmentDialog", FakeDialog)
        rect = grid._layout.assignment_regions[0]
        double_click(grid, QPoint(int(rect.center().x()), int(rect.center().y())))

        assert task_asks == []


class TestTaskContextMenu:
    def _menu_actions(self, grid, monkeypatch, chosen_index: int | None):
        """Run the task menu, picking an entry by position."""
        captured = {}

        class FakeMenu:
            def __init__(self, parent=None):
                captured["actions"] = []

            def addAction(self, text):
                action = type("A", (), {"text": text})()
                captured["actions"].append(action)
                return action

            def exec(self, _pos):
                actions = captured["actions"]
                return actions[chosen_index] if chosen_index is not None else None

        monkeypatch.setattr("src.views.schedule_widget.QMenu", FakeMenu)
        return captured

    def _right_click(self, grid, task_id: int):
        from PySide6.QtGui import QContextMenuEvent

        point = label_point(grid, task_id)
        grid.contextMenuEvent(QContextMenuEvent(QContextMenuEvent.Reason.Mouse, point, grid.mapToGlobal(point)))

    def test_the_menu_offers_edit_and_delete(self, grid, monkeypatch):
        captured = self._menu_actions(grid, monkeypatch, chosen_index=None)
        self._right_click(grid, 0)

        assert [a.text for a in captured["actions"]] == ["Aufgabe bearbeiten...", "Aufgabe löschen"]

    def test_choosing_edit_asks_to_edit_that_task(self, grid, monkeypatch):
        self._menu_actions(grid, monkeypatch, chosen_index=0)
        asked = []
        grid.task_edit_requested.connect(asked.append)

        self._right_click(grid, 1)
        assert asked == [1]

    def test_choosing_delete_asks_to_delete_that_task(self, grid, monkeypatch):
        self._menu_actions(grid, monkeypatch, chosen_index=1)
        asked = []
        grid.task_delete_requested.connect(asked.append)

        self._right_click(grid, 1)
        assert asked == [1]

    def test_dismissing_the_menu_does_nothing(self, grid, monkeypatch):
        self._menu_actions(grid, monkeypatch, chosen_index=None)
        edits, deletes = [], []
        grid.task_edit_requested.connect(edits.append)
        grid.task_delete_requested.connect(deletes.append)

        self._right_click(grid, 0)
        assert (edits, deletes) == ([], [])


class TestNewTaskButton:
    """The "+" lives in the ruler's empty left corner, above the task column."""

    @pytest.fixture
    def panel(self) -> DaySelectionPanel:
        panel = DaySelectionPanel()
        panel.set_employees([(0, employee("Anna"))])
        panel.set_tasks(Weekday.MONDAY, [(0, task("Kasse", [slot("08:00", "16:00", 0, 3)]))])
        panel.show()
        QApplication.processEvents()
        return panel

    def button(self, panel: DaySelectionPanel, weekday: Weekday = Weekday.MONDAY) -> QPushButton:
        return panel._new_task_rows[weekday]

    def test_every_day_has_one(self, panel):
        for weekday in Weekday:
            assert self.button(panel, weekday).text() == "+"

    def test_it_lives_inside_the_time_ruler(self, panel):
        assert self.button(panel).parent() is panel._time_headers[Weekday.MONDAY]

    def test_the_button_has_no_row_of_its_own(self, panel):
        layout = panel._tabs.widget(0).layout()
        assert layout is not None
        kinds = [
            type(layout.itemAt(i).widget()).__name__ if layout.itemAt(i).widget() is not None else "spacing"
            for i in range(layout.count())
        ]

        assert kinds == ["TimeHeaderWidget", "EmployeeTimeline", "spacing", "QScrollArea"]

    def test_the_overview_is_separated_from_the_grid(self, panel):
        header = panel._time_headers[Weekday.MONDAY]
        timeline = panel._employee_timelines[Weekday.MONDAY]
        grid = panel._schedule_views[Weekday.MONDAY]
        panel.resize(1000, 500)
        QApplication.processEvents()

        ruler_bottom = header.mapToGlobal(QPoint(0, header.height())).y()
        timeline_top = timeline.mapToGlobal(QPoint(0, 0)).y()
        timeline_bottom = timeline.mapToGlobal(QPoint(0, timeline.height())).y()
        grid_top = grid.mapToGlobal(QPoint(0, 0)).y()

        assert timeline_top == ruler_bottom
        assert grid_top - timeline_bottom == 6

    def test_it_explains_itself(self, panel):
        assert self.button(panel).toolTip()

    def test_clicking_it_asks_for_a_new_task_on_that_day(self, panel):
        asked = []
        panel.task_create_requested.connect(asked.append)

        self.button(panel, Weekday.WEDNESDAY).click()

        assert asked == [Weekday.WEDNESDAY]

    def test_it_is_slimmer_and_centred_in_the_ruler(self, panel):
        header = panel._time_headers[Weekday.MONDAY]
        button = self.button(panel)
        assert button.height() == header.maximumHeight() - 6
        assert abs(button.y() - (header.maximumHeight() - button.height()) / 2) <= 1

    def test_it_spans_the_column_apart_from_its_insets(self, panel):
        grid = panel._schedule_views[Weekday.MONDAY]
        expected = grid.row_label_width - 2 * grid.new_task_button_inset()

        assert self.button(panel).width() == expected

    def test_it_sits_within_the_column(self, panel):
        grid = panel._schedule_views[Weekday.MONDAY]
        geometry = self.button(panel).geometry()

        assert geometry.x() > 0
        assert geometry.x() + geometry.width() < grid.row_label_width

    def test_it_follows_a_longer_task_name(self, panel):
        """row_label_width grows with the longest name, so the button must too."""
        before = self.button(panel).width()

        panel.set_tasks(Weekday.MONDAY, [(0, task("Kassenaufsicht Eingang", [slot("08:00", "16:00", 0, 3)]))])
        QApplication.processEvents()

        assert self.button(panel).width() > before

    def test_it_shrinks_again(self, panel):
        panel.set_tasks(Weekday.MONDAY, [(0, task("Kassenaufsicht Eingang", [slot("08:00", "16:00", 0, 3)]))])
        QApplication.processEvents()
        wide = self.button(panel).width()

        panel.set_tasks(Weekday.MONDAY, [(0, task("Vorb", [slot("08:00", "16:00", 0, 3)]))])
        QApplication.processEvents()

        assert self.button(panel).width() < wide

    def test_it_stays_clickable_with_no_tasks_at_all(self):
        """The column's own minimum keeps the button a usable size, which
        matters because this is the only way to create the first task."""
        panel = DaySelectionPanel()
        panel.show()
        QApplication.processEvents()

        assert panel._new_task_rows[Weekday.MONDAY].width() > 60

    def test_it_matches_the_task_name_column_colour(self, panel):
        """The grid paints its task name column in the midlight tone."""
        from PySide6.QtGui import QColor, QPixmap

        grid = panel._schedule_views[Weekday.MONDAY]
        grid.resize(900, 300)
        QApplication.processEvents()
        grid.repaint()

        button = self.button(panel)
        assert "palette(midlight)" in button.styleSheet()

        grid_pixmap = QPixmap(grid.size())
        grid_pixmap.fill(QColor("magenta"))
        grid.render(grid_pixmap)
        column = QColor(grid_pixmap.toImage().pixel(2, grid.row_height // 2))

        button_pixmap = QPixmap(button.size())
        button_pixmap.fill(QColor("magenta"))
        button.render(button_pixmap)
        background = QColor(button_pixmap.toImage().pixel(3, button.height() // 2))

        assert background.name() == column.name()


class TestPanelRelaysTheDay:
    @pytest.fixture
    def panel(self) -> DaySelectionPanel:
        panel = DaySelectionPanel()
        panel.set_tasks(Weekday.THURSDAY, [(0, task("Kasse", [slot("08:00", "16:00", 0, 3)]))])
        panel.show()
        return panel

    def test_an_edit_request_carries_its_weekday(self, panel):
        asked = []
        panel.task_edit_requested.connect(lambda day, task_id: asked.append((day, task_id)))

        panel._schedule_views[Weekday.THURSDAY].task_edit_requested.emit(0)

        assert asked == [(Weekday.THURSDAY, 0)]

    def test_a_delete_request_carries_its_weekday(self, panel):
        asked = []
        panel.task_delete_requested.connect(lambda day, task_id: asked.append((day, task_id)))

        panel._schedule_views[Weekday.THURSDAY].task_delete_requested.emit(0)

        assert asked == [(Weekday.THURSDAY, 0)]


class TestMenuBarTakesOverTheButtons:
    @pytest.fixture
    def window(self) -> MainWindow:
        window = MainWindow(schedule_model=sample_model())
        window.show()
        return window

    def test_nothing_sits_above_the_schedule_any_more(self, window):
        """The task buttons and the title label both left; the splitter is
        the whole central widget now."""
        layout = window.centralWidget().layout()
        assert layout is not None
        widgets = [layout.itemAt(i).widget() for i in range(layout.count())]

        assert widgets == [window._main_splitter]

    @pytest.mark.parametrize(
        "action,label",
        [
            ("_act_new_task", "Neue Aufgabe..."),
            ("_act_edit_task", "Aufgabe bearbeiten..."),
            ("_act_remove_task", "Aufgabe löschen..."),
            ("_act_cleanup_assignments", "Zuteilungen löschen..."),
        ],
    )
    def test_each_button_became_a_menu_entry(self, window, action, label):
        assert getattr(window, action).text() == label

    def test_the_menu_edit_entry_still_asks_which_task(self, window, monkeypatch):
        """The menu has no task in hand, so it keeps using the picker."""
        picked = []
        monkeypatch.setattr("src.views.main_window.pick_task", lambda tasks: picked.append(tasks) or None)

        window._on_task_edited()
        assert len(picked) == 1

    def test_the_menu_delete_entry_still_asks_which_task(self, window, monkeypatch):
        picked = []
        monkeypatch.setattr("src.views.main_window.pick_task", lambda tasks: picked.append(tasks) or None)

        window._on_task_removed()
        assert len(picked) == 1

    def test_deleting_a_task_from_the_grid_needs_no_picker(self, window, monkeypatch):
        monkeypatch.setattr("src.views.main_window.pick_task", lambda tasks: pytest.fail("should not be asked"))
        monkeypatch.setattr("src.views.main_window.confirm", lambda *a, **k: True)

        window._on_task_delete_requested(Weekday.MONDAY, 0)

        assert window._schedule_model.all_tasks(Weekday.MONDAY) == []

    def test_deleting_a_task_is_undoable(self, window, monkeypatch):
        monkeypatch.setattr("src.views.main_window.confirm", lambda *a, **k: True)

        window._on_task_delete_requested(Weekday.MONDAY, 0)
        assert window._schedule_model.all_tasks(Weekday.MONDAY) == []

        window._on_undo()
        assert len(window._schedule_model.all_tasks(Weekday.MONDAY)) == 1

    def test_a_declined_confirmation_keeps_the_task(self, window, monkeypatch):
        monkeypatch.setattr("src.views.main_window.confirm", lambda *a, **k: False)

        window._on_task_delete_requested(Weekday.MONDAY, 0)

        assert len(window._schedule_model.all_tasks(Weekday.MONDAY)) == 1

    def test_a_stale_task_id_is_ignored(self, window, monkeypatch):
        """The grid may ask about a task that has since been removed."""
        monkeypatch.setattr("src.views.main_window.confirm", lambda *a, **k: pytest.fail("should not ask"))

        window._on_task_delete_requested(Weekday.MONDAY, 99)
        window._on_task_edit_requested(Weekday.MONDAY, 99)

    def test_creating_from_the_grid_uses_that_day(self, window, monkeypatch):
        class FakeDialog:
            def __init__(self, **kwargs):
                pass

            def exec(self):
                return QDialog.DialogCode.Accepted

            def get_task(self):
                return task("Neu", [slot("08:00", "12:00")])

        monkeypatch.setattr("src.views.main_window.TaskEntryDialog", FakeDialog)
        window._on_task_created(Weekday.FRIDAY)

        assert [t.name for _, t in window._schedule_model.all_tasks(Weekday.FRIDAY)] == ["Neu"]

    def test_creating_from_the_menu_uses_the_current_day(self, window, monkeypatch):
        class FakeDialog:
            def __init__(self, **kwargs):
                pass

            def exec(self):
                return QDialog.DialogCode.Accepted

            def get_task(self):
                return task("Neu", [slot("08:00", "12:00")])

        monkeypatch.setattr("src.views.main_window.TaskEntryDialog", FakeDialog)
        window._day_selection_panel.show_day(Weekday.TUESDAY)
        window._on_task_created()

        assert [t.name for _, t in window._schedule_model.all_tasks(Weekday.TUESDAY)] == ["Neu"]


class TestTheScheduleGetsTheHeight:
    def test_the_splitter_fills_the_window(self):
        window = MainWindow(schedule_model=sample_model())
        window.resize(1368, 862)
        window.show()

        assert window._schedule_splitter.height() > 600


class TestTimeLabelsClearTheButton:
    """The first time label is centred on the column's right edge, so half of
    it hangs over into the column. The button is inset far enough to clear it.
    """

    @pytest.fixture
    def panel(self) -> DaySelectionPanel:
        panel = DaySelectionPanel()
        panel.set_tasks(Weekday.MONDAY, [(0, task("Kasse", [slot("08:00", "16:00", 0, 3)]))])
        panel.show()
        panel.resize(1200, 500)
        QApplication.processEvents()
        return panel

    def half_label(self) -> float:
        from PySide6.QtGui import QFont, QFontMetrics

        from src.views.schedule_layout import TIME_LABEL_SAMPLE

        return QFontMetrics(QFont()).horizontalAdvance(TIME_LABEL_SAMPLE) / 2

    def right_inset(self, panel: DaySelectionPanel) -> int:
        grid = panel._schedule_views[Weekday.MONDAY]
        geometry = panel._new_task_rows[Weekday.MONDAY].geometry()
        return grid.row_label_width - (geometry.x() + geometry.width())

    def test_the_column_minimum_is_derived_from_the_label(self):
        """Hard-coding it would silently stop clearing if the font changed."""
        from src.views.schedule_layout import LABEL_CLEARANCE_PX
        from src.views.schedule_widget import ScheduleWidget

        widget = ScheduleWidget()
        widget.set_tasks([])
        smallest_inset = widget.new_task_button_inset()

        assert smallest_inset >= widget.label_overhang() + LABEL_CLEARANCE_PX

    @pytest.mark.parametrize("task_name", ["Vorb", "Kasse", "Kassenaufsicht Eingang Nord"])
    def test_a_visible_gap_is_left_at_any_width(self, panel, task_name):
        """Not merely non-overlapping - there has to be air between them."""
        from src.views.schedule_layout import LABEL_CLEARANCE_PX

        panel.set_tasks(Weekday.MONDAY, [(0, task(task_name, [slot("08:00", "16:00", 0, 3)]))])
        QApplication.processEvents()

        grid = panel._schedule_views[Weekday.MONDAY]
        assert self.right_inset(panel) - grid.label_overhang() >= LABEL_CLEARANCE_PX

    def test_a_visible_gap_is_left_with_no_tasks_at_all(self, panel):
        from src.views.schedule_layout import LABEL_CLEARANCE_PX

        panel.set_tasks(Weekday.MONDAY, [])
        QApplication.processEvents()

        grid = panel._schedule_views[Weekday.MONDAY]
        assert self.right_inset(panel) - grid.label_overhang() >= LABEL_CLEARANCE_PX

    def test_the_button_is_centred_in_the_column(self, panel):
        grid = panel._schedule_views[Weekday.MONDAY]
        geometry = panel._new_task_rows[Weekday.MONDAY].geometry()

        left = geometry.x()
        right = grid.row_label_width - (geometry.x() + geometry.width())
        assert abs(left - right) <= 1

    def test_no_label_ink_lands_on_the_button(self, panel):
        """Rendered check, independent of the arithmetic above."""
        from PySide6.QtGui import QColor, QPixmap

        header = panel._time_headers[Weekday.MONDAY]
        button = panel._new_task_rows[Weekday.MONDAY]

        button.hide()  # count only the ruler's own painting
        QApplication.processEvents()
        pixmap = QPixmap(header.size())
        pixmap.fill(QColor("white"))
        header.render(pixmap)
        button.show()

        image = pixmap.toImage()
        geometry = button.geometry()
        on_button = sum(
            1
            for x in range(geometry.x(), geometry.x() + geometry.width())
            for y in range(image.height())
            if QColor(image.pixel(x, y)).lightness() < 100
        )

        assert on_button == 0

    def test_every_label_is_centred_on_its_tick(self, panel):
        """No odd-one-out alignment; the geometry does the work instead."""
        header = panel._time_headers[Weekday.MONDAY]
        assert not hasattr(header, "_label_box")
