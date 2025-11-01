from pathlib import Path

from PySide6.QtCore import QMargins, QRect, QTime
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
from src.colors import color_for_id, legible_text_color
from src.schedule_model import ScheduleModel
from src.task import Task
from src.timespan import Timespan
from src.types import ID, Weekday


def _concurrent_assignments_for_slot(slot: Timespan, assignments: list[tuple[ID, Assignment]]) -> int:

    slot_assignments = []
    for _, assignment in assignments:
        if assignment.timespan.overlaps(slot):
            slot_assignments.append(assignment)

    max_concurrent = 0
    curr_time = slot.start
    while curr_time < slot.end:
        concurrent = 0
        for assignment in slot_assignments:
            if assignment.timespan.contains(curr_time):
                concurrent += 1
        if concurrent > max_concurrent:
            max_concurrent = concurrent
        curr_time = curr_time.addSecs(60 * 5)

    return max_concurrent


def _concurrent_assignments_for_task(task_id: ID, task: Task, assignments: list[tuple[ID, Assignment]]) -> int:
    if not task.slots:
        return 0
    task_assignments = []
    for _, assignment in assignments:
        if assignment.task_id == task_id:
            task_assignments.append(assignment)

    return max(_concurrent_assignments_for_slot(slot, assignments) for slot in task.slots)


def _prep_rows(tasks: list[tuple[ID, Task]], assignments: list[tuple[ID, Assignment]]) -> dict[ID, int]:
    if not tasks:
        return {}

    task_id_to_num_rows = {}

    current_row = 0
    for task_id, task in tasks:

        concurrent = _concurrent_assignments_for_task(task_id=task_id, task=task, assignments=assignments)
        task_id_to_num_rows[task_id] = concurrent
        current_row += concurrent
    return task_id_to_num_rows


