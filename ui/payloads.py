"""把核心的資料轉成畫面要的格式，重播與即時連線共用。

步法在這裡翻譯成「哪個軸、哪幾層、轉幾個 90 度」，
所以方塊規則只存在 core，畫面不必再寫一份。
"""
from __future__ import annotations

from core.cube import Cube, parse_turn


def stickers_payload(facelets: str) -> list[dict]:
    return [
        {"position": list(position), "normal": list(normal), "color": color}
        for position, normal, color in Cube(facelets).stickers()
    ]


def turn_payload(notation: str) -> dict:
    turn = parse_turn(notation)
    return {
        "notation": notation,
        "axis": turn.axis,
        "layers": list(turn.layers),
        "quarterTurns": turn.quarter_turns,
    }
