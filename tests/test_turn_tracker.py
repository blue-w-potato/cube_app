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
