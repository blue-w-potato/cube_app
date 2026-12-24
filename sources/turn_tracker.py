"""由轉動封包判斷有哪些新的轉動，以及各發生在什麼時候。

藍牙封包可能遺失，但每包都附上轉動計數與最近 5 步，所以少量遺失可以補回來。
"""
from __future__ import annotations

from sources.moyu_protocol import TurnPacket

_MAX_CLOCK_DRIFT_SECONDS = 2.0      # 方塊閒置太久時，它回報的間隔會失準


class TurnTracker:
    def __init__(self) -> None:
        self._turn_count: int | None = None       # None 表示不知道方塊轉到第幾步
        self._last_turn_at: float | None = None   # 最後一步的時間，以電腦時鐘表示
        self._delay = 0.0                         # 封包通常比轉動晚多久到達

    @property
    def is_synchronized(self) -> bool:
        return self._turn_count is not None

    def synchronize(self, turn_count: int) -> None:
        """已從方塊得知完整樣子與計數，從這裡開始往下算。"""
        self._turn_count = turn_count

    def accept(self, packet: TurnPacket, arrived_at: float) -> list[tuple[str, float]]:
        """回傳新的（步法、時間），由舊到新。遺失太多時不猜測，改為未同步。"""
        if self._turn_count is None:
            return []
        new_count = (packet.turn_count - self._turn_count) % 256
        if new_count > len(packet.recent):
            self._turn_count = None
            return []
        self._turn_count = packet.turn_count
        new_turns = packet.recent[len(packet.recent) - new_count:]
        return self._add_times(new_turns, arrived_at) if new_turns else []

    def _add_times(self, turns: tuple[tuple[str, float], ...], arrived_at: float) -> list[tuple[str, float]]:
        """用方塊自己量的間隔往上累加，因為封包到達的時間會忽快忽慢。"""
        duration = sum(gap for _, gap in turns)
        if self._last_turn_at is None:
            time = arrived_at - duration
        else:
            time = self._last_turn_at
            drift = arrived_at - (time + duration + self._delay)
            if abs(drift) > _MAX_CLOCK_DRIFT_SECONDS:
                time += drift

        timed = []
        for notation, gap in turns:
            time += gap
            timed.append((notation, time))
        self._last_turn_at = time
        self._delay = arrived_at - time
        return timed
