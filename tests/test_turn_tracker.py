import pytest

from sources.moyu_protocol import TurnPacket
from sources.turn_tracker import TurnTracker


def packet(count, *turns):
    """turns 由舊到新，最後一個是最新的。"""
    return TurnPacket(count, ((("U", 0.0),) * 5 + turns)[-5:])


@pytest.fixture
def tracker():
    tracker = TurnTracker()
    tracker.synchronize(0)
    return tracker


def names(turns):
    return [notation for notation, _ in turns]


def test_ignores_turns_until_synchronized():
    tracker = TurnTracker()
    assert tracker.accept(packet(1, ("R", 0.1)), 1) == [] and not tracker.is_synchronized


def test_gap_uses_cube_clock_instead_of_arrival_time(tracker):
    first = tracker.accept(packet(1, ("R", 0.0)), 10.0)
    second = tracker.accept(packet(2, ("R", 0.0), ("U", 1.5)), 11.52)
    assert second[0][1] - first[0][1] == pytest.approx(1.5)


def test_repeated_packet_adds_nothing(tracker):
    assert names(tracker.accept(packet(1, ("R", 0.1)), 1)) == ["R"]
    assert tracker.accept(packet(1, ("R", 0.1)), 1.1) == []


def test_up_to_five_turns_are_recovered(tracker):
    turns = [("R", 0.1), ("L", 0.2), ("D", 0.3), ("B'", 0.4), ("F", 0.5)]
    recovered = tracker.accept(packet(5, *turns), 9)
    assert names(recovered) == ["R", "L", "D", "B'", "F"]
    assert recovered[-1][1] == pytest.approx(9)
    assert recovered[4][1] - recovered[3][1] == pytest.approx(0.5)


def test_more_than_five_lost_turns_requires_synchronizing(tracker):
    assert tracker.accept(packet(6, ("R", 0.1)), 1) == []
    assert not tracker.is_synchronized
    tracker.synchronize(6)
    assert names(tracker.accept(packet(7, ("F", 0.1)), 2)) == ["F"]


def test_counter_wraps_around():
    tracker = TurnTracker()
    tracker.synchronize(254)
    assert names(tracker.accept(packet(0, ("R", 0.1), ("U", 0.1)), 1)) == ["R", "U"]


def test_clock_realigns_after_a_long_idle(tracker):
    tracker.accept(packet(1, ("R", 0.0)), 10)
    assert tracker.accept(packet(2, ("U", 0.1)), 70)[0][1] == pytest.approx(70)
    assert tracker.accept(packet(3, ("F", 0.4)), 70.42)[0][1] == pytest.approx(70.4)


@pytest.mark.parametrize("stall", [0, 1.5, 2.5, 10])
def test_a_stalled_connection_does_not_change_the_gaps(tracker, stall):
    """每 0.3 秒轉一步；第 10 步起卡住，恢復時一次送達。"""
    times = []
    for count in range(1, 41):
        arrived_at = 100 + count * 0.3 + 0.05
        if count >= 10:
            arrived_at = max(arrived_at, 103 + stall)
        times += [time for _, time in tracker.accept(packet(count, *[("R", 0.3)] * 5), arrived_at)]
    gaps = [after - before for before, after in zip(times, times[1:])]
    assert len(times) == 40 and gaps == pytest.approx([0.3] * 39)


@pytest.mark.parametrize("reported", [65.535, 66.5 - 65.536])
def test_gap_longer_than_the_field_uses_the_computer_clock(tracker, reported):
    [(_, before)] = tracker.accept(packet(1, ("R", 0.1)), 10)
    after = tracker.accept(packet(3, ("U", reported), ("F", 0.4)), 76.9)
    assert [time - before for _, time in after] == pytest.approx([66.5, 66.9])


def test_a_long_pause_within_the_field_uses_the_cube_clock(tracker):
    [(_, before)] = tracker.accept(packet(1, ("R", 0.1)), 10)
    [(_, after)] = tracker.accept(packet(2, ("U", 50.0)), 62)
    assert after - before == pytest.approx(50)


