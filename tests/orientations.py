"""測試用的方向：用「哪一面朝哪裡」描述拿法，不必手寫四元數。"""
import math

from core.orientation import Orientation


def multiply(a, b):
    w, x, y, z = a
    p, q, r, s = b
    return (w * p - x * q - y * r - z * s, w * q + x * p + y * s - z * r,
            w * r - x * s + y * p + z * q, w * s + x * r - y * q + z * p)


def rotation(axis, degrees):
    half = math.radians(degrees) / 2
    values = [math.cos(half), 0.0, 0.0, 0.0]
    values["xyz".index(axis) + 1] = math.sin(half)
    return tuple(values)


def rotate(quaternion, vector):
    w, x, y, z = quaternion
    return multiply(multiply(quaternion, (0.0, *vector)), (w, -x, -y, -z))[1:]


def held(front, *hand_turns, lean=0.0, seconds=0.0):
    """黃色朝上、綠色朝向 front 度（使用者在那一邊），再照使用者的左右 x、遠近 y、上下 z 轉。

    lean：正面往上翻幾度，像平常低頭看方塊那樣。
    """
    base = multiply(rotation("z", 180), rotation("x", 180))       # 使用者在 -90 度那一邊時，剛好黃上綠前
    for axis, degrees in hand_turns:
        base = multiply(rotation(axis, degrees), base)
    return Orientation(seconds, *multiply(rotation("z", front + 90), multiply(rotation("x", -lean), base)))
