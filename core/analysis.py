"""由一串解題紀錄算出圖表要的資料：折線上的點、分布的長條，以及摘要。"""
from __future__ import annotations

import math
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from core.solve import Solve
from core.stages import split_stages


@dataclass(frozen=True)
class Point:
    number: int            # 第幾次解題，從 1 開始
    value: float


@dataclass(frozen=True)
class Bar:
    start: float           # 這個區間從多少開始
    count: int


@dataclass(frozen=True)
class Summary:
    count: int
    latest: float
    best: Point
    average: float


def points_of(values: Iterable[float | None]) -> tuple[Point, ...]:
    """每次解題一個值；算不出來的（None）沒有點，但仍佔一個次序。"""
    return tuple(Point(number, value) for number, value in enumerate(values, start=1) if value is not None)


def summarize_points(points: Sequence[Point], highest_is_best: bool = False) -> Summary:
    """至少要有一個點。最佳相同時取較早的。"""
    values = [point.value for point in points]
    best = max(values) if highest_is_best else min(values)
    return Summary(len(points), values[-1], points[values.index(best)], math.fsum(values) / len(values))


def distribution(values: Iterable[float], width: float) -> tuple[Bar, ...]:
    """每 width 一個區間，數出各有幾次。沒有紀錄的區間不列出。"""
    # 先取到畫面顯示的位數，15.999 顯示成 16.00，就該算在 16
    counts = Counter(math.floor(round(value, 2) / width) for value in values)
    return tuple(Bar(index * width, counts[index]) for index in sorted(counts))


def four_stages(solve: Solve) -> dict[str, float]:
    """十字、F2L、OLL、PLL 各花幾秒，F2L 是四組相加。無法拆解時是空的。"""
    totals: dict[str, float] = {}
    for stage in split_stages(solve):
        name = stage.name.split()[0]               # 「F2L 1」到「F2L 4」都算 F2L
        totals[name] = totals.get(name, 0.0) + stage.seconds
    return totals


def paused_seconds(solve: Solve) -> float:
    return math.fsum(pause.seconds for pause in solve.pauses)
