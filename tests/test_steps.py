import pytest

from core.solve import Solve, TimedMove
from core.steps import group_steps
from core.cube import SOLVED_FACELETS, Cube, parse_turn
from tests.simulated_solves import simulated_solves


def moves(text):
    """「R 0、U 0.05」→ 轉動。"""
    return tuple(TimedMove(notation, float(seconds)) for notation, seconds in map(str.split, text.split("、")))


def names(text):
    return " ".join(step.notation for step in group_steps(moves(text)))


@pytest.mark.parametrize("text, expected", [
    ("R 0、R 0.179", "R2"),
    ("R 0、R 0.18", "R R"),
    ("R 1.0、R 1.18", "R R"),                             # 浮點相減略小於 0.18
    ("R' 0、R' 0.1", "R2"),
    ("R 0、R' 0.1", "R R'"),
    ("R 0、R 0.1、R 0.2", "R2 R"),
    ("R 0、R 0.3、R 0.4", "R R2"),
    ("R 0、R 0.1、R 0.2、R 0.3", "R2 R2"),
    ("R 0、L' 0.05、R 0.1、L' 0.15", "R2 L2"),             # M2
    ("R 0、L' 0.05、R 0.1", "L' R2"),
    ("R 0、L' 0.2、R 0.4、L' 0.6", "R L' R L'"),
    ("R 0、U 0.05、R 0.1", "R U R"),
    ("R 0、R' 0.05、R 0.1", "R R' R"),
    ("R 0、R 0", "R2"),
    ("R 0、L 0、R 0", "L R2"),                             # 時刻相同：照轉完的先後
])
def test_which_turns_are_one_step(text, expected):
    assert names(text) == expected


def test_a_half_turn_already_in_the_file_is_one_step():
    assert names("F2 0、F2 0.1、F 0.15") == "F2 F2 F"


def test_a_step_ends_with_its_last_turn_and_remembers_its_first():
    first, second = group_steps(moves("R' 0、L 0.05、R' 0.1"))
    assert (first.notation, first.first_turn, first.seconds) == ("L", 2, 0.05)
    assert (second.notation, second.first_turn, second.seconds) == ("R2", 1, 0.1)
    assert [turn.notation for turn in second.turns] == ["R'", "R'"]


@pytest.mark.parametrize("text, count, seconds, tps", [
    ("R 0", 1, 0, None), ("R 0、R 0.1", 1, 0.1, 10), ("R 0、R 0", 1, 0, None)])
def test_very_short_solves(text, count, seconds, tps):
    solve = Solve(None, SOLVED_FACELETS, moves(text))
    assert (len(solve.steps), solve.seconds) == (count, seconds)
    assert solve.tps == (tps and pytest.approx(tps))


def test_steps_use_every_turn_once_and_lead_to_the_same_cube():
    has_half = False
    for solve in simulated_solves(60):
        steps = solve.steps
        turned = [turn for step in steps for turn in step.turns]
        has_half |= len(steps) < len(solve.moves)
        assert sorted(turned, key=lambda turn: turn.seconds) == list(solve.moves)
        assert [step.seconds for step in steps] == sorted(step.seconds for step in steps)
        assert steps[-1].seconds == solve.seconds
        cube = Cube(solve.scramble)
        for step in steps:
            cube.turn(parse_turn(step.notation))
        assert cube.is_solved()
    assert has_half
