"""提供即時連線的資料與操作給 JavaScript。"""
from __future__ import annotations

from core.cube import SOLVED_FACELETS
from core.cube_source import CubeListener, CubeSource
from core.live_cube import LiveCube, LiveState
from ui.payloads import stickers_payload, turn_payload
from ui.view_rotation import view_rotation


class LiveApi:
    def __init__(self, cube: LiveCube, source: CubeSource, listener: CubeListener):
        """listener：所有想知道方塊消息的對象，cube 也要包含在內。"""
        self._cube = cube
        self._source = source
        self._listener = listener

    def connect(self) -> None:
        self._cube.ask_to_align()
        self._source.start(self._listener)

    def disconnect(self) -> None:
        self._source.stop()

    def resynchronize(self) -> None:
        self._source.request_state()

    def mark_solved(self) -> None:
        """使用者確認手上的方塊是還原的，以此為準。"""
        self._listener.on_state(SOLVED_FACELETS)

    def align(self) -> None:
        """再請使用者把方塊放平一次。"""
        self._cube.ask_to_align()

    def skip_alignment(self) -> None:
        self._cube.skip_alignment()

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
            "rotation": _rotation(state),
            "alignment": {
                "isAsking": state.is_aligning,
                "canAsk": state.orientation is not None,
                "count": state.alignments,
            },
        }


def _rotation(state: LiveState) -> list[float] | None:
    """整顆方塊在畫面上的旋轉。還沒對齊，或方塊沒有回報方向時是 None。"""
    if state.orientation is None or state.front is None:
        return None
    return view_rotation(state.orientation, state.front)
