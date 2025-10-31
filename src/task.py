from dataclasses import dataclass
from .timespan import Timespan


@dataclass
class Task:
    name: str
    timespans: list[Timespan]
