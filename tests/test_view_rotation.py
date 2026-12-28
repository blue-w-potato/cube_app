import json
import math

import pytest

from core.cube import FACE_NORMALS
from tests.orientations import held, rotate
from ui.view_rotation import view_rotation

UP, FRONT, RIGHT, LEFT, BACK, DOWN = (0, 1, 0), (0, 0, 1), (1, 0, 0), (-1, 0, 0), (0, 0, -1), (0, -1, 0)


def shown(orientation, front):
    """每一面在畫面上朝哪裡：x 向右、y 向上、z 朝向使用者。"""
    x, y, z, w = view_rotation(orientation, front)
    return {face: pytest.approx(rotate((w, x, y, z), normal), abs=0.001) for face, normal in FACE_NORMALS.items()}


@pytest.mark.parametrize("degrees", [-170, -90, 0, 33, 120])
def test_yellow_up_and_green_in_front_is_the_fixed_view(degrees):
    faces = shown(held(degrees), math.radians(degrees))
    assert (faces["D"], faces["F"], faces["L"]) == (UP, FRONT, RIGHT)


@pytest.mark.parametrize(["turn", "yellow", "green", "orange"], [
    (("x", 90), FRONT, DOWN, RIGHT),         # 上面往使用者翻下來
    (("y", 90), RIGHT, FRONT, DOWN),         # 上面往右倒
    (("z", 90), UP, RIGHT, BACK),            # 正面轉到右邊
])
def test_the_whole_cube_turns_the_same_way_as_in_the_hands(turn, yellow, green, orange):
    faces = shown(held(40, turn), math.radians(40))
    assert (faces["D"], faces["F"], faces["L"]) == (yellow, green, orange)


def test_rotation_can_cross_to_javascript():
    rotation = view_rotation(held(10, ("x", 20)), 0.3)
    assert json.loads(json.dumps(rotation)) == rotation and len(rotation) == 4
    assert sum(value ** 2 for value in rotation) == pytest.approx(1, abs=0.001)
