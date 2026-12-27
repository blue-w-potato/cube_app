"""把方塊回報的 90 度轉動合併成「步」。

方塊把 R2 回報成兩次 R，和分開轉兩次 R 一模一樣，只能由兩次的間隔推測。這是唯一判斷半轉的地方。
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from core.cube import Turn, parse_turn

HALF_TURN_SECONDS = 0.18     # 同一面同方向的兩次轉動，間隔短於這個秒數就算一次 180 度
FLOAT_TOLERANCE = 1e-9       # 避免 0.18 被存成 0.1799999999 而誤判


@dataclass(frozen=True)
class TimedMove:
    """方塊回報的一次轉動。"""
    notation: str
    seconds: float           # 距離第一次轉動多久


@dataclass(frozen=True)
class Step:
    """使用者心裡的一個動作：一次轉動，或兩次轉動合成的 180 度。"""
    notation: str
    turns: tuple[TimedMove, ...]
    first_turn: int          # 第一次轉動是整次解題的第幾次，由 1 起算

    @property
    def seconds(self) -> float:
        """轉完的時刻。"""
        return self.turns[-1].seconds


def group_steps(moves: Sequence[TimedMove]) -> tuple[Step, ...]:
    """每次轉動找後面第一個能合併的，找不到就自己是一步；依轉完的先後排列。"""
    turns = [parse_turn(move.notation) for move in moves]
    steps, second_halves = [], set()
    for index, move in enumerate(moves):
        if index in second_halves:
            continue
        other = _other_half(index, moves, turns)
        if other is None:
            steps.append((index, Step(move.notation, (move,), index + 1)))
        else:
            second_halves.add(other)
            steps.append((other, Step(f"{move.notation[0]}2", (move, moves[other]), index + 1)))
    return tuple(step for _, step in sorted(steps, key=lambda item: item[0]))


def _other_half(index: int, moves: Sequence[TimedMove], turns: list[Turn]) -> int | None:
    turn = turns[index]
    if abs(turn.quarter_turns) != 1:
        return None                                      # 檔案裡已經是 F2，不再合併
    for later in range(index + 1, len(moves)):
        if _are_opposite(turn, turns[later]):
            continue                                     # 對面互不影響，M2 就會這樣交錯
        gap = moves[later].seconds - moves[index].seconds
        return later if turns[later] == turn and gap < HALF_TURN_SECONDS - FLOAT_TOLERANCE else None
    return None


def _are_opposite(one: Turn, other: Turn) -> bool:
    return one.axis == other.axis and one.layers != other.layers