def _grid_width(page_rect: QRect, row_label_width: int, right_margin_px: int = 30) -> int:
    return page_rect.width() - row_label_width - right_margin_px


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
) -> QRect:
    day_minutes = day_start.secsTo(day_end) // 60
    start_minute = day_start.secsTo(timespan.start) // 60
    duration_minutes = timespan.total_minutes()
    x = row_label_width + int(start_minute / day_minutes * grid_width)
    y = header_height + start_row * row_height + 1
    w = int(duration_minutes / day_minutes * grid_width)
    h = num_rows * row_height - 2

    return QRect(x, y, w, h)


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
        font_metrics = QFontMetrics(base_font)

        printer.setResolution(int(font_metrics.fontDpi()))
        printer.setPageSize(QPageSize.PageSizeId.A4)
        printer.setPageOrientation(QPageLayout.Orientation.Landscape)
        printer.setPageMargins(QMargins(5, 5, 15, 15))

        palette = QPalette()
        painter = QPainter(printer)

        title_font = QFont(base_font)
        title_font.setPointSize(base_font.pointSize() + 4)

        title_height = QFontMetrics(title_font).height() + 8
        row_height = font_metrics.height() + 12
        header_height = int(row_height * 1.4)

        max_rows_per_page = max(
            1,
            (printer.pageLayout().paintRectPixels(printer.resolution()).height() - title_height - header_height)
            // row_height,
        )

        for weekday_idx, weekday in enumerate(Weekday):
            daily_schedule = schedule_model.get_daily_schedule(weekday)
            tasks = daily_schedule.task_manager.all()
            assignments = daily_schedule.assignment_manager.all()

            if tasks:
                day_start_time = min(slot.start for _, task in tasks for slot in task.slots)
                day_end_time = max(slot.end for _, task in tasks for slot in task.slots)
            else:
                day_start_time = QTime(7, 30)
                day_end_time = QTime(17, 0)

            total_day_minutes = day_start_time.secsTo(day_end_time) // 60

            task_id_to_num_rows = _prep_rows(tasks=tasks, assignments=assignments)

            paginated_tasks = _paginate_tasks(
                tasks=tasks, task_rows=task_id_to_num_rows, max_rows_per_page=max_rows_per_page
            )

            for page_idx, page_tasks in enumerate(paginated_tasks):
                if weekday_idx > 0 or page_idx > 0:
                    printer.newPage()

                page_rect = printer.pageLayout().paintRectPixels(printer.resolution())
                title_rect = QRect(page_rect.left(), page_rect.top(), page_rect.width(), title_height)

                row_area_height = sum(task_id_to_num_rows[id] for id, _ in page_tasks) * row_height
                work_rect_height = header_height + row_area_height
                work_rect = QRect(page_rect.left(), page_rect.top() + title_height, page_rect.width(), work_rect_height)

                row_label_width = max(font_metrics.horizontalAdvance(task.name) for _, task in page_tasks) + 20
                grid_width = _grid_width(page_rect=work_rect, row_label_width=row_label_width)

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
                    palette.dark(),
                )

                # Time header + vertical lines
                curr = day_start_time
                while True:
                    minutes_from_start = day_start_time.secsTo(curr) // 60
                    x = int(work_rect.left() + row_label_width + (minutes_from_start / total_day_minutes) * grid_width)
                    painter.drawText(
                        x - 25,
                        work_rect.top(),
                        50,
                        header_height,
                        Qt.AlignmentFlag.AlignCenter,
                        curr.toString("HH:mm"),
                    )
                    painter.drawLine(
                        x, work_rect.top() + header_height, x, work_rect.top() + header_height + row_area_height
                    )
                    if curr >= day_end_time:
                        break
                    curr = curr.addSecs(60 * 30)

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

                    task_assignments = {
                        assignment_id: assignment
                        for assignment_id, assignment in assignments
                        if assignment.task_id == task_id
                    }

                    for slot in task.slots:
                        concurrent = _concurrent_assignments_for_slot(slot, list(task_assignments.items()))
                        if concurrent == 0:
                            continue
                        rect = _rect_for_timespan(
                            day_start=day_start_time,
                            day_end=day_end_time,
                            timespan=slot,
                            start_row=current_row,
                            num_rows=concurrent,
                            row_label_width=row_label_width,
                            header_height=header_height,
                            row_height=row_height,
                            grid_width=grid_width,
                        )
                        rect.translate(work_rect.left(), work_rect.top())
                        painter.fillRect(rect, palette.light())

                    assignment_regions = set()
                    for id, assignment in task_assignments.items():
                        row = current_row
                        rect = _rect_for_timespan(
                            day_start=day_start_time,
                            day_end=day_end_time,
                            timespan=assignment.timespan,
                            start_row=current_row,
                            num_rows=1,
                            row_label_width=row_label_width,
                            header_height=header_height,
                            row_height=row_height,
                            grid_width=grid_width,
                        )
                        rect.translate(work_rect.left(), work_rect.top())
                        while any(rect.intersects(other_region) for other_region in assignment_regions):
                            row += 1
                            rect = _rect_for_timespan(
                                day_start=day_start_time,
                                day_end=day_end_time,
                                timespan=assignment.timespan,
                                start_row=row,
                                num_rows=1,
                                row_label_width=row_label_width,
                                header_height=header_height,
                                row_height=row_height,
                                grid_width=grid_width,
                            )
                            rect.translate(work_rect.left(), work_rect.top())

                        assignment_regions.add(rect)

                        painter.save()
                        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                        employee_id = task_assignments[id].employee_id
                        employee_name = schedule_model.employee_manager.get(employee_id).name
                        bg_color = color_for_id(employee_id)
                        text_color = legible_text_color(bg_color)
                        painter.fillRect(rect, bg_color)
                        painter.setPen(text_color)
                        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, employee_name)
                        painter.restore()

                    current_row += num_rows

                painter.setFont(base_font)
        painter.end()
        return True
    except Exception as e:
        print(e)
        return False
