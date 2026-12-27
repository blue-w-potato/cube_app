import pytest

from core.solve import Solve
from core.stages import STAGE_NAMES, split_stages
from tests.simulated_solves import SUNE, T_PERM, simulated_solves, solve_by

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
