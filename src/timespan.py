from dataclasses import dataclass

from PySide6.QtCore import QTime


@dataclass
class Timespan:
    start: QTime
    end: QTime
