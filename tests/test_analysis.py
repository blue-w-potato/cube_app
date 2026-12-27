import json
import statistics

import pytest

from core.analysis import Bar, Point, distribution, four_stages, points_of, summarize_points, trend_of
from core.history import SolveHistory
from core.solve import Solve
from core.stages import split_stages
from core.statistics import rolling_averages, summarize
from tests.simulated_solves import simulated_solves
from ui.analysis_api import AnalysisApi

KINDS = ["成績趨勢", "成績分布"]
TOPIC_ROWS = [["步數", "單次成績", "AO5", "AO12", "AO50"], ["TPS", "停頓時間", "十字", "F2L", "OLL", "PLL"]]
TOPICS = [title for row in TOPIC_ROWS for title in row]


@pytest.fixture(scope="module")
def solves():
    return simulated_solves(60)


def api_for(solves):
    return AnalysisApi(SolveHistory(solves))


def chart(api, kind, title, recent=None):
    menus = api.get_menus()
    keys = {choice["title"]: choice["key"] for menu in menus.values() for row in menu for choice in row}
    return json.loads(json.dumps(api.get_chart(keys[kind], keys[title], recent)))


def trend(api, title, recent=None):
    return chart(api, "成績趨勢", title, recent)


def bars(api, title, recent=None):
    return chart(api, "成績分布", title, recent)


def test_distribution_from_the_users_example():
    assert distribution([15.62, 16.33, 16.52, 17.88], 1) == (Bar(15, 1), Bar(16, 2), Bar(17, 1))


def test_distribution_skips_empty_ranges_and_agrees_with_the_shown_digits():
    assert distribution([20.0, 15.0], 1) == (Bar(15, 1), Bar(20, 1))
    assert distribution([15.999], 1) == (Bar(16, 1),)              # 畫面上顯示 16.00
    assert distribution([2.49, 2.5, 2.99, 3.0], 0.5) == (Bar(2.0, 1), Bar(2.5, 2), Bar(3.0, 1))
    assert distribution([], 1) == ()


def test_rolling_averages_match_the_statistics_panel(solves):
    times = [solve.seconds for solve in solves]
    for average in summarize(solves).averages[:3]:
        values = rolling_averages(times, average.size)
        assert values[:average.size - 1] == [None] * (average.size - 1) and len(values) == 60
        assert values[-1] == average.current and min(values[average.size - 1:]) == average.best


def test_four_stages_add_up_to_the_whole_solve(solves):
    for solve in solves[:10]:
        totals = four_stages(solve)
        assert list(totals) == ["十字", "F2L", "OLL", "PLL"]
        assert sum(totals.values()) == pytest.approx(solve.seconds)
        assert totals["十字"] == split_stages(solve)[0].seconds
    assert four_stages(Solve(None, solves[0].scramble, solves[0].moves[:-1])) == {}


def test_points_keep_their_solve_number():
    assert points_of([None, 3.0, None, 4.0]) == (Point(2, 3.0), Point(4, 4.0))


def test_summary_of_points():
    points = (Point(3, 15.0), Point(4, 12.0), Point(6, 18.0))
    lowest, highest = summarize_points(points), summarize_points(points, highest_is_best=True)
    assert (lowest.count, lowest.latest, lowest.average) == (3, 18.0, 15.0)
    assert lowest.best == Point(4, 12.0) and highest.best == Point(6, 18.0)


def test_menus_have_the_requested_rows(solves):
    menus = api_for(solves).get_menus()
    titles = {name: [[choice["title"] for choice in row] for row in menu] for name, menu in menus.items()}
    assert titles == {"kind": [KINDS], "topic": TOPIC_ROWS}


def test_starts_with_the_trend_of_single_solves(solves):
    start = api_for(solves).get_start()
    assert {name: choice["title"] for name, choice in start.items()} == {"kind": "成績趨勢", "topic": "單次成績"}


def test_turn_count_agrees_with_tps(solves):
    api = api_for(solves)
    counts, tps = trend(api, "步數"), trend(api, "TPS")
    assert [point["value"] for point in counts["points"]] == [len(solve.moves) for solve in solves]
    assert counts["points"][0]["value"] / solves[0].seconds == pytest.approx(tps["points"][0]["value"])
    assert counts["summary"]["best"]["value"] == min(len(solve.moves) for solve in solves)
    assert (counts["unit"], counts["decimals"], tps["decimals"]) == ("步", 0, 2)


