"""把方塊的消息轉給多個對象。它自己也是 CubeListener，所以來源不必知道有幾個人在聽。"""
from __future__ import annotations

from threading import Lock

from core.cube_source import Connection, CubeListener
from core.orientation import Orientation


class ListenerGroup:
    def __init__(self, *listeners: CubeListener):
        self._listeners = listeners
        self._lock = Lock()        # 藍牙與畫面可能同時通知；鎖住才能讓每個對象收到的順序相同

    def on_connection(self, connection: Connection, message: str) -> None:
        with self._lock:
            for listener in self._listeners:
                listener.on_connection(connection, message)

    def on_state(self, facelets: str) -> None:
        with self._lock:
            for listener in self._listeners:
                listener.on_state(facelets)

    def on_turn(self, notation: str, seconds: float) -> None:
        with self._lock:
            for listener in self._listeners:
                listener.on_turn(notation, seconds)

    def on_orientation(self, orientation: Orientation) -> None:
        with self._lock:
            for listener in self._listeners:
                listener.on_orientation(orientation)

    def on_battery(self, percent: int) -> None:
        with self._lock:
            for listener in self._listeners:
                listener.on_battery(percent)
