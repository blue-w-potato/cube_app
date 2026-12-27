from dataclasses import replace

import pytest

from core.cube import SOLVED_FACELETS
from core.orientation import Orientation
from core.solve import Pause, Solve, TimedMove


def solve_with_times(*times):
    return Solve(None, SOLVED_FACELETS, tuple(TimedMove("R", t) for t in times))


def test_pause_threshold_is_inclusive():
    assert solve_with_times(0, 0.799).pauses == ()
    assert solve_with_times(0, 0.8).pauses == (Pause(before_turn=1, start_seconds=0, end_seconds=0.8),)


def test_float_error_does_not_hide_a_pause():
    # 0.9 - 0.1 在浮點數裡略小於 0.8 或等於 0.8，都要算停頓
    assert len(solve_with_times(0, 0.1, 0.9).pauses) == 1


def test_seconds_is_the_last_move_time():
    assert solve_with_times(0, 1.5, 4.25).seconds == 4.25


def test_empty_solve_rejected():
    with pytest.raises(ValueError):
        solve_with_times()


def test_times_going_backwards_rejected():
    with pytest.raises(ValueError):
        solve_with_times(0, 2, 1)


@pytest.mark.parametrize("first", [-1, 0.5, float("nan")])
def test_first_move_must_be_at_zero(first):
    with pytest.raises(ValueError):
        solve_with_times(first, 3)


def test_orientations_do_not_affect_equality():
    solve = solve_with_times(0, 1)
    assert solve.orientations == ()
    assert replace(solve, orientations=(Orientation(0.5, 1.0, 0.0, 0.0, 0.0),)) == solve
