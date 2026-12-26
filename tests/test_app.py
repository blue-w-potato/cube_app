"""把 main.py 實際的組裝接上假方塊，走完整個流程（不開視窗）。"""
from core.cube_source import Connection
from main import build_api
from storage.solve_file import load_solves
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
