"""把 main.py 實際的組裝接上假方塊，走完整個流程（不開視窗）。"""
from core.cube_source import Connection
from main import SAMPLE_HISTORY, build_api
from storage.solve_file import load_solves
from tests.test_live_cube import FakeSource
from tests.test_session import Player


def play_one_solve(api, source):
    player = Player()
    player.session = source.listener                 # 由方塊通知整個程式，而不是只通知流程
    player.connect()
    source.listener.on_connection(Connection.CONNECTED, "")
    while (step := api.solve.get_progress())["phase"] == "scrambling":
        for turn in [step["next"][0]] * 2 if step["next"].endswith("2") else [step["next"]]:
            player.turn(turn)
    player.undo_all()


def test_solve_is_saved_listed_and_still_there_after_restart(tmp_path):
    before = SAMPLE_HISTORY.read_bytes()
    path, source = tmp_path / "user_data" / "solves.jsonl", FakeSource()
    api = build_api(source, path)
    assert len(api.replay.get_history()["solves"]) == 339 and api.replay.get_history()["problems"] == []
    api.live.connect()
    play_one_solve(api, source)

    last_id = api.solve.get_progress()["lastSolveId"]
    newest = api.replay.get_history()["solves"][0]
    assert last_id == newest["id"] == 339
    assert len(api.replay.get_replay(last_id)["stages"]) == 7
    assert len(load_solves(path)[0]) == 1

    reopened = build_api(FakeSource(), path).replay.get_history()
    assert len(reopened["solves"]) == 340
    assert {**reopened["solves"][0], "id": 0} == {**newest, "id": 0}
    assert SAMPLE_HISTORY.read_bytes() == before


def test_cancel_saves_nothing(tmp_path):
    path, source = tmp_path / "solves.jsonl", FakeSource()
    api = build_api(source, path)
    api.live.connect()
    player = Player()
    player.connect()
    source.listener.on_state(player.cube.facelets())
    api.solve.restart()
    assert not path.exists() and api.solve.get_progress()["lastSolveId"] is None
