import re

import pytest
from PySide6.QtPdf import QPdfDocument

from src.io.export_pdf import (
    _employees_for_task,
    _merged_assignments,
    _paginate_tasks,
    export_employee_overviews_to_pdf,
    export_schedule_to_pdf,
)
from src.schedule_model import ScheduleModel
from src.types import Weekday

from .conftest import assignment, employee, slot, span, task


def page_count(pdf_path) -> int:
    return len(re.findall(rb"/Type\s*/Page[^s]", pdf_path.read_bytes()))


def pdf_text(pdf_path) -> str:
    document = QPdfDocument()
    document.load(str(pdf_path))
    return "".join(
        document.getAllText(page).text().replace("\r", "").replace("\n", "") for page in range(document.pageCount())
    )


@pytest.fixture
def model() -> ScheduleModel:
    model = ScheduleModel()
    model.add_employee(employee("Anna", color="#ff0000"))
    model.add_employee(employee("Ben", color="#0000ff"))
    model.add_task(Weekday.TUESDAY, task("Kasse", [slot("08:00", "16:00", 1, 3)]))
    model.add_assignment(Weekday.TUESDAY, assignment(0, 0, "09:00", "12:00"))
    model.add_assignment(Weekday.TUESDAY, assignment(1, 0, "12:00", "15:00", note="Anlernen"))
    return model


class TestScheduleExport:
    def test_writes_a_pdf_and_reports_success(self, model, tmp_path):
        out = tmp_path / "plan.pdf"
        assert export_schedule_to_pdf(model, out) is True
        assert out.exists() and out.stat().st_size > 0
        assert out.read_bytes().startswith(b"%PDF")

    def test_reports_failure_when_the_file_cannot_be_written(self, model, tmp_path):
        unwritable = tmp_path / "no_such_directory" / "plan.pdf"
        assert export_schedule_to_pdf(model, unwritable) is False

    def test_a_day_without_assignments_leaves_no_blank_page(self, model, tmp_path):
        """Monday has a task but no assignments; only Tuesday should print."""
        model.add_task(Weekday.MONDAY, task("Leerer Tag", [slot("08:00", "16:00", 1, 3)]))

        out = tmp_path / "plan.pdf"
        assert export_schedule_to_pdf(model, out) is True
        assert page_count(out) == 1

    def test_one_page_per_populated_day(self, model, tmp_path):
        model.add_task(Weekday.THURSDAY, task("Lager", [slot("08:00", "16:00", 1, 3)]))
        model.add_assignment(Weekday.THURSDAY, assignment(0, 0, "09:00", "12:00"))

        out = tmp_path / "plan.pdf"
        export_schedule_to_pdf(model, out)
        assert page_count(out) == 2

    def test_an_empty_model_still_succeeds(self, tmp_path):
        out = tmp_path / "plan.pdf"
        assert export_schedule_to_pdf(ScheduleModel(), out) is True

    def test_every_employee_in_an_oversized_task_is_exported(self, tmp_path):
        model = ScheduleModel()
        task_id = model.add_task(Weekday.MONDAY, task("Große Aufgabe", [slot("08:00", "09:00", 0, 50)]))
        for index in range(50):
            employee_id = model.add_employee(employee(f"Person{index:02d}"))
            model.add_assignment(Weekday.MONDAY, assignment(employee_id, task_id, "08:00", "09:00"))

        out = tmp_path / "plan.pdf"
        assert export_schedule_to_pdf(model, out)
        assert page_count(out) > 1
        text = pdf_text(out)
        assert all(f"Person{index:02d}" in text for index in range(50))


class TestEmployeeOverviewExport:
    def test_writes_a_pdf(self, model, tmp_path):
        out = tmp_path / "ma.pdf"
        assert export_employee_overviews_to_pdf(model, out) is True
        assert out.read_bytes().startswith(b"%PDF")

    def test_one_page_per_selected_employee(self, model, tmp_path):
        out = tmp_path / "ma.pdf"
        export_employee_overviews_to_pdf(model, out, employee_ids=[0])
        assert page_count(out) == 1

        both = tmp_path / "both.pdf"
        export_employee_overviews_to_pdf(model, both, employee_ids=[0, 1])
        assert page_count(both) == 2

    def test_reports_failure_when_the_file_cannot_be_written(self, model, tmp_path):
        assert export_employee_overviews_to_pdf(model, tmp_path / "nope" / "ma.pdf") is False

    def test_an_employee_without_assignments_still_gets_a_page(self, model, tmp_path):
        model.add_employee(employee("Clara"))
        out = tmp_path / "ma.pdf"
        assert export_employee_overviews_to_pdf(model, out, employee_ids=[2]) is True
        assert page_count(out) == 1

    def test_every_assignment_is_exported_when_a_day_needs_continuation(self, tmp_path):
        model = ScheduleModel()
        employee_id = model.add_employee(employee("Anna"))
        for index in range(45):
            start_minutes = 7 * 60 + 30 + index * 10
            start = f"{start_minutes // 60:02d}:{start_minutes % 60:02d}"
            end_minutes = start_minutes + 5
            end = f"{end_minutes // 60:02d}:{end_minutes % 60:02d}"
            task_id = model.add_task(Weekday.MONDAY, task(f"Job{index:02d}", [slot(start, end, 0, 1)]))
            model.add_assignment(Weekday.MONDAY, assignment(employee_id, task_id, start, end))

        out = tmp_path / "employee.pdf"
        assert export_employee_overviews_to_pdf(model, out, [employee_id])
        assert page_count(out) > 1
        text = pdf_text(out)
        assert all(f"Job{index:02d}" in text for index in range(45))


