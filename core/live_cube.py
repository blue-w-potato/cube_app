"""即時方塊現在的狀況：樣子、方向、連線與電量。實作 CubeListener。"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace
from threading import Lock

from core.alignment import Alignment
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
    orientation: Orientation | None = None      # None 表示沒有連線，或方塊還沒回報
    front: float | None = None            # 使用者在哪一邊；None 表示還沒對齊過
    is_aligning: bool = False             # 正在請使用者把方塊放平
    alignments: int = 0                   # 放平對齊過幾次


class LiveCube:
    def __init__(self) -> None:
        self._lock = Lock()               # 藍牙與畫面在不同執行緒，兩邊都可能更新
        self._state = LiveState()
        self._alignment = Alignment()

    @property
    def state(self) -> LiveState:
        return self._state

    def ask_to_align(self) -> None:
        """請使用者把方塊放平。還沒連上時先記著，收到方向後才開始問。"""
        with self._lock:
            self._alignment.ask()
            self._show_alignment(self._state.orientation)

    def skip_alignment(self) -> None:
        with self._lock:
            self._alignment.skip()
            self._show_alignment(self._state.orientation)

    def align_to(self, orientations: Iterable[Orientation]) -> None:
        """用剛解完的那次修正正面。"""
        with self._lock:
            self._alignment.learn_from(orientations)
            self._show_alignment(self._state.orientation)

    def _show_alignment(self, orientation: Orientation | None) -> None:
        """更新和方向有關的部分；呼叫前已取得鎖。"""
        alignment = self._alignment
        self._state = replace(
            self._state, orientation=orientation, front=alignment.front, alignments=alignment.count,
            is_aligning=alignment.is_wanted and orientation is not None)

    # ── CubeListener ──

    def on_connection(self, connection: Connection, message: str) -> None:
        with self._lock:
            self._state = replace(self._state, connection=connection, message=message)
            if connection is not Connection.CONNECTED:
                if self._alignment.is_wanted:
                    self._alignment.ask()             # 重新連上後，提示會再跳一次，從頭計時
                self._show_alignment(None)

    def on_orientation(self, orientation: Orientation) -> None:
        with self._lock:
            self._alignment.follow(orientation)
            self._show_alignment(orientation)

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
