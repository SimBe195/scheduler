from typing import Generic, TypeVar
from .types import ID

T = TypeVar("T")


class Manager(Generic[T]):
    def __init__(self) -> None:
        self._managed_objects: dict[ID, T] = {}
        self._order: list[ID] = []

    def _get_next_id(self) -> ID:
        if not self._managed_objects:
            return 0
        return max(self._managed_objects.keys()) + 1

    def add(self, object: T) -> ID:
        id = self._get_next_id()
        self._managed_objects[id] = object
        self._order.append(id)
        return id

    def remove(self, id: ID) -> None:
        self._managed_objects.pop(id)
        self._order.remove(id)

    def get(self, id: ID) -> T:
        return self._managed_objects[id]

    def set(self, id: ID, object: T) -> None:
        if not self.has_id(id):
            self._order.append(id)
        self._managed_objects[id] = object

    def set_order(self, order: list[ID]) -> None:
        assert set(order) == set(self._order)
        self._order = order

    def all(self) -> list[tuple[ID, T]]:
        return [(id, self._managed_objects[id]) for id in self._order]

    def has_id(self, id: ID) -> bool:
        return id in self._managed_objects

    def clear(self) -> None:
        self._managed_objects.clear()
        self._order.clear()
