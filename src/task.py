from dataclasses import dataclass
from datetime import time


@dataclass
class Task:
    name: str
    timeslots: list[time]
