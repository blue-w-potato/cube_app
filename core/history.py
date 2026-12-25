"""目前有哪些解題紀錄。"""
from __future__ import annotations

from collections.abc import Iterable

from core.solve import Solve


class SolveHistory:
    """每筆紀錄有一個固定的編號，刪除其他紀錄也不會改變。"""

    def __init__(self, solves: Iterable[Solve]):
        self._solves = dict(enumerate(solves))
        self._next_id = len(self._solves)

    @property
    def solves(self) -> tuple[Solve, ...]:
        """由舊到新。"""
        return tuple(self._solves.values())

    @property
    def items(self) -> tuple[tuple[int, Solve], ...]:
        """（編號, 紀錄），由舊到新。"""
        return tuple(self._solves.items())

    def get(self, solve_id: int) -> Solve | None:
        return self._solves.get(solve_id)

    def id_of(self, solve: Solve) -> int | None:
        return next((solve_id for solve_id, item in reversed(self.items) if item is solve), None)

    def add(self, solve: Solve) -> None:
        self._solves[self._next_id] = solve
        self._next_id += 1

    def remove(self, solve_id: int) -> None:
        self._solves.pop(solve_id, None)
