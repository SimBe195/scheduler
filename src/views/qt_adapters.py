"""Translation between the model's value types and Qt's.

The model knows nothing about Qt, so every widget that hands a ``Time`` or a
``Color`` to Qt - or takes one back from it - passes through here.
"""

from PySide6.QtCore import QTime
from PySide6.QtGui import QColor

from ..colors import Color
from ..timespan import Time


def to_qtime(time: Time) -> QTime:
    return QTime(time.hour, time.minute)


def from_qtime(time: QTime) -> Time:
    return Time.of(time.hour(), time.minute())


def to_qcolor(color: Color) -> QColor:
    return QColor(color.red, color.green, color.blue)


def from_qcolor(color: QColor) -> Color:
    return Color(color.red(), color.green(), color.blue())
