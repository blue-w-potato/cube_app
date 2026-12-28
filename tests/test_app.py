"""把 main.py 實際的組裝接上假方塊，走完整個流程（不開視窗）。"""
import math

import pytest

from core.cube_source import Connection
from main import build_api
from storage.solve_file import load_solves
from tests.orientations import held
from tests.test_front import solving
from tests.test_live_cube import FakeSource
from tests.test_scramble import quarter_turns
from tests.test_session import Player
from ui.payloads import shown_notation


def play_one_solve(api, source):
    player = Player()
    player.session = source.listener                 # 由方塊通知整個程式，而不是只通知流程
    player.connect()
    source.listener.on_connection(Connection.CONNECTED, "")
    while (step := api.solve.get_progress())["phase"] == "scrambling":
        # 畫面上的拿法和方塊回報的上下顛倒，再換一次就回到方塊的記號
        for turn in quarter_turns(shown_notation(step["next"])):
            player.turn(turn)
    player.undo_all()


def solve_while_holding(api, source, orientations):
    """解一次，最後一步之前送出這些方向。"""
    player = Player()
    player.session = source.listener
    player.connect()
    while (step := api.solve.get_progress())["phase"] == "scrambling":
        for turn in quarter_turns(shown_notation(step["next"])):
            player.turn(turn)
    player.undo_all(keep=len(player.turned) - 1)
    for orientation in orientations:
        source.listener.on_orientation(orientation._replace(seconds=player.time + orientation.seconds))
    player.undo_all()
    return player


def test_starts_empty(tmp_path):
    api = build_api(FakeSource(), tmp_path / "solves.jsonl")
    assert api.replay.get_history() == {"solves": [], "problems": []}
    assert api.records.get_statistics()["count"] == 0


def test_solve_is_saved_listed_and_still_there_after_restart(tmp_path):
    path, source = tmp_path / "user_data" / "solves.jsonl", FakeSource()
    api = build_api(source, path)
    api.live.connect()
    play_one_solve(api, source)

    last_id = api.solve.get_progress()["lastSolveId"]
    [newest] = api.replay.get_history()["solves"]
    assert last_id == newest["id"] == api.records.get_statistics()["best"]["id"]
    assert len(api.replay.get_replay(last_id)["stages"]) == 7
    assert build_api(FakeSource(), path).replay.get_history()["solves"] == [newest]


def test_each_solve_updates_the_front_of_the_live_cube(tmp_path):
    source = FakeSource()
    api = build_api(source, tmp_path / "solves.jsonl")
    api.live.connect()
    player = solve_while_holding(api, source, solving(70))
    source.listener.on_connection(Connection.CONNECTED, "")
    source.listener.on_orientation(held(70, seconds=player.time + 30))
    update = api.live.get_update(0, 0)
    assert abs(update["rotation"][2]) == pytest.approx(1, abs=0.01)      # 黃上綠前，就是固定角度
    replay = api.replay.get_replay(api.solve.get_progress()["lastSolveId"])
    assert len(replay["rotations"]) == 400


def test_front_is_updated_even_if_saving_fails(tmp_path):
    folder_in_the_way = tmp_path / "solves.jsonl"
    source = FakeSource()
    api = build_api(source, folder_in_the_way)
    folder_in_the_way.mkdir()
    api.live.connect()
    solve_while_holding(api, source, solving(70))
    assert "存檔失敗" in api.solve.get_progress()["notice"]
    assert api.live._cube.state.front == pytest.approx(math.radians(70), abs=0.1)


def test_deleted_solve_is_gone_after_restart(tmp_path):
    path, source = tmp_path / "solves.jsonl", FakeSource()
    api = build_api(source, path)
    api.live.connect()
    play_one_solve(api, source)
    play_one_solve(api, source)
    last_id = api.solve.get_progress()["lastSolveId"]
    assert api.records.delete(last_id) == ""
    assert api.solve.get_progress()["lastSolveId"] is None
    for current in (api, build_api(FakeSource(), path)):
        assert current.records.get_statistics()["count"] == 1
    assert len(load_solves(path.with_name("deleted.jsonl"))[0]) == 1


def test_cancel_saves_nothing(tmp_path):
    path, source = tmp_path / "solves.jsonl", FakeSource()
    api = build_api(source, path)
    api.live.connect()
    player = Player()
    player.connect()
    source.listener.on_state(player.cube.facelets())
    api.solve.restart()
    assert not path.exists() and api.solve.get_progress()["lastSolveId"] is None


def test_theme_is_remembered_after_restart(tmp_path):
    path = tmp_path / "solves.jsonl"
    api = build_api(FakeSource(), path)
    assert api.appearance.get_themes()["current"] == "device"
    assert api.appearance.choose("dark") == ""
    assert build_api(FakeSource(), path).appearance.get_themes()["current"] == "dark"
    assert not path.exists()                                       # 和成績分開存放
