"""由轉動封包判斷有哪些新的轉動，以及各發生在什麼時候。

藍牙封包可能遺失，但每包都附上轉動計數與最近 5 步，所以少量遺失可以補回來。
"""
from __future__ import annotations

from sources.moyu_protocol import TurnPacket

# 方塊用 16 位元記錄間隔，最多 65.535 秒。更久時不知道它會回報上限還是從 0 重新計，所以兩種都要認得
_LONGEST_GAP_SECONDS = 65.0
_LONGEST_STALL_SECONDS = 30.0       # 藍牙卡住這麼久早就斷線了；多出更多，就是方塊的間隔失準


class TurnTracker:
    def __init__(self) -> None:
        self._turn_count: int | None = None       # None 表示不知道方塊轉到第幾步
        self._last_turn_at: float | None = None   # 最後一步的時間，由第一包到達的時刻往下累加
        self._last_arrived_at = 0.0               # 上一個有新轉動的封包到達電腦的時刻
        self._last_count: int | None = None       # 最後一步是第幾步
        self._is_continuous = True                # 下一步是不是緊接著最後一步

    @property
    def is_synchronized(self) -> bool:
        return self._turn_count is not None

    def synchronize(self, turn_count: int) -> None:
        """已從方塊得知完整樣子與計數，從這裡開始往下算。"""
        self._turn_count = turn_count
        self._is_continuous = turn_count == self._last_count

    def forget(self) -> None:
        """重新連線時呼叫：不確定方塊轉到第幾步，但保留最後一步的時間，重連前後的間隔才接得上。"""
        self._turn_count = None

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

    def to_turn_time(self, arrived_at: float) -> float:
        """把到達時刻換算到轉動的時間軸：扣掉最後一步到達時比累加時間晚了多少。還沒有轉動時不調整。"""
        if self._last_turn_at is None:
            return arrived_at
        return arrived_at - (self._last_arrived_at - self._last_turn_at)

    def _add_times(self, turns: tuple[tuple[str, float], ...], arrived_at: float) -> list[tuple[str, float]]:
        """用方塊自己量的間隔往上累加，因為封包到達的時間會忽快忽慢。"""
        duration = sum(gap for _, gap in turns)
        if self._last_turn_at is None:
            time = arrived_at - duration
        else:
            time = self._last_turn_at
            missing = arrived_at - self._last_arrived_at - duration      # 電腦等的時間比方塊說的多出多少
            if missing > _LONGEST_STALL_SECONDS or not self._is_gap_reliable(turns):
                time += missing

        timed = []
        for notation, gap in turns:
            time += gap
            timed.append((notation, time))
        self._last_turn_at = time
        self._last_arrived_at = arrived_at
        self._last_count, self._is_continuous = self._turn_count, True
        return timed

    def _is_gap_reliable(self, turns: tuple[tuple[str, float], ...]) -> bool:
        """中間漏掉幾步時，方塊回報的是和漏掉那一步的間隔，不能接在最後一步後面。"""
        return self._is_continuous and max(gap for _, gap in turns) < _LONGEST_GAP_SECONDS
