from core.cube import FACE_NORMALS
from ui.payloads import shown_notation, turn_payload


def test_notation_matches_yellow_on_top_and_green_in_front():
    # 繞前後軸翻半圈：x 與 y 反向、z 不變。翻過去之後在哪一面，就該叫那一面的名字
    for face, (x, y, z) in FACE_NORMALS.items():
        assert FACE_NORMALS[shown_notation(face)] == (-x, -y, z)


def test_direction_and_half_turns_are_kept():
    assert [shown_notation(turn) for turn in ("U", "R'", "L2", "F'")] == ["D", "L'", "R2", "F'"]


def test_only_the_label_changes():
    """實際轉動的那一層仍是方塊回報的那一層。"""
    assert turn_payload("U") == {**turn_payload("D"), "notation": "D", "layers": [1],
                                 "quarterTurns": -turn_payload("D")["quarterTurns"]}
