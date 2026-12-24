"""方塊模型：知道怎麼轉、怎樣算還原。

做法：不替角塊、邊塊寫特例，只記 54 張貼紙的「位置」與「朝向」。
轉動就是把某幾層的貼紙一起繞軸旋轉，因此一套公式適用所有轉法。

座標：x 向右（R）、y 向上（U）、z 向前（F），每個值都是 -1、0、1。
"""
from __future__ import annotations

from dataclasses import dataclass

Vector = tuple[int, int, int]

FACE_NORMALS: dict[str, Vector] = {
    "U": (0, 1, 0), "R": (1, 0, 0), "F": (0, 0, 1),
    "D": (0, -1, 0), "L": (-1, 0, 0), "B": (0, 0, -1),
}
SOLVED_FACELETS = "".join(face * 9 for face in FACE_NORMALS)


@dataclass(frozen=True)
class Turn:
    """一次轉動。quarter_turns 為 +1 時，繞正軸以右手定則轉 90 度。"""
    axis: int                  # 0、1、2 分別是 x、y、z
    layers: tuple[int, ...]    # 沿著軸，哪幾層要轉
    quarter_turns: int


# 各面「順時針」對應的旋轉。順時針是從該面的外側看，所以正向的面是 -1、反向的面是 +1。
_CLOCKWISE = {
    "R": Turn(0, (1,), -1), "L": Turn(0, (-1,), 1),
    "U": Turn(1, (1,), -1), "D": Turn(1, (-1,), 1),
    "F": Turn(2, (1,), -1), "B": Turn(2, (-1,), 1),
}


def parse_turn(notation: str) -> Turn:
    """把 R、U'、F2 這類記號轉成 Turn；看不懂就丟出 ValueError。"""
    if not isinstance(notation, str) or notation[:1] not in _CLOCKWISE:
        raise ValueError(f"看不懂的步法：{notation!r}")
    clockwise = _CLOCKWISE[notation[0]]
    repeats = {"": 1, "'": -1, "2": 2}.get(notation[1:])
    if repeats is None:
        raise ValueError(f"看不懂的步法：{notation!r}")
    return Turn(clockwise.axis, clockwise.layers, clockwise.quarter_turns * repeats)


class Cube:
    def __init__(self, facelets: str = SOLVED_FACELETS):
        """facelets：54 個字母，面的順序是 U R F D L B，每面由左上讀到右下。"""
        if len(facelets) != 54 or any(facelets.count(face) != 9 for face in FACE_NORMALS):
            raise ValueError("方塊狀態必須是 54 個字母，且六種顏色各 9 個")
        self._colors = dict(zip(_FACELET_ORDER, facelets, strict=True))

    def turn(self, turn: Turn) -> None:
        self._colors = {
            _rotate_sticker(sticker, turn) if sticker[0][turn.axis] in turn.layers else sticker: color
            for sticker, color in self._colors.items()
        }

    def is_solved(self) -> bool:
        """每一面都只有一種顏色。"""
        seen = {(normal, color) for (_, normal), color in self._colors.items()}
        return len(seen) == len(FACE_NORMALS)

    def facelets(self) -> str:
        return "".join(self._colors[sticker] for sticker in _FACELET_ORDER)

    def stickers(self) -> list[tuple[Vector, Vector, str]]:
        """每張貼紙的（位置、朝向、顏色）。"""
        return [(position, normal, color) for (position, normal), color in self._colors.items()]


def _rotate(vector: Vector, axis: int, quarter_turns: int) -> Vector:
    x, y, z = vector
    for _ in range(quarter_turns % 4):
        if axis == 0:
            x, y, z = x, -z, y
        elif axis == 1:
            x, y, z = z, y, -x
        else:
            x, y, z = -y, x, z
    return x, y, z


def _rotate_sticker(sticker: tuple[Vector, Vector], turn: Turn) -> tuple[Vector, Vector]:
    position, normal = sticker
    return (_rotate(position, turn.axis, turn.quarter_turns),
            _rotate(normal, turn.axis, turn.quarter_turns))


def _build_facelet_order() -> list[tuple[Vector, Vector]]:
    """54 字串中每個字母對應的（位置、朝向）。各面的讀法是固定慣例，所以逐面列出。"""
    down, up = (1, 0, -1), (-1, 0, 1)      # 由大到小、由小到大
    positions = {
        "U": [(x, 1, z) for z in up for x in up],
        "R": [(1, y, z) for y in down for z in down],
        "F": [(x, y, 1) for y in down for x in up],
        "D": [(x, -1, z) for z in down for x in up],
        "L": [(-1, y, z) for y in down for z in up],
        "B": [(x, y, -1) for y in down for x in down],
    }
    return [(position, normal) for face, normal in FACE_NORMALS.items() for position in positions[face]]


_FACELET_ORDER = _build_facelet_order()
