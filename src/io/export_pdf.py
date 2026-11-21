import logging
from pathlib import Path

from PySide6.QtCore import QMargins, QRect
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

from ..assignment import Assignment
from ..colors import legible_text_color
from ..schedule_model import ScheduleModel
from ..task import Task
from ..timespan import Time, Timespan, format_minutes
from ..types import ID, Weekday
from ..views.painting import draw_note_label, rect_for_timespan
from ..views.qt_adapters import to_qcolor

logger = logging.getLogger(__name__)


def _employees_for_task(task_id: ID, task: Task, assignments: list[Assignment]) -> list[ID]:
    employees = set()
    employee_start_times = {}
    if not task.slots:
        return []
    for assignment in assignments:
        if assignment.task_id == task_id:
            employees.add(assignment.employee_id)
            employee_start_times.setdefault(assignment.employee_id, Time.of(17, 0))
            employee_start_times[assignment.employee_id] = min(
                employee_start_times[assignment.employee_id], assignment.timespan.start
            )

    employee_list = list(employees)
    employee_list.sort()
    employee_list.sort(key=lambda id: employee_start_times[id])

    return employee_list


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
    tasks: list[tuple[ID, Task]], task_employees: dict[ID, list[ID]], max_rows_per_page: int
) -> list[list[tuple[ID, Task, list[ID]]]]:
    pages: list[list[tuple[ID, Task, list[ID]]]] = []
    curr: list[tuple[ID, Task, list[ID]]] = []
    used = 0
    for task_id, task in tasks:
        employees = task_employees[task_id]
        if not employees:
            continue
        if curr and used + len(employees) > max_rows_per_page:
            pages.append(curr)
            curr = []
            used = 0
        for start in range(0, len(employees), max_rows_per_page):
            chunk = employees[start : start + max_rows_per_page]
            if curr and used + len(chunk) > max_rows_per_page:
                pages.append(curr)
                curr = []
                used = 0
            curr.append((task_id, task, chunk))
            used += len(chunk)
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
        # QPainter reports an unwritable target by staying inactive rather than
        # raising, so this has to be checked explicitly.
        if not painter.isActive():
            logger.error("PDF konnte nicht geöffnet werden: %s", path)
            return False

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

        has_drawn_a_page = False
        for weekday in Weekday:
            daily_schedule = schedule_model.get_daily_schedule(weekday)
            tasks = daily_schedule.task_manager.all()
            assignments = daily_schedule.assignment_manager.all()
            assignments = _merged_assignments([assignment for _, assignment in assignments])

            task_id_to_employees = {
                task_id: _employees_for_task(task_id=task_id, task=task, assignments=assignments)
                for task_id, task in tasks
            }

            paginated_tasks = _paginate_tasks(
                tasks=tasks, task_employees=task_id_to_employees, max_rows_per_page=max_rows_per_page
            )

            for page_idx, page_tasks in enumerate(paginated_tasks):
                page_assignments = []
                for task_id, _, task_employees in page_tasks:
                    employee_ids = set(task_employees)
                    for assignment in assignments:
                        if assignment.task_id == task_id and assignment.employee_id in employee_ids:
                            page_assignments.append(assignment)
                if len(page_assignments) == 0:
                    continue
                # Guard on what has actually been drawn, not on the day index,
                # or a day without assignments leaves a blank page behind.
                if has_drawn_a_page:
                    printer.newPage()
                has_drawn_a_page = True

                page_rect = printer.pageLayout().paintRectPixels(printer.resolution())
                title_rect = QRect(page_rect.left(), page_rect.top(), page_rect.width(), title_height)

                row_area_height = sum(len(employee_ids) for _, _, employee_ids in page_tasks) * row_height
                work_rect_height = header_height + row_area_height
                work_rect = QRect(page_rect.left(), page_rect.top() + title_height, page_rect.width(), work_rect_height)

                row_label_width = max(font_metrics.horizontalAdvance(task.name) for _, task, _ in page_tasks) + 20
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

                page_time_ticks = sorted(page_time_ticks)

                page_start_time = page_time_ticks[0]
                page_end_time = page_time_ticks[-1]
                total_page_minutes = page_start_time.minutes_until(page_end_time)

                # Time header + vertical lines
                tick_boxes = set()
                for tick in sorted(page_time_ticks):
                    tick_string = str(tick)
                    minutes_from_start = page_start_time.minutes_until(tick)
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
                        tick_string,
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
                for task_id, task, task_employees in page_tasks:
                    num_rows = len(task_employees)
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

                    id_to_row = {id: current_row + i for i, id in enumerate(task_employees)}

                    for assignment in assignments:
                        if assignment.task_id != task_id or assignment.employee_id not in id_to_row:
                            continue
                        employee_id = assignment.employee_id
                        rect = rect_for_timespan(
                            timespan=assignment.timespan,
                            day_start=page_start_time,
                            day_end=page_end_time,
                            start_row=id_to_row[employee_id],
                            num_rows=1,
                            row_height=row_height,
                            grid_width=grid_width,
                            row_label_width=row_label_width,
                            top_offset=header_height,
                        )
                        rect.translate(work_rect.left(), work_rect.top())

                        painter.save()
                        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                        employee = schedule_model.employee_manager.get(employee_id)
                        text_color = legible_text_color(employee.color)
                        painter.fillRect(rect, to_qcolor(employee.color))
                        painter.setPen(to_qcolor(text_color))
                        painter.drawText(
                            rect, Qt.AlignmentFlag.AlignCenter | Qt.AlignmentFlag.AlignVCenter, employee.name
                        )
                        if assignment.note:
                            draw_note_label(painter, rect, assignment.note, base_font, bold=True)
                        painter.restore()

                    current_row += num_rows

                painter.setFont(base_font)
        painter.end()
        return True
    except Exception:
        logger.exception("Export des Gesamtplans fehlgeschlagen")
        return False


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
        if not painter.isActive():
            logger.error("PDF konnte nicht geöffnet werden: %s", path)
            return False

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
            painter.fillRect(stripe_rect, to_qcolor(employee.color))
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
            overflow_by_day: list[tuple[Weekday, list[tuple[int, str, str]]]] = []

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
                        overflow_by_day.append(
                            (
                                weekday,
                                [(index, *entry) for index, entry in enumerate(lines[line_index - 1 :], line_index)],
                            )
                        )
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

            for weekday, overflow in overflow_by_day:
                line_height = font_metrics.height() + 4
                continuation_top = page_rect.top() + page_padding + title_height + title_spacing
                lines_top = continuation_top + header_height + 6
                lines_per_page = max(1, (content_bottom - lines_top) // line_height)
                for start in range(0, len(overflow), lines_per_page):
                    printer.newPage()
                    painter.setFont(title_font)
                    painter.setPen(Qt.GlobalColor.black)
                    painter.drawText(
                        QRect(content_left, page_rect.top() + page_padding, content_width, title_height),
                        Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                        f"Wochenplan {employee.name} – {weekday.value} (Fortsetzung)",
                    )
                    painter.setFont(header_font)
                    painter.drawText(
                        QRect(content_left, continuation_top, content_width, header_height),
                        Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                        weekday.value,
                    )
                    painter.setFont(base_font)
                    for line_offset, (line_index, label, time_range) in enumerate(
                        overflow[start : start + lines_per_page]
                    ):
                        y = lines_top + line_offset * line_height
                        text = font_metrics.elidedText(
                            f"{line_index}. {label}", Qt.TextElideMode.ElideRight, content_width - 160
                        )
                        painter.drawText(
                            QRect(content_left, y, content_width, line_height),
                            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                            text,
                        )
                        if time_range:
                            painter.drawText(
                                QRect(content_left, y, content_width, line_height),
                                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                                time_range,
                            )
                    painter.setFont(footer_font)
                    painter.drawText(
                        footer_rect,
                        Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                        f"Gesamt: {format_minutes(week_total_minutes)} Stunden",
                    )

        painter.end()
        return True
    except Exception:
        logger.exception("Export der Mitarbeiter-Übersichten fehlgeschlagen")
        return False
