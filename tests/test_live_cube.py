import math

import pytest

from core.cube import SOLVED_FACELETS
from core.cube_source import Connection
from core.listener_group import ListenerGroup
from core.live_cube import LiveCube
from core.orientation import Orientation
from tests.orientations import held
from tests.test_front import solving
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


class Holder:
    """扮演拿著方塊的人：每 0.05 秒回報一次方向。"""

    def __init__(self, live):
        self.live, self.time = live, 50.0

    def hold(self, front, *hand_turns, seconds=0.6):
        for _ in range(round(seconds / 0.05)):
            self.time += 0.05
            self.live.on_orientation(held(front, *hand_turns, seconds=self.time))


@pytest.fixture
def aligning(live):
    """已經連上，正在請使用者放平。"""
    live.ask_to_align()
    live.on_connection(Connection.CONNECTED, "")
    return Holder(live)


def front_degrees(live):
    return round(math.degrees(live.state.front)) % 360


def test_alignment_is_asked_only_when_connected_and_the_cube_reports_orientations(live):
    live.on_connection(Connection.CONNECTED, "")
    Holder(live).hold(0)
    assert not live.state.is_aligning and live.state.front is None       # 沒有人要求就不問，也不猜

    live.on_connection(Connection.IDLE, "")
    live.ask_to_align()
    assert not live.state.is_aligning
    live.on_connection(Connection.CONNECTED, "")
    assert not live.state.is_aligning                                    # 沒有陀螺儀的方塊會停在這裡
    Holder(live).hold(0, ("x", 90), seconds=0.05)
    assert live.state.is_aligning


def test_aligned_after_lying_flat_for_half_a_second(aligning, live):
    aligning.hold(70, ("x", 60), seconds=2)
    assert live.state.is_aligning
    aligning.hold(70, seconds=0.45)
    assert live.state.is_aligning and live.state.front is None
    aligning.hold(70, seconds=0.15)
    assert not live.state.is_aligning and live.state.alignments == 1
    assert front_degrees(live) == 70


@pytest.mark.parametrize("turns", [[("x", 20)], [("x", 180)], [("x", -90)]])
def test_not_aligned_while_yellow_is_not_on_top(aligning, live, turns):
    aligning.hold(0, *turns, seconds=3)
    assert live.state.is_aligning and live.state.front is None


def test_not_aligned_while_moving(aligning, live):
    for degrees in range(0, 120, 2):                                     # 一直水平旋轉，每 0.05 秒 2 度
        aligning.hold(degrees, seconds=0.05)
    assert live.state.is_aligning


@pytest.mark.parametrize(["shake", "is_aligned"], [(1, True), (5, False)])
def test_a_slight_shake_is_still(aligning, live, shake, is_aligned):
    aligning.hold(0, ("x", 90))
    for index in range(20):
        aligning.hold(0, ("y", shake * (index % 2)), seconds=0.05)
    assert live.state.is_aligning != is_aligned


def test_picking_it_up_starts_over(aligning, live):
    aligning.hold(0, ("x", 90))
    aligning.hold(0, seconds=0.4)
    aligning.hold(0, ("x", 90), seconds=0.05)
    aligning.hold(0, seconds=0.4)
    assert live.state.is_aligning


@pytest.mark.parametrize("jump", [-40, 0.4, 5])
def test_time_must_be_continuous(aligning, live, jump):
    """藍牙延遲或中斷時，秒數會倒退或跳過一段，那段時間有沒有動過並不知道。"""
    aligning.hold(0, ("x", 90))
    aligning.hold(0, seconds=0.3)
    aligning.time += jump
    aligning.hold(0, seconds=0.3)
    assert live.state.is_aligning
    aligning.hold(0, seconds=0.3)
    assert not live.state.is_aligning


def test_losing_the_connection_starts_over(aligning, live):
    aligning.hold(0, ("x", 90))
    aligning.hold(0, seconds=0.3)
    live.on_connection(Connection.DISCONNECTED, "")
    live.on_connection(Connection.CONNECTED, "")
    aligning.hold(0, seconds=2.9)                                        # 提示再跳出時已經平放，留時間看
    assert live.state.is_aligning
    aligning.hold(0, seconds=0.2)
    assert not live.state.is_aligning


