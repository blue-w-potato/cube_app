import pytest

from core.solve import Solve, TimedMove
from core.cube import SOLVED_FACELETS
from core.statistics import summarize


def lasting(seconds, moves=2):
    times = [seconds * index / (moves - 1) for index in range(moves)]
    return Solve(None, SOLVED_FACELETS, tuple(
        TimedMove("RU"[index % 2], time) for index, time in enumerate(times)))    # 換面轉，不會變成半轉


def averages(seconds):
    return {item.size: (item.current, item.best) for item in summarize([lasting(s) for s in seconds]).averages}


def test_no_records():
    summary = summarize([])
    assert (summary.count, summary.best, summary.mean, summary.tps) == (0, None, None, None)
    assert [(item.size, item.current, item.best) for item in summary.averages] == [
        (5, None, None), (12, None, None), (50, None, None), (100, None, None)]


def test_average_of_5_drops_the_fastest_and_slowest():
    assert averages([10, 99, 12, 1, 14])[5] == (12, 12)
    assert averages([10, 11, 12, 13])[5] == (None, None)


@pytest.mark.parametrize("size, dropped", [(5, 1), (12, 1), (50, 3), (100, 5)])
def test_each_size_drops_five_percent_from_both_ends(size, dropped):
    # 兩端放極端值：剛好去掉這麼多筆時，平均才會是 20
    exact = [1] * dropped + [20] * (size - 2 * dropped) + [500] * dropped
    assert averages(exact)[size] == (20, 20)
    one_more = [1] * dropped + [20] * (size - 2 * dropped - 1) + [500] * (dropped + 1)
    assert averages(one_more)[size][0] > 20


def test_current_uses_the_latest_and_best_uses_any_window():
    current, best = averages([9, 10, 10, 10, 11, 30, 30, 30, 30, 30])[5]
    assert (current, best) == (30, 10)


def test_mean_keeps_every_solve_and_best_prefers_the_earlier():
    solves = [lasting(20), lasting(10), lasting(10, moves=3), lasting(60)]
    summary = summarize(solves)
    assert summary.mean == 25
    assert summary.best is solves[1]


def test_tps_is_averaged_per_solve_and_skips_instant_ones():
    assert lasting(10, moves=40).tps == 4
    instant = Solve(None, SOLVED_FACELETS, (TimedMove("R", 0.0),))
    assert instant.tps is None
    assert summarize([lasting(10, moves=40), lasting(10, moves=60), instant]).tps == 5
    assert summarize([instant]).tps is None