def test_range_only_limits_what_is_shown(solves):
    api = api_for(solves)
    everything, recent = trend(api, "AO50"), trend(api, "AO50", 5)
    assert [point["number"] for point in everything["points"]] == list(range(50, 61))
    assert recent["points"] == everything["points"][-5:]            # AO 仍由完整紀錄算出
    assert [point["value"] for point in trend(api, "單次成績", 12)["points"]] == [s.seconds for s in solves[-12:]]
    assert sum(bar["count"] for bar in bars(api, "單次成績", 12)["bars"]) == 12


def test_other_lines(solves):
    api = api_for(solves)
    assert trend(api, "TPS")["points"][-1]["value"] == solves[-1].tps
    assert trend(api, "停頓時間")["points"][0]["value"] == pytest.approx(sum(p.seconds for p in solves[0].pauses))


@pytest.mark.parametrize("title", TOPICS)
def test_every_topic_has_a_distribution(solves, title):
    api = api_for(solves)
    result = bars(api, title)
    assert result["points"] == [] and result["message"] == ""
    assert sum(bar["count"] for bar in result["bars"]) == len(trend(api, title)["points"])
    width = 5 if title == "步數" else 1 if title in TOPIC_ROWS[0] else 0.5
    assert result["barWidth"] == width and all(bar["start"] % width == 0 for bar in result["bars"])


def test_summary_covers_only_what_is_shown(solves):
    api, shown = api_for(solves), [solve.seconds for solve in solves[-12:]]
    summary = trend(api, "單次成績", 12)["summary"]
    assert summary == bars(api, "單次成績", 12)["summary"]
    assert summary["count"] == 12 and summary["latest"] == shown[-1]
    assert summary["best"] == {"number": 49 + shown.index(min(shown)), "value": min(shown)}
    assert summary["average"] == pytest.approx(sum(shown) / 12)
    assert trend(api, "TPS")["summary"]["best"]["value"] == max(solve.tps for solve in solves)
    assert trend(api, "AO5")["summary"]["average"] is None          # AO 本身就是平均


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("title", TOPICS)
def test_too_little_data_says_so_instead_of_drawing(kind, title):
    result = chart(api_for([]), kind, title)
    assert not (result["points"] or result["bars"] or result["summary"]) and result["message"]


def test_message_says_how_many_are_missing(solves):
    result = trend(api_for(solves[:18]), "AO50", 12)
    assert result["points"] == [] and all(number in result["message"] for number in ("50", "18", "32"))
    assert result["progress"] == {"have": 18, "needed": 50}
    exact = trend(api_for(solves[:50]), "AO50")
    assert len(exact["points"]) == 1 and exact["message"] == "" and exact["progress"] is None


def test_enough_solves_but_nothing_to_calculate(solves):
    unfinished = Solve(None, solves[0].scramble, solves[0].moves[:-1])
    result = trend(api_for([unfinished]), "十字")
    assert result["message"] and result["progress"] is None


def _points(values):
    return points_of([float(value) for value in values])


def test_steady_progress_is_perfectly_stable_and_wild_solves_are_not():
    """和使用者討論時的例子：同樣五個成績，只有順序不同。"""
    steady, wild = trend_of(_points([20, 19, 18, 17, 16])), trend_of(_points([18, 20, 16, 19, 17]))
    assert (steady.slope, steady.spread, steady.is_clear) == (pytest.approx(-1), pytest.approx(0), True)
    assert (steady.start, steady.end) == (Point(1, 20.0), Point(5, 16.0))
    assert (wild.slope, wild.is_clear) == (pytest.approx(-0.3), False)
    assert wild.spread == pytest.approx(1.35, abs=0.005)


