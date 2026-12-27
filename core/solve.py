"""一次解題的資料，以及能直接由它算出的數字。"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime

from core.orientation import Orientation
from core.steps import FLOAT_TOLERANCE, Step, TimedMove, group_steps

PAUSE_SECONDS = 0.8        # 相鄰兩次轉動間隔達到這個秒數，就算一次停頓


@dataclass(frozen=True)
class Pause:
    before_turn: int       # 停頓前已經轉了幾次
    start_seconds: float
    end_seconds: float

    @property
    def seconds(self) -> float:
        return self.end_seconds - self.start_seconds


@dataclass(frozen=True)
class Solve:
    solved_at: datetime | None
    scramble: str          # 開始解之前的 54 字元狀態
    moves: tuple[TimedMove, ...]       # 方塊回報的每一次 90 度轉動，存檔的就是它
    # 附加資料，不影響兩筆是否相同；讀檔時不讀入，因為還沒有功能使用它
    orientations: tuple[Orientation, ...] = field(default=(), compare=False)

    def __post_init__(self) -> None:
        if not self.moves or self.moves[0].seconds != 0:
            raise ValueError("至少要有一次轉動，且第一次的時間必須是 0")
        if not all(math.isfinite(gap.seconds) and gap.seconds >= 0 for gap in self._gaps()):
            raise ValueError("轉動的時間必須由小到大")

    @property
    def seconds(self) -> float:
        return self.moves[-1].seconds

    @property
    def steps(self) -> tuple[Step, ...]:
        """合併 180 度之後的每一步。由轉動計算而不存檔，門檻改變時舊紀錄才會一致。"""
        return group_steps(self.moves)

    @property
    def tps(self) -> float | None:
        """每秒幾步。總秒數是 0 時算不出來。"""
        return len(self.steps) / self.seconds if self.seconds else None

    @property
    def pauses(self) -> tuple[Pause, ...]:
        """每次停頓。由轉動的時間計算而不存檔，門檻改變時舊紀錄才會一致。"""
        return tuple(gap for gap in self._gaps() if gap.seconds >= PAUSE_SECONDS - FLOAT_TOLERANCE)

    def _gaps(self) -> list[Pause]:
        """所有相鄰兩次轉動的間隔，還沒篩選是否夠長到算停頓。"""
        return [Pause(turn_count, earlier.seconds, later.seconds)
                for turn_count, (earlier, later) in enumerate(zip(self.moves, self.moves[1:]), start=1)]
