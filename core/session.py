"""一次又一次的解題流程：打亂 → 就緒 → 計時 → 完成。實作 CubeListener。"""
from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from enum import Enum
from itertools import accumulate
from random import Random
from threading import Lock

from core.cube import Cube, parse_turn
from core.cube_source import Connection
from core.orientation import Orientation
from core.scramble import ScrambleGuide, make_scramble
from core.solve import Solve, TimedMove

_LEAD_SECONDS = 1.0        # 第一次轉動之前，方向保留多久

# 換掉打亂公式時，告訴使用者原因
_NOW_SOLVED = "方塊已還原，換了一組新的打亂"
_NOW_CURRENT = "已改成方塊現在的樣子，換了一組新的打亂"


class Phase(Enum):
    WAITING = "waiting"            # 還不知道方塊長怎樣
    SCRAMBLING = "scrambling"
    READY = "ready"                # 打亂完成，轉第一步就開始計時
    SOLVING = "solving"


@dataclass(frozen=True)
class Progress:
    """某一刻的進度，給畫面顯示。"""
    phase: Phase
    steps: tuple[str, ...]
    done: tuple[bool, ...]         # 每個打亂步驟是否完成
    next_turn: str | None
    is_correction: bool            # next_turn 是在修正轉錯的部分
    started_at: float | None       # 計時的起點，與 time.perf_counter() 同一個時鐘
    notice: str
    last_solve: Solve | None


class SolveSession:
    def __init__(self, record: Callable[[Solve], None], now: Callable[[], datetime] = datetime.now,
                 clock: Callable[[], float] = time.perf_counter):
        """record：解完時交出成績；要存到哪裡由外面決定。clock：畫面上的計時器用的時鐘。"""
        self._record = record
        self._now = now
        self._clock = clock
        self._random = Random()
        self._lock = Lock()                       # 藍牙與畫面在不同執行緒
        self._cube: Cube | None = None
        self._phase = Phase.WAITING
        self._guide = ScrambleGuide(())
        self._notice = ""
        self._last_solve: Solve | None = None
        self._moves: list[TimedMove] = []
        self._orientations: list[Orientation] = []      # 秒數還是來源的時間軸，完成時才換算
        self._started_at: float | None = None     # 只給畫面計時；成績由每一步的時間算出
        self._first_turn_at = 0.0

    @property
    def progress(self) -> Progress:
        with self._lock:
            return Progress(
                self._phase, self._guide.steps, self._guide.done, self._guide.next_turn,
                self._guide.is_correction, self._started_at, self._notice, self._last_solve)

    def restart(self) -> None:
        """取消本次或換一組打亂。直接從方塊現在的樣子接著打亂，不必先還原。"""
        with self._lock:
            if self._cube:
                self._begin_scramble()

    # ── CubeListener ──

    def on_connection(self, connection: Connection, message: str) -> None:
        """短暫斷線不必處理：重連後會收到方塊的樣子，那時才知道有沒有漏掉轉動。"""
        with self._lock:
            if connection is Connection.IDLE and self._phase is Phase.SOLVING:
                self._begin_scramble("連線已停止，這次不計")

    def on_battery(self, percent: int) -> None:
        """流程用不到電量。"""

    def on_orientation(self, orientation: Orientation) -> None:
        with self._lock:
            if self._phase is Phase.READY:
                self._drop_orientations_before(orientation.seconds - _LEAD_SECONDS)    # 等多久都不會累積
            if self._phase in (Phase.READY, Phase.SOLVING):
                self._orientations.append(orientation)

    def on_state(self, facelets: str) -> None:
        with self._lock:
            if self._cube and self._cube.facelets() == facelets:
                # 和記得的相同，代表沒有漏掉轉動。只有轉錯還沒轉回來時，才以現在的樣子為準重新開始
                if self._phase is Phase.SCRAMBLING and self._guide.has_corrections:
                    self._begin_scramble(_NOW_SOLVED if self._cube.is_solved() else _NOW_CURRENT)
                return
            self._cube = Cube(facelets)
            is_interrupted = self._phase in (Phase.READY, Phase.SOLVING)
            self._begin_scramble("途中遺失了一些轉動，這次不計" if is_interrupted else "")

    def on_turn(self, notation: str, seconds: float) -> None:
        with self._lock:
            if self._phase is Phase.WAITING:
                return
            self._cube.turn(parse_turn(notation))
            if self._phase is Phase.SCRAMBLING:
                self._guide.turn(notation)
                if self._cube.is_solved() and not self._scramble_began_solved:
                    # 使用者自己還原了，不必再轉回亂的樣子
                    self._begin_scramble(_NOW_SOLVED)
                elif self._guide.is_finished:
                    self._get_ready()
                return
            if self._phase is Phase.READY:
                self._phase = Phase.SOLVING
                self._started_at, self._first_turn_at = self._clock(), seconds
                self._drop_orientations_before(seconds - _LEAD_SECONDS)
            self._add_move(notation, seconds)
            if self._cube.is_solved():
                self._finish()

    # ── 切換階段；呼叫前都已取得鎖 ──

    def _begin_scramble(self, notice: str = "") -> None:
        self._phase = Phase.SCRAMBLING
        self._guide = ScrambleGuide(make_scramble(self._random))
        self._scramble_began_solved = self._cube.is_solved()
        self._started_at = None
        self._orientations = []
        self._notice = notice

    def _get_ready(self) -> None:
        self._phase = Phase.READY
        self._notice = ""
        self._ready_at = self._now()
        self._scrambled = self._cube.facelets()
        self._moves = []

    def _add_move(self, notation: str, seconds: float) -> None:
        # 改用電腦時鐘算間隔時，時間可能略為倒退；紀錄裡的時間必須由小到大
        earliest = self._moves[-1].seconds if self._moves else 0.0
        self._moves.append(TimedMove(notation, max(seconds - self._first_turn_at, earliest)))

    def _drop_orientations_before(self, earliest: float) -> None:
        self._orientations = [orientation for orientation in self._orientations if orientation.seconds >= earliest]

    def _timed_orientations(self) -> tuple[Orientation, ...]:
        """秒數改從第一次轉動起算；換算的時間可能倒退，比前一筆早時改用前一筆的。"""
        seconds = accumulate((orientation.seconds for orientation in self._orientations), max)
        return tuple(replace(orientation, seconds=at - self._first_turn_at)
                     for orientation, at in zip(self._orientations, seconds))

    def _finish(self) -> None:
        solve = Solve(self._ready_at, self._scrambled, tuple(self._moves), self._timed_orientations())
        self._last_solve = solve
        try:
            self._record(solve)
            notice = ""
        except OSError as error:
            notice = f"存檔失敗，這筆在關閉程式後會消失：{error}"
        self._begin_scramble(notice)
