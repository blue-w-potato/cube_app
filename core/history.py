"""目前有哪些解題紀錄。"""
from __future__ import annotations

from collections.abc import Iterable

from core.solve import Solve


class SolveHistory:
    """紀錄只會增加，所以位置可以當作編號。"""

    def __init__(self, solves: Iterable[Solve]):
        self._solves = list(solves)

    @property
    def solves(self) -> tuple[Solve, ...]:
        return tuple(self._solves)

    def add(self, solve: Solve) -> None:
        self._solves.append(solve)

    def id_of(self, solve: Solve) -> int:
        return self._solves.index(solve)
