import json
from datetime import datetime

from core.cube import SOLVED_FACELETS
from core.history import SolveHistory
from core.solve import Solve, TimedMove
from tests.simulated_solves import simulated_solves
from ui.replay_api import ReplayApi


def make(day):
    moves = (TimedMove("R", 0.0), TimedMove("U'", 1.0), TimedMove("F2", 1.5))
    return Solve(datetime(2026, 12, day, 9, 5), SOLVED_FACELETS, moves)


def test_list_is_newest_first_and_ids_still_match():
    api = ReplayApi(SolveHistory([make(1), make(3), make(2)]), ["第 7 行：壞掉"])
    history = api.get_history()
    assert [s["solvedAt"] for s in history["solves"]] == [
        "2026-12-03 09:05", "2026-12-02 09:05", "2026-12-01 09:05"]
    assert history["problems"] == ["第 7 行：壞掉"]
    assert history["solves"][0]["seconds"] == 1.5
    assert history["solves"][0]["moveCount"] == 3
    assert history["solves"][0]["pauseCount"] == 1
    assert history["solves"][0]["tps"] == 2


def test_solve_without_date_goes_last():
    undated = Solve(None, SOLVED_FACELETS, (TimedMove("R", 0.0),))
    solves = ReplayApi(SolveHistory([undated, make(1)]), []).get_history()["solves"]
    assert [s["solvedAt"] for s in solves] == ["2026-12-01 09:05", "時間不明"]


def test_replay_describes_turns_without_requiring_notation_rules():
    replay = ReplayApi(SolveHistory([make(1)]), []).get_replay(0)
    assert replay["turns"][1] == {
        "notation": "U'", "seconds": 1.0, "axis": 1, "layers": [1], "quarterTurns": 1}
    assert abs(replay["turns"][2]["quarterTurns"]) == 2
    assert len(replay["stickers"]) == 54
    assert {"position": [-1, 1, -1], "normal": [0, 1, 0], "color": "U"} in replay["stickers"]


def test_replay_includes_pauses_and_stages():
    replay = ReplayApi(SolveHistory([make(1)]), []).get_replay(0)
    assert replay["pauses"] == [{"startSeconds": 0.0, "endSeconds": 1.0}]
    assert replay["stages"] == []              # 這筆沒有解完

    stages = ReplayApi(SolveHistory(simulated_solves(1)), []).get_replay(0)["stages"]
    assert len(stages) == 7
    assert set(stages[0]) == {"name", "startTurn", "endTurn", "startSeconds", "endSeconds",
                              "pausedSeconds", "turningSeconds"}


def test_payloads_can_cross_to_javascript():
    api = ReplayApi(SolveHistory([make(1)]), [])
    json.dumps(api.get_history())
    json.dumps(api.get_replay(0))


def test_new_solve_appears_in_the_list():
    history = SolveHistory([make(1)])
    api = ReplayApi(history, [])
    new = make(5)
    history.add(new)
    assert api.get_history()["solves"][0]["id"] == history.id_of(new) == 1