def test_trend_agrees_with_the_standard_library(solves):
    points = points_of([solve.seconds if index % 7 else None for index, solve in enumerate(solves)])
    numbers, values = [point.number for point in points], [point.value for point in points]
    expected, trend_line = statistics.linear_regression(numbers, values), trend_of(points)
    assert trend_line.slope == pytest.approx(expected.slope)
    assert trend_line.start.number == 2 and trend_line.end.number == 60           # 沒有值的那次仍佔次序
    assert trend_line.end.value == pytest.approx(expected.intercept + expected.slope * 60)
    distances = [value - expected.intercept - expected.slope * number for number, value in zip(numbers, values)]
    assert trend_line.spread == pytest.approx(statistics.pstdev(distances))


def test_clear_only_when_the_slope_beats_the_noise():
    noise = [1, -1] * 20
    assert trend_of(_points([20 - index * 0.1 + noise[index] for index in range(40)])).is_clear
    assert not trend_of(_points([20 - index * 0.01 + noise[index] for index in range(40)])).is_clear
    assert not trend_of(_points([16.1] * 40)).is_clear


def _solves_lasting(solves, seconds):
    """把模擬的解題改成指定的秒數。"""
    changed = []
    for solve, wanted in zip(solves, seconds, strict=True):
        ratio = wanted / solve.seconds
        moves = tuple(type(move)(move.notation, move.seconds * ratio) for move in solve.moves)
        changed.append(Solve(solve.solved_at, solve.scramble, moves))
    return changed


def test_improvement_and_stability_in_words(solves):
    noise = [0.5, -0.5] * 30
    faster = trend(api_for(_solves_lasting(solves, [20 - i * 0.1 + noise[i] for i in range(60)])), "單次成績")["trend"]
    assert faster["improvement"]["text"].startswith("每 10 次快 1.0") and faster["improvement"]["text"].endswith(" 秒")
    assert faster["stability"]["text"] == "通常差 ±0.50 秒"
    assert faster["line"]["isClear"]
    slower = trend(api_for(_solves_lasting(solves, [10 + i * 0.1 for i in range(60)])), "單次成績")["trend"]
    assert slower["improvement"]["text"] == "每 10 次慢 1.00 秒" and slower["stability"]["text"] == "通常差 ±0.00 秒"


@pytest.mark.parametrize("change", [0, 0.0001])
def test_tiny_changes_are_not_called_progress(solves, change):
    result = trend(api_for(_solves_lasting(solves, [15 - i * change for i in range(60)])), "單次成績")["trend"]
    assert result["improvement"]["text"] == "看不出明顯變化" and not result["line"]["isClear"]


def test_each_topic_uses_its_own_words(solves):
    """秒數一路變長，步數不變：TPS 變低，步數看不出變化。"""
    api = api_for(_solves_lasting(solves, [10 + i * 0.2 for i in range(60)]))
    assert trend(api, "TPS")["trend"]["improvement"]["text"].startswith("每 10 次低 ")
    assert trend(api, "TPS")["trend"]["stability"]["text"].endswith(" 步／秒")
    assert "慢" in trend(api, "PLL")["trend"]["improvement"]["text"]
    shorter = [Solve(s.solved_at, s.scramble, s.moves[:50 - i // 2]) for i, s in enumerate([solves[0]] * 60)]
    assert "少" in trend(api_for(shorter), "步數")["trend"]["improvement"]["text"]


def test_trend_needs_twelve_solves(solves):
    result = trend(api_for(solves[:8]), "單次成績")
    assert result["trend"]["line"] is None and len(result["points"]) == 8
    assert result["trend"]["improvement"]["text"] == result["trend"]["stability"]["text"] == "—"
    assert all(number in result["trend"]["improvement"]["note"] for number in ("12", "8", "4"))
    assert trend(api_for(solves[:12]), "單次成績")["trend"]["line"] is not None


def test_trend_follows_the_range_and_skips_averages_and_distributions(solves):
    api = api_for(solves)
    recent = trend(api, "單次成績", 12)["trend"]["line"]
    assert (recent["start"]["number"], recent["end"]["number"]) == (49, 60)
    assert recent != trend(api, "單次成績")["trend"]["line"]
    assert all(trend(api, title)["trend"] is None for title in ("AO5", "AO12", "AO50"))
    assert all(bars(api, title)["trend"] is None for title in TOPICS)
    assert trend(api_for([]), "單次成績")["trend"] is None