class TestMergeAdjacentAssignments:
    def test_adjacent_assignments_merge(self):
        merged = _merged_assignments([assignment(0, 0, "08:00", "10:00"), assignment(0, 0, "10:00", "12:00")])
        assert len(merged) == 1
        assert merged[0].timespan == span("08:00", "12:00")

    def test_merging_works_in_either_order(self):
        merged = _merged_assignments([assignment(0, 0, "10:00", "12:00"), assignment(0, 0, "08:00", "10:00")])
        assert len(merged) == 1
        assert merged[0].timespan == span("08:00", "12:00")

    def test_three_adjacent_assignments_collapse(self):
        merged = _merged_assignments(
            [
                assignment(0, 0, "08:00", "10:00"),
                assignment(0, 0, "10:00", "12:00"),
                assignment(0, 0, "12:00", "14:00"),
            ]
        )
        assert len(merged) == 1
        assert merged[0].timespan == span("08:00", "14:00")

    def test_a_gap_prevents_merging(self):
        merged = _merged_assignments([assignment(0, 0, "08:00", "10:00"), assignment(0, 0, "11:00", "12:00")])
        assert len(merged) == 2

    def test_different_employees_do_not_merge(self):
        merged = _merged_assignments([assignment(0, 0, "08:00", "10:00"), assignment(1, 0, "10:00", "12:00")])
        assert len(merged) == 2

    def test_different_tasks_do_not_merge(self):
        merged = _merged_assignments([assignment(0, 0, "08:00", "10:00"), assignment(0, 1, "10:00", "12:00")])
        assert len(merged) == 2

    def test_different_notes_do_not_merge(self):
        merged = _merged_assignments(
            [assignment(0, 0, "08:00", "10:00", note="A"), assignment(0, 0, "10:00", "12:00", note="B")]
        )
        assert len(merged) == 2

    def test_the_input_is_not_mutated(self):
        original = [assignment(0, 0, "08:00", "10:00"), assignment(0, 0, "10:00", "12:00")]
        _merged_assignments(original)
        assert original[0].timespan == span("08:00", "10:00")

    def test_empty_input(self):
        assert _merged_assignments([]) == []


class TestPagination:
    def test_tasks_fitting_on_one_page_stay_together(self):
        tasks = [(0, task("A")), (1, task("B"))]
        pages = _paginate_tasks(tasks, {0: [0, 1], 1: [2, 3]}, max_rows_per_page=10)
        assert len(pages) == 1

    def test_tasks_break_across_pages(self):
        tasks = [(0, task("A")), (1, task("B")), (2, task("C"))]
        pages = _paginate_tasks(tasks, {0: list(range(4)), 1: list(range(4)), 2: list(range(4))}, max_rows_per_page=8)
        assert [len(page) for page in pages] == [2, 1]

    def test_a_task_taller_than_a_page_is_split_without_losing_employees(self):
        pages = _paginate_tasks([(0, task("A"))], {0: list(range(25))}, max_rows_per_page=10)
        assert [len(page[0][2]) for page in pages] == [10, 10, 5]
        assert [employee_id for page in pages for employee_id in page[0][2]] == list(range(25))

    def test_no_tasks_means_no_pages(self):
        assert _paginate_tasks([], {}, max_rows_per_page=10) == []


class TestEmployeesForTask:
    def test_sorted_by_first_start_time(self):
        assignments = [assignment(1, 0, "12:00", "14:00"), assignment(0, 0, "08:00", "10:00")]
        assert _employees_for_task(0, task(), assignments) == [0, 1]

    def test_only_employees_of_that_task(self):
        assignments = [assignment(0, 0, "08:00", "10:00"), assignment(1, 1, "08:00", "10:00")]
        assert _employees_for_task(0, task(), assignments) == [0]

    def test_an_employee_appears_once(self):
        assignments = [assignment(0, 0, "08:00", "10:00"), assignment(0, 0, "11:00", "12:00")]
        assert _employees_for_task(0, task(), assignments) == [0]

    def test_a_task_without_slots_has_no_rows(self):
        assignments = [assignment(0, 0, "08:00", "10:00")]
        assert _employees_for_task(0, task("Leer", []), assignments) == []