def test_a_cube_already_lying_flat_leaves_time_to_read(aligning, live):
    """按下按鈕時方塊常常就放在桌上，還沒照提示轉過來。"""
    for _ in range(2):
        aligning.hold(160, seconds=2.9)
        assert live.state.is_aligning
        aligning.hold(160, seconds=0.2)
        assert not live.state.is_aligning and front_degrees(live) == 160
        live.ask_to_align()                                              # 沒有動過，再問一次也一樣

    aligning.hold(160, seconds=1)
    aligning.hold(100, ("x", 40), seconds=0.1)                           # 看到提示後拿起來重放
    aligning.hold(70)
    assert front_degrees(live) == 70


def test_asking_again_right_after_aligning_also_leaves_time(aligning, live):
    aligning.hold(160, ("x", 90))
    aligning.hold(160)
    live.ask_to_align()
    aligning.hold(160, seconds=2.9)
    assert live.state.is_aligning


def test_slow_reports_can_still_align(aligning, live):
    """實測兩筆方向最多隔 0.16 秒。"""
    for index in range(8):
        aligning.time += 0.11
        aligning.hold(0, *([("x", 90)] if index == 0 else []), seconds=0.05)
    assert not live.state.is_aligning


def test_sliding_it_on_the_table_counts_as_moving(aligning, live):
    aligning.hold(160, seconds=1)
    aligning.hold(100, seconds=0.05)
    aligning.hold(70)
    assert front_degrees(live) == 70


def test_skipping_keeps_the_previous_front(aligning, live):
    live.skip_alignment()
    aligning.hold(70)
    assert not live.state.is_aligning and live.state.front is None

    live.ask_to_align()
    aligning.hold(70, ("x", 90))
    aligning.hold(70)
    live.ask_to_align()
    aligning.hold(120, ("x", 40))
    live.skip_alignment()
    aligning.hold(120)
    assert front_degrees(live) == 70 and live.state.alignments == 1


def test_reconnecting_asks_again_only_if_it_was_not_finished(aligning, live):
    aligning.hold(0, ("x", 90))
    live.on_connection(Connection.DISCONNECTED, "")
    assert not live.state.is_aligning and live.state.orientation is None
    live.on_connection(Connection.CONNECTED, "")
    aligning.hold(0, ("x", 90))
    assert live.state.is_aligning
    aligning.hold(70)

    live.on_connection(Connection.DISCONNECTED, "")
    live.on_connection(Connection.CONNECTED, "")
    aligning.hold(120)
    assert not live.state.is_aligning and front_degrees(live) == 70


def test_front_follows_each_finished_solve(aligning, live):
    aligning.hold(70, ("x", 90))
    live.align_to(solving(100))
    assert abs(front_degrees(live) - 100) < 5
    assert not live.state.is_aligning and live.state.alignments == 0     # 關掉提示，但不說「已對齊」

    before = live.state.front
    live.ask_to_align()
    live.align_to(())                                                    # 推算不出來
    assert live.state.front == before and live.state.is_aligning


def test_a_new_state_does_not_change_the_front(aligning, live):
    aligning.hold(70, ("x", 90))
    aligning.hold(70)
    live.on_state(SOLVED_FACELETS)
    assert front_degrees(live) == 70 and not live.state.is_aligning


def test_api_connecting_asks_to_align(live):
    source = FakeSource()
    api = LiveApi(live, source, live)
    api.connect()
    source.listener.on_connection(Connection.CONNECTED, "")
    holder = Holder(live)
    before = api.get_update(0, 0)["alignment"]
    assert before == {"isAsking": False, "canAsk": False, "count": 0}
    holder.hold(0, ("x", 90))
    asking = api.get_update(0, 0)
    assert asking["alignment"] == {"isAsking": True, "canAsk": True, "count": 0}
    assert asking["rotation"] is None                                    # 還沒對齊，用固定角度
    holder.hold(70)
    aligned = api.get_update(0, 0)
    assert aligned["alignment"] == {"isAsking": False, "canAsk": True, "count": 1}
    assert aligned["rotation"] == pytest.approx([0, 0, 1, 0], abs=0.001) \
        or aligned["rotation"] == pytest.approx([0, 0, -1, 0], abs=0.001)

    api.align()
    assert api.get_update(0, 0)["alignment"]["isAsking"]
    api.skip_alignment()
    assert not api.get_update(0, 0)["alignment"]["isAsking"]

    api.disconnect()
    stopped = api.get_update(0, 0)
    assert stopped["rotation"] is None and not stopped["alignment"]["canAsk"]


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
