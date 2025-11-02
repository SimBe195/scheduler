from pathlib import Path

from PySide6.QtCore import QMargins, QRect, QTime, QRectF
from PySide6.QtGui import (
    QFont,
    QFontMetrics,
    QPageLayout,
    QPageSize,
    QPainter,
    QPalette,
    QPdfWriter,
    Qt,
)

from src.assignment import Assignment
from src.colors import legible_text_color
from src.schedule_model import ScheduleModel
from src.task import Task
from src.timespan import Timespan
from src.types import ID, Weekday


def _employees_for_task(task_id: ID, task: Task, assignments: list[Assignment]) -> list[ID]:
    employees = set()
    employee_start_times = {}
    if not task.slots:
        return []
    for assignment in assignments:
        if assignment.task_id == task_id:
            employees.add(assignment.employee_id)
            employee_start_times.setdefault(assignment.employee_id, QTime(17, 0))
            employee_start_times[assignment.employee_id] = min(
                employee_start_times[assignment.employee_id], assignment.timespan.start
            )

    employee_list = list(employees)
    employee_list.sort()
    employee_list.sort(key=lambda id: employee_start_times[id])

    return employee_list


def _rect_for_timespan(
    day_start: QTime,
    day_end: QTime,
    timespan: Timespan,
    start_row: int,
    num_rows: int,
    row_label_width: int,
    header_height: int,
    row_height: int,
    grid_width: int,
) -> QRectF:
    day_minutes = day_start.secsTo(day_end) // 60
    start_minute = day_start.secsTo(timespan.start) // 60
    duration_minutes = timespan.total_minutes()
    x = row_label_width + int(start_minute / day_minutes * grid_width) + 0.5
    y = header_height + start_row * row_height + 0.5
    w = int(duration_minutes / day_minutes * grid_width) - 1
    h = num_rows * row_height - 1

    return QRectF(x, y, w, h)


def _merged_assignments(assignments: list[Assignment]) -> list[Assignment]:
    merged_assignments: list[Assignment] = []
    for assignment in assignments:
        found_match = False
        for merged in merged_assignments:
            if merged.task_id == assignment.task_id and merged.employee_id == assignment.employee_id:
                if assignment.timespan.end == merged.timespan.start:
                    merged.timespan.start = assignment.timespan.start
                    found_match = True
                    break
                if assignment.timespan.start == merged.timespan.end:
                    merged.timespan.end = assignment.timespan.end
                    found_match = True
                    break
        if not found_match:
            merged_assignments.append(Assignment(
                employee_id=assignment.employee_id,
                task_id=Assignment.task_id,
                timespan=Timespan(start=assignment.timespan.start, end=assignment.timespan.end),
            ))

    # Recurse until no more change
    if len(merged_assignments) < len(assignments):
        merged_assignments = _merged_assignments(merged_assignments)

    return merged_assignments


def _paginate_tasks(
    tasks: list[tuple[ID, Task]], task_rows: dict[ID, int], max_rows_per_page: int
) -> list[list[tuple[ID, Task]]]:
    pages = []
    curr = []

    used = 0
    for task_id, task in tasks:
        need = task_rows[task_id]
        if curr and used + need > max_rows_per_page:
            pages.append(curr)
            curr = []
            used = 0
        curr.append((task_id, task))
        used += need
    if curr:
        pages.append(curr)
    return pages


