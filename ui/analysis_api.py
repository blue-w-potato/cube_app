"""提供分析頁兩個選單的內容，以及每種組合要畫的資料。

要增加資料，只要在 _TOPIC_ROWS 加一項；網頁依清單產生選單，不必修改。
"""
from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from functools import cache

from core.analysis import Point, distribution, four_stages, paused_seconds, points_of, summarize_points, trend_of
from core.history import SolveHistory
from core.solve import Solve
from core.statistics import rolling_averages

Values = list[float | None]

_TREND_NEEDS = 12        # 點太少時，回歸線不可信

_four_stages = cache(four_stages)      # 拆解比較花時間，而紀錄不會改變，算一次就好


@dataclass(frozen=True)
class _Topic:
    title: str
    values: Callable[[Sequence[Solve]], Values]       # 每次解題一個值，算不出來的是 None
    bar_width: float                                  # 分布圖每一條涵蓋多少
    unit: str = "秒"
    needed: int = 1                                   # 至少要幾次才算得出來
    decimals: int = 2
    highest_is_best: bool = False
    is_average: bool = False                          # 本身就是平均，再平均或算回歸線容易誤解
    changes: tuple[str, str] = ("快", "慢")           # 數值變小、變大時怎麼說


def _each(measure: Callable[[Solve], float | None]) -> Callable[[Sequence[Solve]], Values]:
    return lambda solves: [measure(solve) for solve in solves]


def _average(size: int) -> _Topic:
    return _Topic(f"AO{size}", lambda solves: rolling_averages([s.seconds for s in solves], size),
                  bar_width=1, needed=size, is_average=True)


def _stage(name: str) -> _Topic:
    return _Topic(name, _each(lambda solve: _four_stages(solve).get(name)), bar_width=0.5)


# 選單由左至右、由上至下，就是下面的順序；一個 dict 是一列
_KIND_ROWS = ({"trend": "成績趨勢", "distribution": "成績分布"},)
_TOPIC_ROWS = (
    {
        "steps": _Topic("步數", _each(lambda solve: len(solve.steps)), bar_width=5, unit="步", decimals=0,
                        changes=("少", "多")),
        "single": _Topic("單次成績", _each(lambda solve: solve.seconds), bar_width=1),
        "ao5": _average(5),
        "ao12": _average(12),
        "ao50": _average(50),
    },
    {
        "tps": _Topic("TPS", _each(lambda solve: solve.tps), bar_width=0.5, unit="步／秒", highest_is_best=True,
                      changes=("低", "高")),
        "paused": _Topic("停頓時間", _each(paused_seconds), bar_width=0.5),
        "cross": _stage("十字"),
        "f2l": _stage("F2L"),
        "oll": _stage("OLL"),
        "pll": _stage("PLL"),
    },
)
_TOPICS = {key: topic for row in _TOPIC_ROWS for key, topic in row.items()}
_START = {"kind": "trend", "topic": "single"}


class AnalysisApi:
    def __init__(self, history: SolveHistory):
        self._history = history

    def get_menus(self) -> dict:
        """每個選單是好幾列，每列是好幾個選項。"""
        topic_titles = [{key: topic.title for key, topic in row.items()} for row in _TOPIC_ROWS]
        return {"kind": _as_rows(_KIND_ROWS), "topic": _as_rows(topic_titles)}

    def get_start(self) -> dict:
        """第一次打開時選的項目。"""
        choices = {choice["key"]: choice for menu in self.get_menus().values() for row in menu for choice in row}
        return {name: choices[key] for name, key in _START.items()}

    def get_chart(self, kind: str, topic_key: str, recent: int | None) -> dict:
        """recent：只顯示最近幾次；None 表示全部。沒有東西可畫時，message 說明原因。"""
        topic, solves = _TOPICS[topic_key], self._history.solves
        first_shown = len(solves) - recent + 1 if recent else 1
        # 先用完整紀錄計算再挑要顯示的，AO 才不會因為範圍而改變
        points = [point for point in points_of(topic.values(solves)) if point.number >= first_shown]
        is_trend = kind == "trend"
        bars = () if is_trend else distribution([point.value for point in points], topic.bar_width)
        is_short = len(solves) < topic.needed
        return {
            "unit": topic.unit,
            "decimals": topic.decimals,
            "points": [asdict(point) for point in points] if is_trend else [],
            "bars": [asdict(bar) for bar in bars],
            "barWidth": topic.bar_width,
            "summary": _summary(topic, points) if points else None,
            "trend": _trend(topic, points) if is_trend and points and not topic.is_average else None,
            "message": "" if points else _explain(topic, len(solves)),
            "progress": {"have": len(solves), "needed": topic.needed} if is_short else None,
        }


def _as_rows(rows: Sequence[dict[str, str]]) -> list[list[dict]]:
    return [[{"key": key, "title": title} for key, title in row.items()] for row in rows]


def _summary(topic: _Topic, points: Sequence[Point]) -> dict:
    summary = asdict(summarize_points(points, topic.highest_is_best))
    return summary | {"average": None} if topic.is_average else summary


def _trend(topic: _Topic, points: Sequence[Point]) -> dict:
    """回歸線，以及由它得到的兩個數字。點太少時沒有線，只說明還差幾次。"""
    if len(points) < _TREND_NEEDS:
        missing = _TREND_NEEDS - len(points)
        reason = {"text": "—", "note": f"至少要 {_TREND_NEEDS} 次，目前 {len(points)} 次，還差 {missing} 次"}
        return {"line": None, "improvement": reason, "stability": reason}
    trend = trend_of(points)
    change = round(trend.slope * 10, 2)
    is_clear = trend.is_clear and change != 0
    smaller, larger = topic.changes
    return {
        "line": {"start": asdict(trend.start), "end": asdict(trend.end), "spread": trend.spread, "isClear": is_clear},
        "improvement": {
            "text": f"每 10 次{smaller if change < 0 else larger} {abs(change):.2f} {topic.unit}",
            "note": "看線的斜度",
        } if is_clear else {"text": "看不出明顯變化", "note": "斜度太小，可能只是運氣"},
        "stability": {"text": f"通常差 ±{trend.spread:.2f} {topic.unit}", "note": "看點離線多遠，越小越穩"},
    }


def _explain(topic: _Topic, count: int) -> str:
    if count < topic.needed:
        return f"{topic.title} 需要至少 {topic.needed} 次紀錄，目前 {count} 次，還差 {topic.needed - count} 次"
    return f"這個範圍內沒有可以計算 {topic.title} 的紀錄"
