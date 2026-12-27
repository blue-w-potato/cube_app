import pytest

from core.cube import SOLVED_FACELETS
from core.cube_source import Connection
from core.listener_group import ListenerGroup
from core.live_cube import LiveCube
from core.orientation import Orientation
from ui.live_api import LiveApi


class FakeSource:
    def __init__(self):
        self.listener, self.state_requests = None, 0

    def start(self, listener):
        self.listener = listener

    def stop(self):
        if self.listener:
            self.listener.on_connection(Connection.IDLE, "")
        self.listener = None

    def request_state(self):
        self.state_requests += 1


@pytest.fixture
def live():
    return LiveCube()


def test_turns_before_the_first_state_are_ignored(live):
    live.on_turn("R", 1)
    assert live.state.start_facelets is None and live.state.turns == ()


def test_new_state_replaces_the_old_turns(live):
    live.on_state(SOLVED_FACELETS)
    live.on_turn("R", 1)
    before = live.state
    live.on_state(SOLVED_FACELETS)
    assert before.turns == ("R",) and live.state.turns == ()
    assert live.state.version > before.version


def test_api_sends_only_what_the_page_does_not_have(live):
    source = FakeSource()
    api = LiveApi(live, source, live)
    api.connect()
    source.listener.on_connection(Connection.CONNECTED, "")
    source.listener.on_battery(88)
    assert api.get_update(0, 0)["start"] is None

    source.listener.on_state(SOLVED_FACELETS)
    source.listener.on_turn("R", 1)
    first = api.get_update(0, 0)
    assert (first["connection"], first["battery"]) == ("connected", 88)
    assert len(first["start"]) == 54 and [t["notation"] for t in first["turns"]] == ["L"]     # 畫面上的拿法

    source.listener.on_turn("U'", 2)
    second = api.get_update(first["version"], 1)
    assert second["start"] is None and [t["notation"] for t in second["turns"]] == ["D'"]

    # 換了起點之後，頁面以為有的步數已經無效，要從頭給
    source.listener.on_state(SOLVED_FACELETS)
    source.listener.on_turn("F", 3)
    third = api.get_update(first["version"], 2)
    assert third["start"] and [t["notation"] for t in third["turns"]] == ["F"]


def test_resynchronize_and_mark_solved(live):
    source = FakeSource()
    other = LiveCube()
    api = LiveApi(live, source, ListenerGroup(live, other))
    api.resynchronize()
    assert source.state_requests == 1
    api.mark_solved()
    assert live.state.start_facelets == other.state.start_facelets == SOLVED_FACELETS


def test_disconnect(live):
    source = FakeSource()
    api = LiveApi(live, source, live)
    api.connect()
    source.listener.on_connection(Connection.CONNECTED, "")
    api.disconnect()
    assert source.listener is None and api.get_update(0, 0)["connection"] == "idle"


def test_orientation_does_not_change_the_state(live):
    live.on_state(SOLVED_FACELETS)
    live.on_turn("R", 1)
    before = live.state
    live.on_orientation(Orientation(1.0, 1.0, 0.0, 0.0, 0.0))
    assert live.state is before


def test_group_forwards_orientations_in_order():
    received = []

    class Recorder(LiveCube):
        def on_orientation(self, orientation):
            received.append((self, orientation))

    first, second = Recorder(), Recorder()
    group = ListenerGroup(first, second)
    orientations = [Orientation(seconds, 1.0, 0.0, 0.0, 0.0) for seconds in (1.0, 2.0)]
    for orientation in orientations:
        group.on_orientation(orientation)
    assert received == [(listener, orientation) for orientation in orientations for listener in (first, second)]
