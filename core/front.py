"""由方塊的方向推算「正面」：使用者在方塊的哪一邊。

陀螺儀以重力為準，知道哪邊是上，但水平方向的起點是任意的，所以正面要另外推算。
座標：方塊本身的 x 是右面、y 是藍面、z 是白面；方向把它轉到 z 朝上的座標。
正面是水平面上從方塊指向使用者的角度，單位是弧度。
"""
from __future__ import annotations

import math
from collections.abc import Iterable

from core.orientation import Orientation

_FLAT_DEGREES = 15.0
_LEVEL_LIMIT = 0.6             # 法向的上下分量小於這個值，就算接近水平的面
_MIN_GRID_AGREEMENT = 0.3
_MIN_LEAN = 0.1

Vector = tuple[float, float, float]


def front_of(orientation: Orientation) -> float:
    """綠色正對使用者時，使用者在哪個方向。"""
    _, blue, _ = _axes(orientation)
    return math.atan2(-blue[1], -blue[0])


def is_flat(orientation: Orientation) -> bool:
    """黃色朝上，而且大致放平。"""
    _, _, white = _axes(orientation)
    return -white[2] >= math.cos(math.radians(_FLAT_DEGREES))


def turned_degrees(before: Orientation, after: Orientation) -> float:
    """兩個方向相差幾度。"""
    alignment = abs(before.w * after.w + before.x * after.x + before.y * after.y + before.z * after.z)
    lengths = math.hypot(before.w, before.x, before.y, before.z) * math.hypot(after.w, after.x, after.y, after.z)
    return math.degrees(2 * math.acos(min(1.0, alignment / lengths)))     # 量到的長度不剛好是 1


def find_front(orientations: Iterable[Orientation]) -> float | None:
    """由一次解題的方向推算正面，看不出來時是 None。只看第一次轉動之後，之前還在觀察，拿法不固定。

    側面通常對著使用者或左右，由此得到正面，但分不出是相差 90 度的哪一個；
    再看黃面倒向哪邊：平常會把正面稍微往上翻來看，所以黃面倒向使用者的對面。
    """
    solving = [_axes(orientation) for orientation in orientations if orientation.seconds >= 0]
    # 相對的兩面角度差 180 度，乘以 4 之後相同，所以看三個面就夠
    level = [4 * math.atan2(y, x) for axes in solving for x, y, z in axes if abs(z) < _LEVEL_LIMIT]
    if not level:
        return None
    grid_x, grid_y = sum(map(math.cos, level)), sum(map(math.sin, level))
    lean_x, lean_y = (sum(white[axis] for _, _, white in solving) for axis in (0, 1))     # 白面和黃面相反
    if math.hypot(grid_x, grid_y) < _MIN_GRID_AGREEMENT * len(level):
        return None
    if math.hypot(lean_x, lean_y) < _MIN_LEAN * len(solving):
        return None
    grid, lean = math.atan2(grid_y, grid_x) / 4, math.atan2(lean_y, lean_x)
    quarter = math.pi / 2
    return grid + quarter * round((lean - grid) / quarter)


def _axes(orientation: Orientation) -> tuple[Vector, Vector, Vector]:
    """右面、藍面、白面各朝哪裡。"""
    w, x, y, z = orientation.w, orientation.x, orientation.y, orientation.z
    return (
        (1 - 2 * (y * y + z * z), 2 * (x * y + w * z), 2 * (x * z - w * y)),
        (2 * (x * y - w * z), 1 - 2 * (x * x + z * z), 2 * (y * z + w * x)),
        (2 * (x * z + w * y), 2 * (y * z - w * x), 1 - 2 * (x * x + y * y)),
    )
