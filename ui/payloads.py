"""把核心的資料轉成畫面要的格式，重播與即時連線共用。

步法在這裡翻譯成「哪個軸、哪幾層、轉幾個 90 度」，
所以方塊規則只存在 core，畫面不必再寫一份。
"""
from __future__ import annotations

from core.cube import Cube, parse_turn

# 方塊以白色朝上回報，畫面固定黃色朝上、綠色朝前。整顆翻過來後，上下與左右的名字互換
_SHOWN_FACES = {"U": "D", "D": "U", "R": "L", "L": "R", "F": "F", "B": "B"}


def shown_notation(notation: str) -> str:
    """把方塊回報的記號換成使用者照畫面拿著時的記號。只用於顯示，存檔仍用原本的。"""
    return _SHOWN_FACES[notation[0]] + notation[1:]


def stickers_payload(facelets: str) -> list[dict]:
    return [
        {"position": list(position), "normal": list(normal), "color": color}
        for position, normal, color in Cube(facelets).stickers()
    ]


def turn_payload(notation: str) -> dict:
    turn = parse_turn(notation)
    return {
        "notation": shown_notation(notation),
        "axis": turn.axis,
        "layers": list(turn.layers),
        "quarterTurns": turn.quarter_turns,
    }
