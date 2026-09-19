"""Undo/redo as whole-schedule snapshots.

A schedule serialises to about 45 KB and takes well under a millisecond to
capture, so storing a snapshot per edit is far simpler than describing every
mutation as an invertible command — and it cannot drift out of step with the
model the way hand-written inverses can.
"""

from typing import Any

DEFAULT_LIMIT = 50


class SnapshotHistory:
    def __init__(self, limit: int = DEFAULT_LIMIT) -> None:
        self._limit = max(1, limit)
        self._undo: list[dict[str, Any]] = []
        self._redo: list[dict[str, Any]] = []

    def push(self, snapshot: dict[str, Any]) -> None:
        """Record the state *before* an edit.

        Doing something new abandons the redo branch, as everywhere else.
        """
        self._undo.append(snapshot)
        del self._undo[: -self._limit]
        self._redo.clear()

    @property
    def can_undo(self) -> bool:
        return bool(self._undo)

    @property
    def can_redo(self) -> bool:
        return bool(self._redo)

    def undo(self, current: dict[str, Any]) -> dict[str, Any] | None:
        """Return the state to go back to, or None if there is nothing to undo."""
        if not self._undo:
            return None
        self._redo.append(current)
        del self._redo[: -self._limit]
        return self._undo.pop()

    def redo(self, current: dict[str, Any]) -> dict[str, Any] | None:
        if not self._redo:
            return None
        self._undo.append(current)
        del self._undo[: -self._limit]
        return self._redo.pop()

    def clear(self) -> None:
        self._undo.clear()
        self._redo.clear()

    @property
    def depth(self) -> tuple[int, int]:
        """(undo, redo) sizes — for tests and diagnostics."""
        return len(self._undo), len(self._redo)
