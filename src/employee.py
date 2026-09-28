from dataclasses import dataclass

from .colors import Color


@dataclass
class Employee:
    name: str
    total_minutes: int
    color: Color
