from pathlib import Path

from PySide6.QtCore import QMargins, QRect, QTime, QRectF
from PySide6.QtGui import (
    QColor,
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
from src.timespan import Timespan, format_minutes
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


def _draw_note_label(painter: QPainter, rect: QRectF, note: str, base_font: QFont) -> None:
    painter.save()
    note_font = QFont(base_font)
    note_font.setBold(True)
    note_font.setPointSize(max(6, base_font.pointSize() - 1))
    painter.setFont(note_font)
    metrics = QFontMetrics(note_font)
    padding_x = 2
    padding_y = 2
    max_width = max(10, int(rect.width()) - 6)
    elided = metrics.elidedText(note, Qt.TextElideMode.ElideRight, max_width - padding_x * 2)
    text_width = metrics.horizontalAdvance(elided)
    text_height = metrics.height()
    label_width = min(max_width, text_width + padding_x * 2)
    label_height = text_height + padding_y * 2
    label_rect = QRectF(rect.right() - label_width + 5, rect.top() - 5, label_width, label_height)
    painter.setBrush(QColor(255, 235, 80))
    painter.setPen(Qt.GlobalColor.black)
    painter.drawRect(label_rect)
    text_rect = QRectF(
        label_rect.left() + padding_x,
        label_rect.top() + padding_y,
        label_rect.width() - padding_x * 2,
        label_rect.height() - padding_y * 2,
    )
    painter.drawText(text_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, elided)
    painter.restore()


def _merged_assignments(assignments: list[Assignment]) -> list[Assignment]:
    merged_assignments: list[Assignment] = []
    for assignment in assignments:
        found_match = False
        for merged in merged_assignments:
            if (
                merged.task_id == assignment.task_id
                and merged.employee_id == assignment.employee_id
                and merged.note == assignment.note
            ):
                if assignment.timespan.end == merged.timespan.start:
                    merged.timespan.start = assignment.timespan.start
                    found_match = True
                    break
                if assignment.timespan.start == merged.timespan.end:
                    merged.timespan.end = assignment.timespan.end
                    found_match = True
                    break
        if not found_match:
            merged_assignments.append(
                Assignment(
                    employee_id=assignment.employee_id,
                    task_id=assignment.task_id,
                    timespan=Timespan(start=assignment.timespan.start, end=assignment.timespan.end),
                    note=assignment.note,
                )
            )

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


def _employee_day_lines(
    schedule_model: ScheduleModel, weekday: Weekday, employee_id: ID
) -> tuple[list[tuple[str, str]], int]:
    daily_schedule = schedule_model.get_daily_schedule(weekday=weekday)
    employee_assignments = [assignment for _, assignment in daily_schedule.assignments_for_employee(employee_id)]

    if not employee_assignments:
        return [("Keine Zuweisungen", "")], 0

    employee_assignments = _merged_assignments(employee_assignments)
    employee_assignments.sort(key=lambda assignment: assignment.timespan)
    day_total_minutes = sum(assignment.timespan.total_minutes() for assignment in employee_assignments)

    lines: list[tuple[str, str]] = []
    prev_end = employee_assignments[0].timespan.start
    for assignment in employee_assignments:
        if assignment.timespan.start > prev_end:
            lines.append(("Pause", str(Timespan(prev_end, assignment.timespan.start))))
        task = daily_schedule.task_manager.get(assignment.task_id)
        if assignment.note:
            label = f"{task.name} ({assignment.note})"
        else:
            label = task.name
        lines.append((label, str(assignment.timespan)))
        prev_end = assignment.timespan.end

    return lines, day_total_minutes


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
                    palette.midlight(),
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
                        painter.drawText(
                            rect, Qt.AlignmentFlag.AlignCenter | Qt.AlignmentFlag.AlignVCenter, employee.name
                        )
                        if assignment.note:
                            _draw_note_label(painter, rect, assignment.note, base_font)
                        painter.restore()

                    current_row += num_rows

                painter.setFont(base_font)
        painter.end()
        return True
    except Exception as e:
        print(e)
        return True


def export_employee_overviews_to_pdf(
    schedule_model: ScheduleModel, path: Path, employee_ids: list[ID] | None = None
) -> bool:
    try:
        printer = QPdfWriter(str(path))
        base_font = QFont()
        base_font.setPointSize(9)
        font_metrics = QFontMetrics(base_font)

        printer.setResolution(int(font_metrics.fontDpi()))
        printer.setPageSize(QPageSize.PageSizeId.A4)
        printer.setPageOrientation(QPageLayout.Orientation.Landscape)
        printer.setPageMargins(QMargins(10, 10, 10, 12))

        painter = QPainter(printer)

        title_font = QFont(base_font)
        title_font.setBold(True)
        title_font.setPointSize(base_font.pointSize() + 10)
        title_metrics = QFontMetrics(title_font)
        title_height = title_metrics.height() + 6

        header_font = QFont(base_font)
        header_font.setBold(True)
        header_metrics = QFontMetrics(header_font)
        header_height = header_metrics.height() * 2 + 6

        footer_font = QFont(base_font)
        footer_font.setBold(True)
        footer_font.setPointSize(base_font.pointSize() + 1)
        footer_metrics = QFontMetrics(footer_font)
        footer_height = footer_metrics.height() + 8
        page_padding = 16
        title_spacing = 24

        employees = list(schedule_model.employee_manager.all())
        employees.sort(key=lambda entry: entry[1].name)
        if employee_ids is not None:
            employee_id_set = set(employee_ids)
            employees = [entry for entry in employees if entry[0] in employee_id_set]

        for employee_idx, (employee_id, employee) in enumerate(employees):
            if employee_idx > 0:
                printer.newPage()

            page_rect = printer.pageLayout().paintRectPixels(printer.resolution())
            content_left = page_rect.left() + page_padding
            content_right = page_rect.right() - page_padding
            content_width = max(1, content_right - content_left)

            title_rect = QRect(
                page_rect.left(),
                page_rect.top() + page_padding,
                page_rect.width(),
                title_height,
            )

            painter.setFont(title_font)
            stripe_width = 18
            stripe_rect = QRect(content_left, title_rect.top(), stripe_width, title_height)
            painter.fillRect(stripe_rect, employee.color)
            painter.setPen(Qt.GlobalColor.black)
            title_text_rect = QRect(
                stripe_rect.right() + 8,
                title_rect.top(),
                title_rect.width() - (stripe_width + 8),
                title_rect.height(),
            )
            painter.drawText(
                title_text_rect,
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                f"Wochenplan {employee.name}",
            )

            content_top = title_rect.bottom() + title_spacing
            content_bottom = page_rect.bottom() - page_padding - footer_height
            content_height = max(0, content_bottom - content_top)

            week_total_minutes = 0

            top_cols = 3
            row_gap = 12
            row_height = max(1, (content_height - row_gap) // 2)
            col_spacing = 30
            col_width = max(
                1, int(content_width / max(top_cols, 5 - top_cols)) - col_spacing * (max(top_cols, 5 - top_cols) - 1)
            )

            for index, weekday in enumerate(Weekday):
                is_top_row = index < top_cols
                row_index = index if is_top_row else index - top_cols
                col_left = content_left + row_index * col_width + row_index * col_spacing
                row_top = content_top if is_top_row else content_top + row_height + row_gap
                column_rect = QRect(col_left, row_top, col_width, row_height)
                header_rect = QRect(col_left, row_top, col_width, header_height)

                lines, day_total_minutes = _employee_day_lines(schedule_model, weekday, employee_id)
                week_total_minutes += day_total_minutes

                painter.setFont(header_font)
                painter.drawText(
                    header_rect,
                    Qt.AlignmentFlag.AlignCenter,
                    f"{weekday.value}\n{format_minutes(day_total_minutes)} Stunden",
                )

                painter.setFont(base_font)
                line_height = font_metrics.height() + 4
                y = header_rect.bottom() + 6
                if lines == [("Keine Zuweisungen", "")]:
                    text = font_metrics.elidedText(lines[0][0], Qt.TextElideMode.ElideRight, column_rect.width() - 8)
                    painter.drawText(
                        QRect(column_rect.left() + 4, y, column_rect.width() - 8, line_height),
                        Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                        text,
                    )
                    continue

                time_sample = "00:00 - 00:00 Uhr"
                time_width = font_metrics.horizontalAdvance(time_sample)
                prefix_width = font_metrics.horizontalAdvance("10. ")
                name_padding = 6

                for line_index, (label, time_range) in enumerate(lines, start=1):
                    if y + line_height > column_rect.bottom():
                        break
                    prefix = f"{line_index}. "
                    available = column_rect.width() - 8 - time_width - prefix_width - name_padding
                    available = max(0, available)
                    name = font_metrics.elidedText(label, Qt.TextElideMode.ElideRight, available)
                    left_text = f"{prefix}{name}"
                    painter.drawText(
                        QRect(column_rect.left() + 4, y, column_rect.width() - 8, line_height),
                        Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                        left_text,
                    )
                    if time_range:
                        painter.drawText(
                            QRect(column_rect.left() + 4, y, column_rect.width() - 8, line_height),
                            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                            time_range,
                        )
                    y += line_height

            painter.setFont(footer_font)
            footer_rect = QRect(
                page_rect.left() + page_padding,
                content_bottom + 4,
                page_rect.width() - 2 * page_padding,
                footer_height,
            )
            painter.drawText(
                footer_rect,
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                f"Gesamt: {format_minutes(week_total_minutes)} Stunden",
            )

        painter.end()
        return True
    except Exception as e:
        print(e)
        return False
