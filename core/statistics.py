"""由一串解題紀錄算出平均與最快。"""
from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from core.solve import Solve

AVERAGE_SIZES = (5, 12, 50, 100)
_TRIMMED_SHARE = 0.05      # 最快與最慢各去掉多少比例


@dataclass(frozen=True)
class Average:
    """AO N：連續 N 筆去掉兩端後的平均。筆數不足時沒有數字。"""
    size: int
    current: float | None
    best: float | None


@dataclass(frozen=True)
class Statistics:
    count: int
    best: Solve | None
    mean: float | None
    tps: float | None
    averages: tuple[Average, ...]


def summarize(solves: Sequence[Solve]) -> Statistics:
    """solves 要由舊到新。"""
    times = [solve.seconds for solve in solves]
    return Statistics(
        count=len(solves),
        best=min(solves, key=lambda solve: solve.seconds, default=None),      # 相同時 min 會選較早的
        mean=_mean(times),
        tps=_mean([solve.tps for solve in solves if solve.tps is not None]),
        averages=tuple(_average(times, size) for size in AVERAGE_SIZES),
    )


def _average(times: list[float], size: int) -> Average:
    windows = [times[start:start + size] for start in range(len(times) - size + 1)]
    values = [_trimmed_mean(window) for window in windows]
    return Average(size, values[-1] if values else None, min(values, default=None))


def _trimmed_mean(times: list[float]) -> float:
    dropped = math.ceil(len(times) * _TRIMMED_SHARE)
    return _mean(sorted(times)[dropped:-dropped])


def _mean(values: list[float]) -> float | None:
    return math.fsum(values) / len(values) if values else None
