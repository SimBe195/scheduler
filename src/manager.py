from typing import Generic, TypeVar
from .types import ID

T = TypeVar("T")


class Manager(Generic[T]):
    def __init__(self) -> None:
        self._managed_objects: dict[ID, T] = {}

    def _get_next_id(self) -> ID:
        if not self._managed_objects:
            return 0
        return max(self._managed_objects.keys()) + 1

    def add(self, object: T) -> None:
        self._managed_objects[self._get_next_id()] = object

    def delete(self, id: ID) -> None:
        self._managed_objects.pop(id)

    def get(self, id: ID) -> T:
        return self._managed_objects[id]

    def set(self, id: ID, object: T) -> None:
        self._managed_objects[id] = object

    def all(self) -> list[tuple[ID, T]]:
        return list(self._managed_objects.items())

    def has_id(self, id: ID) -> bool:
        return id in self._managed_objects

    def clear(self) -> None:
        self._managed_objects.clear()
