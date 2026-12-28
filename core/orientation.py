"""方塊在某一刻的方向（拿法），由陀螺儀量到。"""
from __future__ import annotations

from typing import NamedTuple


class Orientation(NamedTuple):
    """每筆紀錄有數百個，所以用建立較快的 NamedTuple。w、x、y、z 是長度為 1 的四元數，描述中心塊的方向。

    seconds：來源通知時和 on_turn 同一條時間軸；存進 Solve 後從第一次轉動起算，轉動之前是負數。
    """
    seconds: float
    w: float
    x: float
    y: float
    z: float
