import pytest

from core.cube import SOLVED_FACELETS, Cube, parse_turn

ALL_NOTATIONS = [face + suffix for face in "UDLRFB" for suffix in ("", "'", "2")]


@pytest.mark.parametrize("notation", ALL_NOTATIONS)
def test_four_repeats_return_to_solved(notation):
    cube = Cube()
    for _ in range(4):
        cube.turn(parse_turn(notation))
    assert cube.is_solved()


@pytest.mark.parametrize("notation", ALL_NOTATIONS)
def test_one_turn_is_not_solved(notation):
    cube = Cube()
    cube.turn(parse_turn(notation))
    assert not cube.is_solved()


def test_r_turn_matches_known_state():
    """R 會把前面的右排帶到上面，答案是手動推得的，不是由程式產生。"""
    cube = Cube()
    cube.turn(parse_turn("R"))
    assert cube.facelets() == (
        "UUFUUFUUF" "RRRRRRRRR" "FFDFFDFFD" "DDBDDBDDB" "LLLLLLLLL" "UBBUBBUBB"
    )


def test_sexy_move_has_order_six():
    cube = Cube()
    for count in range(1, 7):
        for notation in ("R", "U", "R'", "U'"):
            cube.turn(parse_turn(notation))
        assert cube.is_solved() == (count == 6)


def test_facelets_round_trip():
    cube = Cube()
    for notation in ("R", "U'", "F2", "L", "D'", "B"):
        cube.turn(parse_turn(notation))
    assert Cube(cube.facelets()).facelets() == cube.facelets()
    assert Cube(SOLVED_FACELETS).is_solved()


@pytest.mark.parametrize("bad", ["", "U" * 54, SOLVED_FACELETS[:-1], SOLVED_FACELETS[:-1] + "X"])
def test_invalid_facelets_rejected(bad):
    with pytest.raises(ValueError):
        Cube(bad)


@pytest.mark.parametrize("bad", ["", "Q", "R3", "R''", "右", "RU", None, 5])
def test_invalid_notation_rejected(bad):
    with pytest.raises(ValueError):
        parse_turn(bad)
