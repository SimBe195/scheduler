"""Drawing helpers shared by the on-screen grid and the PDF exporter.

Both renderers lay out the same thing — a time axis mapped onto a pixel width,
with assignment bars stacked in rows — so the geometry and the note label live
here rather than being written twice.
"""

from PySide6.QtCore import QRectF, QTime
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, Qt

from .timespan import Timespan

NOTE_BACKGROUND = QColor(255, 235, 80)
_NOTE_PADDING_X = 2
_NOTE_PADDING_Y = 2


def rect_for_timespan(
    timespan: Timespan,
    day_start: QTime,
    day_end: QTime,
    start_row: int,
    row_height: int,
    grid_width: int,
    row_label_width: int,
    num_rows: int = 1,
    top_offset: int = 0,
) -> QRectF:
    """Map a timespan and a row band onto a pixel rectangle."""
    day_minutes = day_start.secsTo(day_end) / 60
    if day_minutes <= 0:
        day_minutes = 1

    minutes_from_start = day_start.secsTo(timespan.start) / 60
    duration_minutes = timespan.total_minutes()

    return QRectF(
        row_label_width + int(minutes_from_start / day_minutes * grid_width) + 0.5,
        top_offset + start_row * row_height + 0.5,
        int(duration_minutes / day_minutes * grid_width) - 1,
        num_rows * row_height - 1,
    )


def draw_note_label(painter: QPainter, rect: QRectF, note: str, base_font: QFont, bold: bool = False) -> None:
    """Draw a small sticky-note label on the top-right corner of ``rect``."""
    painter.save()

    note_font = QFont(base_font)
    note_font.setBold(bold)
    note_font.setPointSize(max(6, base_font.pointSize() - 2 if not bold else base_font.pointSize() - 1))
    painter.setFont(note_font)

    metrics = QFontMetrics(note_font)
    max_width = max(10, int(rect.width()) - 6)
    elided = metrics.elidedText(note, Qt.TextElideMode.ElideRight, max_width - _NOTE_PADDING_X * 2)

    label_width = min(max_width, metrics.horizontalAdvance(elided) + _NOTE_PADDING_X * 2)
    label_height = metrics.height() + _NOTE_PADDING_Y * 2
    label_rect = QRectF(rect.right() - label_width + 5, rect.top() - 5, label_width, label_height)

    painter.setBrush(NOTE_BACKGROUND)
    painter.setPen(Qt.GlobalColor.black)
    painter.drawRect(label_rect)

    text_rect = QRectF(
        label_rect.left() + _NOTE_PADDING_X,
        label_rect.top() + _NOTE_PADDING_Y,
        label_rect.width() - _NOTE_PADDING_X * 2,
        label_rect.height() - _NOTE_PADDING_Y * 2,
    )
    painter.drawText(text_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, elided)

    painter.restore()
