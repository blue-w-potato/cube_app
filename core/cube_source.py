"""約定：即時的方塊來源要提供什麼、會通知什麼。

核心只認識這份約定，不知道資料來自藍牙；換一種來源時，其他程式都不必改。
"""
from __future__ import annotations

from enum import Enum
from typing import Protocol

from core.orientation import Orientation


class Connection(Enum):
    IDLE = "idle"                      # 沒有在連線，也不會自動重試
    SEARCHING = "searching"
    CONNECTING = "connecting"
    CONNECTED = "connected"
    DISCONNECTED = "disconnected"      # 沒連上，稍後會自動重試


class CubeListener(Protocol):
    """想收到方塊消息的人要實作這些方法。呼叫可能來自其他執行緒。"""

    def on_connection(self, connection: Connection, message: str) -> None:
        """message 是給使用者看的說明，沒有要說的就是空字串。"""

    def on_state(self, facelets: str) -> None:
        """方塊目前的完整樣子。收到後，之前累積的轉動都不再重要。"""

    def on_turn(self, notation: str, seconds: float) -> None:
        """seconds：轉動發生的時刻。只保證兩步相減是正確的間隔，不對應任何時鐘。"""

    def on_orientation(self, orientation: Orientation) -> None:
        """方塊目前的方向，每秒約 20 次。沒有陀螺儀的方塊不會通知。"""

    def on_battery(self, percent: int) -> None: ...


class CubeSource(Protocol):
    def start(self, listener: CubeListener) -> None:
        """開始提供資料，立刻返回。已經開始時不做事。"""

    def stop(self) -> None:
        """停止並等到結束，由 on_connection 通知 IDLE。之後可以再次開始。"""

    def request_state(self) -> None:
        """請方塊回報目前的樣子，結果由 on_state 通知。"""
