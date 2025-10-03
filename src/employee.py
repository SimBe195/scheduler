from dataclasses import dataclass


@dataclass
class Employee:
    id: int
    name: str
    total_hours: int