def export_schedule_to_pdf(schedule_model: ScheduleModel, path: Path) -> bool:
    try:
        printer = QPdfWriter(str(path))
        base_font = QFont()
        base_font.setPointSize(8)
        font_metrics = QFontMetrics(base_font)

        printer.setResolution(int(font_metrics.fontDpi()))
        printer.setPageSize(QPageSize.PageSizeId.A4)
        printer.setPageOrientation(QPageLayout.Orientation.Landscape)
        printer.setPageMargins(QMargins(5, 5, 15, 15))

        palette = QPalette()
        painter = QPainter(printer)

        title_font = QFont(base_font)
        title_font.setBold(True)
        title_font.setPointSize(base_font.pointSize() + 8)

        title_height = QFontMetrics(title_font).height() + 8
        row_height = font_metrics.height() + 6
        header_height = int(font_metrics.height() * 2 - 8)

        max_rows_per_page = max(
            1,
            (printer.pageLayout().paintRectPixels(printer.resolution()).height() - title_height - header_height)
            // row_height,
        )

        for weekday_idx, weekday in enumerate(Weekday):
            daily_schedule = schedule_model.get_daily_schedule(weekday)
            tasks = daily_schedule.task_manager.all()
            assignments = daily_schedule.assignment_manager.all()
            assignments = _merged_assignments([assignment for _, assignment in assignments])

            task_id_to_employees = {
                task_id: _employees_for_task(task_id=task_id, task=task, assignments=assignments)
                for task_id, task in tasks
            }
            task_id_to_num_rows = {task_id: len(employees) for task_id, employees in task_id_to_employees.items()}

            paginated_tasks = _paginate_tasks(
                tasks=tasks, task_rows=task_id_to_num_rows, max_rows_per_page=max_rows_per_page
            )

            for page_idx, page_tasks in enumerate(paginated_tasks):
                page_assignments = []
                for task_id, _ in page_tasks:
                    for assignment in assignments:
                        if assignment.task_id == task_id:
                            page_assignments.append(assignment)
                if len(page_assignments) == 0:
                    continue
                if weekday_idx > 0 or page_idx > 0:
                    printer.newPage()

                page_rect = printer.pageLayout().paintRectPixels(printer.resolution())
                title_rect = QRect(page_rect.left(), page_rect.top(), page_rect.width(), title_height)

                row_area_height = sum(task_id_to_num_rows[id] for id, _ in page_tasks) * row_height
                work_rect_height = header_height + row_area_height
                work_rect = QRect(page_rect.left(), page_rect.top() + title_height, page_rect.width(), work_rect_height)

                row_label_width = max(font_metrics.horizontalAdvance(task.name) for _, task in page_tasks) + 20
                grid_width = work_rect.width() - row_label_width - 30

                painter.setFont(title_font)
                if len(paginated_tasks) == 1:
                    title = f"Zeitplan - {weekday.value}"
                else:
                    title = f"Zeitplan - {weekday.value} {page_idx + 1}"
                painter.drawText(title_rect, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter, title)
                painter.setFont(base_font)

                # Task header background
                painter.fillRect(
                    work_rect.left(),
                    work_rect.top() + header_height,
                    row_label_width,
                    row_area_height,
                    palette.accent(),
                )

                # Grid background
                painter.fillRect(
                    work_rect.left() + row_label_width,
                    work_rect.top() + header_height,
                    grid_width,
                    row_area_height,
                    palette.light(),
                )

                painter.drawLine(
                    work_rect.left() + row_label_width,
                    work_rect.top() + header_height,
                    work_rect.left() + row_label_width,
                    work_rect.top() + header_height + row_area_height,
                )
                painter.drawLine(
                    work_rect.left() + row_label_width + grid_width,
                    work_rect.top() + header_height,
                    work_rect.left() + row_label_width + grid_width,
                    work_rect.top() + header_height + row_area_height,
                )

                page_time_ticks = set()
                for assignment in page_assignments:
                    page_time_ticks.add(assignment.timespan.start)
                    page_time_ticks.add(assignment.timespan.end)

                page_time_ticks = list(sorted(page_time_ticks))

                page_start_time = page_time_ticks[0]
                page_end_time = page_time_ticks[-1]
                total_page_minutes = page_start_time.secsTo(page_end_time) // 60

                # Time header + vertical lines
                tick_boxes = set()
                for tick in sorted(page_time_ticks):
                    tick_string = tick.toString("HH:mm")
                    minutes_from_start = page_start_time.secsTo(tick) // 60
                    x = int(work_rect.left() + row_label_width + (minutes_from_start / total_page_minutes) * grid_width)
                    width = font_metrics.horizontalAdvance(tick_string)
                    painter.save()
                    rect = QRect(x - width // 2, work_rect.top(), width, header_height)
                    if any(rect.intersects(other) for other in tick_boxes):
                        rect.translate(0, -header_height // 2)
                    else:
                        tick_boxes.add(rect)
                    painter.drawText(
                        rect,
                        Qt.AlignmentFlag.AlignCenter,
                        tick.toString("HH:mm"),
                    )
                    painter.restore()
                    painter.drawLine(
                        x, work_rect.top() + header_height, x, work_rect.top() + header_height + row_area_height
                    )

                painter.drawLine(
                    work_rect.left(), work_rect.top() + header_height, work_rect.left(), work_rect.bottom()
                )
                painter.drawLine(
                    work_rect.left(),
                    work_rect.top() + header_height,
                    work_rect.left() + row_label_width + grid_width,
                    work_rect.top() + header_height,
                )

                font = painter.font()
                font.setBold(True)
                painter.setFont(font)

                current_row = 0
                for task_id, task in page_tasks:
                    num_rows = task_id_to_num_rows[task_id]
                    if num_rows == 0:
                        continue
                    name_rect = QRect(
                        work_rect.left(),
                        work_rect.top() + header_height + current_row * row_height,
                        row_label_width,
                        num_rows * row_height,
                    )
                    painter.drawText(name_rect, Qt.AlignmentFlag.AlignCenter, task.name)

                    y_bottom = work_rect.top() + header_height + (current_row + num_rows) * row_height
                    painter.drawLine(
                        work_rect.left(), y_bottom, work_rect.left() + row_label_width + grid_width, y_bottom
                    )

                    task_employees = _employees_for_task(task_id=task_id, task=task, assignments=assignments)
                    id_to_row = {id: current_row + i for i, id in enumerate(task_employees)}

                    for assignment in assignments:
                        if assignment.task_id != task_id:
                            continue
                        employee_id = assignment.employee_id
                        rect = _rect_for_timespan(
                            day_start=page_start_time,
                            day_end=page_end_time,
                            timespan=assignment.timespan,
                            start_row=id_to_row[employee_id],
                            num_rows=1,
                            row_label_width=row_label_width,
                            header_height=header_height,
                            row_height=row_height,
                            grid_width=grid_width,
                        )
                        rect.translate(work_rect.left(), work_rect.top())

                        painter.save()
                        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                        employee = schedule_model.employee_manager.get(employee_id)
                        text_color = legible_text_color(employee.color)
                        painter.fillRect(rect, employee.color)
                        painter.setPen(text_color)
                        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, employee.name)
                        painter.restore()

                    current_row += num_rows

                painter.setFont(base_font)
        painter.end()
        return True
    except Exception as e:
        print(e)
        return False
