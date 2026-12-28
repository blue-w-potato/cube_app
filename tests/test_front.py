import math
from random import Random

import pytest

from core.front import find_front, front_of, is_flat, turned_degrees
from core.orientation import Orientation
from tests.orientations import held


def difference(angle, degrees):
    return abs((math.degrees(angle) - degrees + 180) % 360 - 180)


def solving(front, seed=1, count=400, lean=25):
    """像真人一樣解題：大多黃色朝上、正面略微上翻，手會晃，偶爾把整顆轉到別的方向。"""
    random, orientations, turned = Random(seed), [], 0
    for index in range(count):
        if index % 40 == 39:
            turned = random.choice([0, 90, -90, 180])
        shaky = [random.gauss(0, 8) for _ in range(3)]
        orientations.append(held(front, ("z", turned + shaky[2]), ("x", shaky[0]), ("y", shaky[1]),
                                 lean=lean, seconds=index * 0.05))
    return orientations


@pytest.mark.parametrize("front", range(-180, 180, 25))
def test_front_is_found_from_how_the_cube_was_held(front):
    assert difference(find_front(solving(front)), front) < 5


def test_orientations_before_the_first_turn_do_not_count():
    """觀察時拿法不固定，不能用來推算。"""
    inspecting = [held(130, ("x", 100), seconds=-1 + index * 0.05) for index in range(20)]
    assert find_front(inspecting + solving(20)) == pytest.approx(find_front(solving(20)))
    assert find_front(inspecting) is None


def test_front_is_unknown_without_enough_evidence():
    random = Random(3)
    anyhow = []
    for index in range(400):
        values = [random.gauss(0, 1) for _ in range(4)]
        length = math.hypot(*values)
        anyhow.append(Orientation(index * 0.05, *(value / length for value in values)))
    assert find_front([]) is None
    assert find_front(anyhow) is None                              # 各種方向都有，格線不一致
    assert find_front([held(20)] * 50) is None                     # 完全水平，分不出是四個方向的哪一個


def test_front_of_is_where_green_points():
    assert difference(front_of(held(70)), 70) < 0.01
    assert difference(front_of(held(70, ("x", 10))), 70) < 0.01
    assert difference(front_of(held(0, ("z", 90))), 90) < 0.01


@pytest.mark.parametrize(["turns", "expected"], [
    ([], True), ([("z", 50)], True), ([("x", 14.9)], True), ([("y", -14.9)], True),
    ([("x", 15.1)], False), ([("x", 90)], False), ([("x", 180)], False),
])
def test_flat_means_yellow_on_top(turns, expected):
    assert is_flat(held(33, *turns)) is expected


@pytest.mark.parametrize(["lean", "is_known"], [(4, False), (8, True)])
def test_front_needs_a_visible_lean(lean, is_known):
    """傾斜的平均長度約是 sin(角度)，門檻 0.1 約等於 6 度。"""
    assert (find_front([held(20, lean=lean)] * 50) is not None) is is_known


@pytest.mark.parametrize(["share", "is_known"], [(0.6, False), (0.7, True)])
def test_front_needs_mostly_consistent_sides(share, is_known):
    """share 是正常拿的比例，其餘斜了 45 度；一致程度是兩者比例的差，門檻 0.3。"""
    count = round(100 * share)
    orientations = [held(20, lean=20)] * count + [held(65, lean=20)] * (100 - count)
    assert (find_front(orientations) is not None) is is_known


def test_turned_degrees():
    assert turned_degrees(held(0), held(0, ("y", 40))) == pytest.approx(40)
    opposite = held(0)
    same = Orientation(0, -opposite.w, -opposite.x, -opposite.y, -opposite.z)    # 正負相反的四元數是同一個方向
    assert turned_degrees(opposite, same) == pytest.approx(0, abs=1e-4)
    longer = Orientation(0, *(value * 1.009 for value in opposite[1:]))          # 解析時容許長度差到 0.01
    assert turned_degrees(opposite, longer) == pytest.approx(0, abs=1e-4)
    shorter = Orientation(0, *(value * 0.995 for value in opposite[1:]))
    assert turned_degrees(shorter, shorter) == pytest.approx(0, abs=1e-4)
    assert turned_degrees(longer, longer) == pytest.approx(0, abs=1e-4)
