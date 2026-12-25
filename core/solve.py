"""一次解題的資料，以及能直接由它算出的數字。"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime

PAUSE_SECONDS = 0.8        # 相鄰兩步間隔達到這個秒數，就算一次停頓
_FLOAT_TOLERANCE = 1e-9    # 避免 0.8 被存成 0.7999999999 而漏算


@dataclass(frozen=True)
class TimedMove:
    notation: str
    seconds: float         # 距離第一步多久


@dataclass(frozen=True)
class Pause:
    before_turn: int       # 停頓前已經轉完幾步
    start_seconds: float
    end_seconds: float

    @property
    def seconds(self) -> float:
        return self.end_seconds - self.start_seconds


@dataclass(frozen=True)
class Solve:
    solved_at: datetime | None
    scramble: str          # 開始解之前的 54 字元狀態
    moves: tuple[TimedMove, ...]

    def __post_init__(self) -> None:
        if not self.moves or self.moves[0].seconds != 0:
            raise ValueError("至少要有一步，且第一步的時間必須是 0")
        if not all(math.isfinite(gap.seconds) and gap.seconds >= 0 for gap in self._gaps()):
            raise ValueError("步驟的時間必須由小到大")

    @property
    def seconds(self) -> float:
        return self.moves[-1].seconds

    @property
    def tps(self) -> float | None:
        """每秒幾步。只有一步時沒有經過時間，算不出來。"""
        return len(self.moves) / self.seconds if self.seconds else None

    @property
    def pauses(self) -> tuple[Pause, ...]:
        """每次停頓。由步驟時間計算而不存檔，門檻改變時舊紀錄才會一致。"""
        return tuple(gap for gap in self._gaps() if gap.seconds >= PAUSE_SECONDS - _FLOAT_TOLERANCE)

    def _gaps(self) -> list[Pause]:
        """所有相鄰兩步的間隔，還沒篩選是否夠長到算停頓。"""
        return [Pause(turn_count, earlier.seconds, later.seconds)
                for turn_count, (earlier, later) in enumerate(zip(self.moves, self.moves[1:]), start=1)]
