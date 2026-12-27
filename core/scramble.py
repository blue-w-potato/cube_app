"""產生打亂步驟，並一步一步引導使用者轉完。"""
from __future__ import annotations

from dataclasses import dataclass, replace
from itertools import takewhile
from random import Random

from core.cube import FACE_NORMALS, parse_turn

SCRAMBLE_LENGTH = 20
_SUFFIXES = {1: "", 2: "2", 3: "'"}       # 順時針轉幾個 90 度；3 個等於逆時針 1 個


def make_scramble(random: Random) -> tuple[str, ...]:
    steps: list[str] = []
    while len(steps) < SCRAMBLE_LENGTH:
        face = random.choice(list(FACE_NORMALS))
        # 同一軸的轉動可以互換順序，所以最後這一串裡轉過的面，再轉一次等於白轉
        same_axis = takewhile(lambda step: _axis(step[0]) == _axis(face), reversed(steps))
        if face not in {step[0] for step in same_axis}:
            steps.append(face + random.choice(list(_SUFFIXES.values())))
    return tuple(steps)


@dataclass(frozen=True)
class _Todo:
    face: str
    quarters: int              # 還要順時針轉幾個 90 度
    step: int | None           # 屬於打亂的第幾步；None 表示是在修正轉錯的部分


class ScrambleGuide:
    """記住「還要轉什麼」。

    轉任何一步，都等於清單最前面多了一個「把它轉回來」；再把同一面的合併、抵銷的刪掉。
    轉對時剛好和原本的那一步抵銷，轉錯時留下來的就是修正方法，因此不必分辨各種錯法。
    """

    def __init__(self, steps: tuple[str, ...]):
        self.steps = steps
        self._todos = [_Todo(step[0], _quarters(step), index) for index, step in enumerate(steps)]

    @property
    def is_finished(self) -> bool:
        return not self._todos

    @property
    def next_turn(self) -> str | None:
        return self._todos[0].face + _SUFFIXES[self._todos[0].quarters] if self._todos else None

    @property
    def is_correction(self) -> bool:
        return bool(self._todos) and self._todos[0].step is None

    @property
    def has_corrections(self) -> bool:
        """還有轉錯的部分沒轉回來；不一定是下一步。"""
        return any(todo.step is None for todo in self._todos)

    @property
    def done(self) -> tuple[bool, ...]:
        remaining = {todo.step for todo in self._todos}
        return tuple(index not in remaining for index in range(len(self.steps)))

    def turn(self, notation: str) -> None:
        undo = _Todo(notation[0], -_quarters(notation) % 4, None)
        axis = _axis(undo.face)
        same_axis = list(takewhile(lambda todo: _axis(todo.face) == axis, self._todos))
        self._todos = _merge([undo, *same_axis]) + self._todos[len(same_axis):]


def _merge(todos: list[_Todo]) -> list[_Todo]:
    """合併同一軸上的轉動。這些轉動互不影響，所以同一面的可以直接相加。"""
    merged: dict[str, _Todo] = {}
    for todo in todos:
        if previous := merged.get(todo.face):
            todo = replace(todo, quarters=(previous.quarters + todo.quarters) % 4)
        merged[todo.face] = todo
    # 屬於打亂步驟的排前面，讓使用者先看到原本該做的事
    return sorted((todo for todo in merged.values() if todo.quarters), key=lambda todo: todo.step is None)


def _quarters(notation: str) -> int:
    return -parse_turn(notation).quarter_turns * _outward(notation[0]) % 4


def _outward(face: str) -> int:
    """面朝正軸是 1，朝負軸是 -1；用來把繞軸旋轉換回「從外面看的順時針」。"""
    return sum(FACE_NORMALS[face])


def _axis(face: str) -> int:
    return parse_turn(face).axis
