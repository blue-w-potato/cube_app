"""把方塊的方向換成 3D 畫面用的旋轉，重播與即時共用。畫面不必認識陀螺儀的座標。"""
from __future__ import annotations

import math

from core.orientation import Orientation

_Quaternion = tuple[float, float, float, float]        # w、x、y、z

_QUARTER = math.sqrt(0.5)
_FROM_MODEL = (_QUARTER, _QUARTER, 0.0, 0.0)           # 3D 模型的上面是 y、前面是 z；陀螺儀的上面是 z、後面是 y
_TO_SCREEN = (_QUARTER, -_QUARTER, 0.0, 0.0)           # 反過來，由 z 朝上換成螢幕的 y 朝上


def view_rotation(orientation: Orientation, front: float) -> list[float]:
    """front：使用者在哪個方向。回傳 x、y、z、w，是 Three.js 的順序。"""
    half = (-math.pi / 2 - front) / 2                  # 轉到使用者在螢幕前方
    turn_to_user = (math.cos(half), 0.0, 0.0, math.sin(half))
    measured = (orientation.w, orientation.x, orientation.y, orientation.z)
    w, x, y, z = _multiply(_multiply(_multiply(_TO_SCREEN, turn_to_user), measured), _FROM_MODEL)
    return [round(value, 4) for value in (x, y, z, w)]


def _multiply(a: _Quaternion, b: _Quaternion) -> _Quaternion:
    w, x, y, z = a
    p, q, r, s = b
    return (w * p - x * q - y * r - z * s, w * q + x * p + y * s - z * r,
            w * r - x * s + y * p + z * q, w * s + x * r - y * q + z * p)
