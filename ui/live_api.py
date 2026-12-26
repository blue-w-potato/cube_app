"""提供即時連線的資料與操作給 JavaScript。"""
from __future__ import annotations

from core.cube import SOLVED_FACELETS
from core.cube_source import CubeListener, CubeSource
from core.live_cube import LiveCube
from ui.payloads import stickers_payload, turn_payload


class LiveApi:
    def __init__(self, cube: LiveCube, source: CubeSource, listener: CubeListener):
        """listener：所有想知道方塊消息的對象，cube 也要包含在內。"""
        self._cube = cube
        self._source = source
        self._listener = listener

    def connect(self) -> None:
        self._source.start(self._listener)

    def disconnect(self) -> None:
        self._source.stop()

    def resynchronize(self) -> None:
        self._source.request_state()

    def mark_solved(self) -> None:
        """使用者確認手上的方塊是還原的，以此為準。"""
        self._listener.on_state(SOLVED_FACELETS)

    def get_update(self, known_version: int, known_turns: int) -> dict:
        """只回傳頁面還沒有的部分。start 不是 None 時，頁面要丟掉舊的，從這個樣子重新開始。"""
        state = self._cube.state
        is_new = state.version != known_version
        return {
            "connection": state.connection.value,
            "message": state.message,
            "battery": state.battery,
            "version": state.version,
            "start": stickers_payload(state.start_facelets) if is_new else None,
            "turns": [turn_payload(turn) for turn in state.turns[0 if is_new else known_turns:]],
        }