def test_reconnecting_without_lost_turns_keeps_the_cube_clock(tracker):
    [(_, before)] = tracker.accept(packet(1, ("R", 0.1)), 10)
    tracker.forget()
    assert not tracker.is_synchronized
    tracker.synchronize(1)
    [(_, after)] = tracker.accept(packet(2, ("U", 6.0)), 17.2)       # 這一包晚到 1.2 秒
    assert after - before == pytest.approx(6)


def test_first_gap_after_lost_turns_uses_the_computer_clock(tracker):
    """方塊說的 0.2 秒是和漏掉的那一步比，不是和我們收到的最後一步。"""
    [(_, before)] = tracker.accept(packet(1, ("R", 0.1)), 10)
    assert tracker.accept(packet(11, ("L", 0.1)), 25) == []
    tracker.synchronize(11)
    later = tracker.accept(packet(12, ("U", 0.2)), 29) + tracker.accept(packet(13, ("F", 0.4)), 30)
    assert [time - before for _, time in later] == pytest.approx([19, 19.4])


# ── 把到達時刻換算成轉動用的時間 ──

def test_arrival_time_is_kept_before_any_turn():
    tracker = TurnTracker()
    assert tracker.to_turn_time(12.5) == 12.5
    tracker.synchronize(7)
    assert tracker.to_turn_time(12.5) == 12.5


def test_arrival_time_is_shifted_by_the_delay_of_the_last_turn(tracker):
    tracker.accept(packet(1, ("R", 0.1)), 99.0)
    assert tracker.to_turn_time(99.5) == pytest.approx(99.5)
    tracker.accept(packet(2, ("U", 1.0)), 100.05)                    # 累加時間是 100.00
    assert tracker.to_turn_time(100.55) == pytest.approx(100.5)
    tracker.accept(packet(2, ("U", 1.0)), 100.9)                     # 重複的封包沒有新轉動，不影響換算
    assert tracker.to_turn_time(101.05) == pytest.approx(101.0)


def test_converting_does_not_change_later_turns(tracker):
    tracker.accept(packet(1, ("R", 0.1)), 10)
    tracker.to_turn_time(11)
    assert tracker.accept(packet(2, ("U", 1.5)), 11.6)[0][1] == pytest.approx(11.5)


def test_arrival_time_after_recovering_lost_packets(tracker):
    tracker.accept(packet(1, ("R", 0.1)), 10)
    recovered = tracker.accept(packet(4, ("U", 0.3), ("F", 0.3), ("D", 0.4)), 11.04)
    assert recovered[-1][1] == pytest.approx(11.0)
    assert tracker.to_turn_time(11.14) == pytest.approx(11.1)


def test_arrival_time_across_a_reconnection(tracker):
    tracker.accept(packet(1, ("R", 0.1)), 10)
    tracker.accept(packet(2, ("U", 1.0)), 11.2)                      # 晚到 0.2 秒
    tracker.forget()
    assert tracker.to_turn_time(15.2) == pytest.approx(15)
    tracker.synchronize(9)                                           # 斷線時又轉了幾步
    assert tracker.to_turn_time(16.2) == pytest.approx(16)
    [(_, turned_at)] = tracker.accept(packet(10, ("F", 0.3)), 17.2)
    assert turned_at == pytest.approx(17) and tracker.to_turn_time(17.3) == pytest.approx(17.1)


def test_arrival_time_when_the_first_turn_was_the_late_one(tracker):
    tracker.accept(packet(1, ("R", 0.1)), 10.2)                      # 晚到 0.2 秒，累加時間以它為準
    tracker.accept(packet(2, ("U", 1.0)), 11.0)                      # 準時到，累加時間是 11.2
    assert tracker.to_turn_time(11.5) == pytest.approx(11.7)
