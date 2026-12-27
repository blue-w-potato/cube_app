import pytest

from core.solve import Solve
from core.stages import STAGE_NAMES, split_stages
from tests.simulated_solves import SUNE, T_PERM, crossing_solve, simulated_solves, solve_by

# 底面是 D 的已知解法，各段分別完成一個階段
CROSS = ["F2"]                                  # 補好一條邊，同時還原旁邊兩組
LAST_PAIR = ["R", "U", "R'"]


def ends(solve):
    return [stage.end_turn for stage in split_stages(solve)]


def test_each_stage_ends_where_it_was_built_to_end():
    assert ends(solve_by(CROSS + LAST_PAIR + SUNE + T_PERM)) == [1, 1, 1, 1, 4, 11, 25]


def test_skipped_stages_have_no_turns():
    assert ends(solve_by(LAST_PAIR + T_PERM)) == [0, 0, 0, 0, 3, 3, 17]      # 跳過 OLL
    assert ends(solve_by(LAST_PAIR + SUNE)) == [0, 0, 0, 0, 3, 10, 10]       # 跳過 PLL


def test_two_algorithms_for_oll_count_as_one_stage():
    twice = solve_by(SUNE + ["U"] + SUNE + T_PERM)
    assert ends(twice)[5:] == [15, 29]


# 把整套解法換到別的面當底面：每一列是 U R F D L B 依序換成的面
ORIENTATIONS = {"U": "DLFURB", "R": "LUFRDB", "L": "RDFLUB", "F": "BRUFLD", "B": "FRDBLU"}


@pytest.mark.parametrize("bottom, mapping", ORIENTATIONS.items())
def test_any_face_can_be_the_bottom(bottom, mapping):
    faces = dict(zip("URFDLB", mapping))
    assert faces["D"] == bottom
    moves = [faces[m[0]] + m[1:] for m in CROSS + LAST_PAIR + SUNE + T_PERM]
    assert ends(solve_by(moves)) == [1, 1, 1, 1, 4, 11, 25]


def test_pause_belongs_to_the_stage_that_follows_it():
    # 第 3 步完成 F2L；停 2 秒才開始 PLL，PLL 途中再停剛好 0.8 秒
    times = [0, 0.5, 1] + [3 + 0.1 * i for i in range(5)] + [4.2 + 0.1 * i for i in range(9)]
    stages = split_stages(solve_by(LAST_PAIR + T_PERM, times))
    f2l, pll = stages[4], stages[6]
    assert (f2l.seconds, f2l.paused_seconds) == (1, 0)
    assert pll.paused_seconds == pytest.approx(2.8)
    assert pll.turning_seconds == pytest.approx(5 - 1 - 2.8)


def test_unfinished_solve_has_no_stages():
    solve = solve_by(SUNE)
    assert split_stages(Solve(None, solve.scramble, solve.moves[:-1])) == ()


def test_stages_of_whole_solves_add_up():
    for solve in simulated_solves(60):
        stages = split_stages(solve)
        assert tuple(stage.name for stage in stages) == STAGE_NAMES
        assert all(stage.end_turn > stage.start_turn for stage in stages)
        assert stages[0].start_turn == 0 and stages[-1].end_turn == len(solve.moves)
        assert all(a.end_turn == b.start_turn for a, b in zip(stages, stages[1:]))
        assert sum(s.seconds for s in stages) == pytest.approx(solve.seconds)
        assert sum(s.paused_seconds for s in stages) == pytest.approx(sum(p.seconds for p in solve.pauses))
        assert all(s.turning_seconds >= -1e-9 for s in stages)


FOUR_PAIRS = ["U", "R", "U", "R'", "U'", "L'", "U'", "L", "U", "L", "U", "L'", "U", "R'", "U'", "R"]


@pytest.mark.parametrize("bottom, mapping", [("D", "URFDLB"), *ORIENTATIONS.items()])
def test_skipping_the_whole_last_layer(bottom, mapping):
    """最後一步同時完成 F2L 和整顆時，旁邊的面會早一步看起來像做好了 F2L。"""
    faces = dict(zip("URFDLB", mapping))
    moves = ["D", "L'", "B", "R", "D'", "F"] + FOUR_PAIRS
    assert ends(solve_by([faces[m[0]] + m[1:] for m in moves])) == [6, 10, 14, 18, 22, 22, 22]


def test_half_turn_across_a_boundary_belongs_to_the_earlier_stage():
    solve = crossing_solve()
    stages = split_stages(solve)
    assert len(solve.steps) == 10
    assert [stage.end_step - stage.start_step for stage in stages] == [1, 0, 0, 0, 3, 6, 0]
    assert (stages[5].start_turn, stages[5].start_seconds, stages[5].start_step) == (4, 1.2, 4)
    assert [stage.name for stage in stages if stage.is_skipped] == ["F2L 1", "F2L 2", "F2L 3", "PLL"]


def test_stage_with_time_but_no_steps_is_not_skipped():
    """U、D、U 很快轉完：D 完成前六段，最後的 U 屬於從十字就開始的 U2。"""
    *_, oll, pll = split_stages(solve_by(["U", "D", "U"], [0, 0.05, 0.1]))
    assert oll.is_skipped
    assert not pll.is_skipped and pll.seconds == pytest.approx(0.05)
    assert (pll.start_step, pll.end_step) == (2, 2)


def test_steps_of_the_stages_add_up():
    for solve in simulated_solves(60):
        stages = split_stages(solve)
        assert stages[0].start_step == 0 and stages[-1].end_step == len(solve.steps)
        assert all(a.end_step == b.start_step for a, b in zip(stages, stages[1:]))


def test_boundary_inside_a_half_turn_that_surrounds_the_opposite_face():
    """F2L 最後的 R' 接著 M'：L 比跨越切點的 R2 早轉完，兩步都算前一階段，跳過去時 R2 才會是轉完的。"""
    moves = ["D", "R", "U", "R'", "L", "R'", "F", "R", "L'", "U", "U", "R'", "L", "F", "R", "L'"]
    times = [0, .4, .8, 1.2, 1.25, 1.3, 1.7, 2.1, 2.15, 2.6, 2.7, 3.1, 3.15, 3.5, 3.9, 3.95]
    solve = solve_by(moves, times)
    stages = split_stages(solve)
    oll = stages[5]
    assert (oll.start_turn, oll.start_seconds, oll.start_step) == (4, 1.2, 5)
    assert solve.steps[oll.start_step - 1].seconds == 1.3
    assert sum(stage.end_step - stage.start_step for stage in stages) == len(solve.steps)
