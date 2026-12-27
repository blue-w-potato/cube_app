"""即時方塊現在的狀況：樣子、連線與電量。實作 CubeListener。"""
from __future__ import annotations

from dataclasses import dataclass, replace
from threading import Lock

from core.cube_source import Connection
from core.orientation import Orientation


@dataclass(frozen=True)
class LiveState:
    """某一刻的狀況。內容不可變，所以讀取的人不會看到改到一半的資料。"""
    connection: Connection = Connection.IDLE
    message: str = ""
    battery: int | None = None
    version: int = 0                      # 每次換新的起始樣子就加 1
    start_facelets: str | None = None     # None 表示還不知道方塊長怎樣
    turns: tuple[str, ...] = ()           # 從起始樣子開始轉了哪些


class LiveCube:
    def __init__(self) -> None:
        self._lock = Lock()               # 藍牙與畫面在不同執行緒，兩邊都可能更新
        self._state = LiveState()

    @property
    def state(self) -> LiveState:
        return self._state

    def on_connection(self, connection: Connection, message: str) -> None:
        with self._lock:
            self._state = replace(self._state, connection=connection, message=message)

    def on_orientation(self, orientation: Orientation) -> None:
        """畫面還沒有用到方向。"""

    def on_battery(self, percent: int) -> None:
        with self._lock:
            self._state = replace(self._state, battery=percent)

    def on_state(self, facelets: str) -> None:
        with self._lock:
            self._state = replace(
                self._state, version=self._state.version + 1, start_facelets=facelets, turns=())

    def on_turn(self, notation: str, seconds: float) -> None:
        with self._lock:
            if self._state.start_facelets is not None:
                self._state = replace(self._state, turns=(*self._state.turns, notation))
