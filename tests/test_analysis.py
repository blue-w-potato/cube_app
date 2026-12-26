import json

import pytest

from core.analysis import Bar, Point, distribution, four_stages, points_of, summarize_points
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
