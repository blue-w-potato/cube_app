from datetime import datetime

import pytest

from core.cube import SOLVED_FACELETS, Cube, parse_turn
from core.cube_source import Connection
from core.orientation import Orientation
from core.session import Phase, SolveSession
from tests.test_scramble import quarter_turns

NOW = datetime(2026, 12, 24, 20, 0)


class Player:
    """扮演使用者與方塊：照提示打亂、倒著轉回去，並記得實際的樣子。"""

    def __init__(self, record=None):
        self.recorded = []
        self.session = SolveSession(record or self.recorded.append, now=lambda: NOW, clock=lambda: self.clock)
        self.cube, self.turned, self.time = Cube(), [], 100.0
        self.clock = 0.0                             # 電腦的時鐘，和方塊的時間無關

    @property
    def progress(self):
        return self.session.progress

    def connect(self):
        self.session.on_state(self.cube.facelets())

    def turn(self, notation, gap=0.5):
        self.time += gap
        self.cube.turn(parse_turn(notation))
        self.turned.append(notation)
        self.session.on_turn(notation, self.time)

    def orient(self, gap=0.05, w=1.0):
        self.time += gap
        self.session.on_orientation(Orientation(self.time, w, 0.0, 0.0, 0.0))

    def scramble(self):
        while self.progress.phase is Phase.SCRAMBLING:
            for turn in quarter_turns(self.progress.next_turn):
                self.turn(turn)

    def undo_all(self, keep=0):
        while len(self.turned) > keep:
            turn = self.turned[-1]
            self.turn(turn[0] if turn.endswith("'") else turn + "'")
            del self.turned[-2:]


@pytest.fixture
def player():
    player = Player()
    player.connect()
    return player


def test_waits_until_the_cube_is_known():
    player = Player()
    assert player.progress.phase is Phase.WAITING
    player.session.on_turn("R", 1)
    player.session.restart()
    assert player.progress.phase is Phase.WAITING


def test_full_solve(player):
    assert player.progress.phase is Phase.SCRAMBLING and len(player.progress.steps) == 20
    player.scramble()
    assert player.progress.phase is Phase.READY
    scrambled, count = player.cube.facelets(), len(player.turned)
    player.time += 15                                # 觀察多久都不算時間
    player.undo_all(keep=1)
    assert player.progress.phase is Phase.SOLVING and player.recorded == []
    player.undo_all()

    [solve] = player.recorded
    assert solve.scramble == scrambled and solve.solved_at == NOW
    assert len(solve.moves) == count
    assert solve.seconds == pytest.approx((count - 1) * 0.5)
    assert player.progress.last_solve is solve
    assert player.progress.phase is Phase.SCRAMBLING and not any(player.progress.done)


def test_ten_solves_in_a_row(player):
    for _ in range(10):
        player.scramble()
        player.undo_all()
    assert len(player.recorded) == 10
    assert len({solve.scramble for solve in player.recorded}) == 10


@pytest.mark.parametrize("turns", [0, 7])
def test_cancel_then_continue_from_where_the_cube_is(player, turns):
    player.scramble()
    for turn in ["R", "U", "F"] * 3:
        if turns:
            player.turn(turn)
            turns -= 1
    player.session.restart()
    assert player.progress.phase is Phase.SCRAMBLING and player.recorded == []
    player.scramble()
    assert player.progress.phase is Phase.READY
    player.undo_all()
    assert len(player.recorded) == 1


def test_new_scramble_while_scrambling(player):
    first = player.progress.steps
    player.session.restart()
    assert player.progress.steps != first


def test_same_state_does_not_interrupt(player):
    player.scramble()
    player.undo_all(keep=5)
    player.connect()                                 # 斷線又重連，但沒有漏掉轉動
    assert player.progress.phase is Phase.SOLVING
    player.undo_all()
    assert len(player.recorded) == 1


def test_lost_turns_cancel_the_solve_and_say_why(player):
    player.scramble()
    player.undo_all(keep=5)
    player.cube.turn(parse_turn("R"))                # 這一步沒有被通知
    player.connect()
    assert player.progress.phase is Phase.SCRAMBLING
    assert "不計" in player.progress.notice and player.recorded == []
    player.scramble()
    assert player.progress.notice == ""              # 開始下一次後，舊的說明就該消失


def test_lost_turns_while_scrambling_gives_a_new_scramble(player):
    first = player.progress.steps
    player.cube.turn(parse_turn("R"))
    player.connect()
    assert player.progress.steps != first and player.progress.notice == ""


def test_save_failure_is_reported_but_the_result_is_kept():
    def fail(solve):
        raise OSError("磁碟已滿")
    player = Player(fail)
    player.connect()
    player.scramble()
    player.undo_all()
    assert "磁碟已滿" in player.progress.notice
    assert player.progress.last_solve and player.progress.phase is Phase.SCRAMBLING


def test_clock_adjustment_never_makes_time_go_backwards(player):
    player.scramble()
    player.undo_all(keep=3)
    player.time -= 5                                 # 重新對齊時鐘時可能倒退
    player.undo_all()
    times = [move.seconds for move in player.recorded[0].moves]
    assert times == sorted(times)




@pytest.mark.parametrize("solve_turns", [0, 6])
def test_solving_by_hand_after_cancel_gives_a_new_scramble(player, solve_turns):
    player.scramble()
    for turn in ["R", "U", "F", "L", "D", "B"][:solve_turns]:
        player.turn(turn)
    player.session.restart()
    before = player.progress.steps
    player.undo_all()                                # 不照提示，自己還原
    assert player.cube.is_solved()
    assert player.progress.phase is Phase.SCRAMBLING and player.recorded == []
    assert player.progress.steps != before
    assert "已還原" in player.progress.notice           # 公式突然換掉，要讓使用者知道原因
    assert not player.progress.is_correction and player.progress.next_turn == player.progress.steps[0]

    player.connect()                                 # 之後再按重新同步或設為已還原也一樣
    assert not player.progress.is_correction
    player.scramble()
    assert player.progress.phase is Phase.READY and player.progress.notice == ""
    player.undo_all()
    assert len(player.recorded) == 1


def test_going_back_to_solved_keeps_a_scramble_that_started_there(player):
    before = player.progress.steps
    player.turn("R")
    player.turn("R'")
    assert player.cube.is_solved() and player.progress.steps == before


def test_stopping_the_connection_while_solving_discards_the_solve(player):
    player.scramble()
    player.turn("R")
    player.session.on_connection(Connection.DISCONNECTED, "")
    assert player.progress.phase is Phase.SOLVING      # 可能很快就重新連上
    player.session.on_connection(Connection.IDLE, "")
    assert player.progress.phase is Phase.SCRAMBLING and "不計" in player.progress.notice
    player.undo_all()
    assert player.recorded == []


def test_stopping_the_connection_before_the_first_turn_changes_nothing(player):
    player.scramble()
    player.session.on_connection(Connection.IDLE, "")
    player.connect()
    assert player.progress.phase is Phase.READY


def test_mark_solved_after_solving_another_way_starts_over(player):
    """上油時亂轉，再走別條路還原：方塊好了，但流程還記得轉錯的步驟。"""
    for _ in range(6):                               # 重複六次剛好回到還原
        for turn in ["R", "U", "R'", "U'"]:
            player.turn(turn)
    assert player.cube.is_solved() and player.progress.is_correction
    before = player.progress.steps

    player.session.on_state(SOLVED_FACELETS)         # 按下「設為已還原」
    assert player.progress.steps != before and "已還原" in player.progress.notice
    assert not player.progress.is_correction and player.progress.next_turn == player.progress.steps[0]
    player.turned.clear()
    player.scramble()
    assert player.progress.phase is Phase.READY and player.progress.notice == ""
    player.undo_all()
    assert len(player.recorded) == 1


OPPOSITE = {"U": "D", "D": "U", "R": "L", "L": "R", "F": "B", "B": "F"}
BESIDE = {"U": "R", "D": "R", "R": "F", "L": "F", "F": "U", "B": "U"}


@pytest.mark.parametrize("wrong_face", [OPPOSITE, BESIDE], ids=["對面", "旁邊"])
def test_resynchronize_after_wrong_turns_starts_from_the_current_look(player, wrong_face):
    # 轉錯對面時，畫面會先提示原本該做的那一步
    face = wrong_face[player.progress.next_turn[0]]
    while player.progress.steps[1][0] == face:       # 剛好是第二步就不算轉錯，換一組
        player.session.restart()
        face = wrong_face[player.progress.next_turn[0]]
    player.turn(face)
    player.connect()                                 # 按下「重新同步」，方塊回報現在的樣子
    assert not player.progress.is_correction and "現在的樣子" in player.progress.notice
    player.scramble()
    ready = player.cube.facelets()
    player.undo_all()
    assert [solve.scramble for solve in player.recorded] == [ready]


def test_resynchronize_keeps_correct_progress(player):
    for turn in quarter_turns(player.progress.next_turn):
        player.turn(turn)
    before = player.progress
    player.connect()
    assert before.done[0] and player.progress == before
    player.scramble()
    player.undo_all(keep=3)
    before = player.progress
    player.connect()
    assert before.phase is Phase.SOLVING and player.progress == before


def test_timer_starts_from_the_computer_clock(player):
    """方塊的時間只用來算間隔；和電腦的時鐘差多少，都不影響計時器的起點。"""
    player.scramble()
    player.clock = 5000.0
    player.undo_all(keep=1)
    assert player.progress.started_at == 5000.0
    player.clock = 5999.0
    player.undo_all()
    [solve] = player.recorded
    assert player.progress.started_at is None and solve.seconds == pytest.approx((len(solve.moves) - 1) * 0.5)


def orientation_times(solve):
    return [orientation.seconds for orientation in solve.orientations]


def test_orientations_are_kept_from_one_second_before_the_first_turn(player):
    player.scramble()
    for _ in range(12):
        player.orient(gap=0.25, w=0.2)               # 等待 3 秒，只有最後 1 秒有用
    player.turn("R", gap=0.25)
    player.orient(gap=0.25, w=0.3)
    player.undo_all()

    [solve] = player.recorded                        # 完成的當下就有，不等後面的資料
    assert orientation_times(solve) == pytest.approx([-1, -0.75, -0.5, -0.25, 0.25])
    assert [orientation.w for orientation in solve.orientations] == [0.2] * 4 + [0.3]


def test_old_orientations_do_not_pile_up_while_waiting(player):
    player.scramble()
    for _ in range(1000):
        player.orient()
    assert len(player.session._orientations) <= 21


def test_orientations_before_a_reconnection_are_dropped_when_too_old(player):
    player.scramble()
    player.orient(w=0.1)
    player.session.on_connection(Connection.DISCONNECTED, "")
    player.time += 10
    player.connect()
    assert player.progress.phase is Phase.READY
    player.turn("R", gap=0)                          # 重連後還沒收到方向就開始轉
    player.orient(w=0.2)
    player.undo_all()
    assert [orientation.w for orientation in player.recorded[0].orientations] == [0.2]


def test_orientation_times_never_go_backwards(player):
    player.scramble()
    player.turn("R")
    player.orient(gap=0.5)
    player.orient(gap=-0.25)                         # 藍牙卡住後，換算的時間可能倒退
    player.orient(gap=0.5)
    player.undo_all()
    assert orientation_times(player.recorded[0]) == pytest.approx([0.5, 0.5, 0.75])


def lose_a_turn(player):
    player.cube.turn(parse_turn("R"))                # 這一步沒有被通知
    player.turned.append("R")
    player.connect()


@pytest.mark.parametrize("discard", [
    lambda player: player.session.restart(),
    lambda player: player.session.on_connection(Connection.IDLE, ""),
    lose_a_turn,
], ids=["取消", "停止連線", "漏掉轉動"])
def test_orientations_of_a_discarded_solve_are_dropped(player, discard):
    player.scramble()
    player.turn("U")
    player.orient(w=0.1)
    discard(player)
    assert player.progress.phase is Phase.SCRAMBLING and not player.session._orientations
    player.scramble()
    player.orient(w=0.2)
    player.undo_all()
    assert [orientation.w for orientation in player.recorded[0].orientations] == [0.2]


def test_a_short_disconnection_keeps_the_orientations_of_the_solve(player):
    player.scramble()
    player.turn("R")
    player.orient(w=0.1)
    player.session.on_connection(Connection.DISCONNECTED, "")
    player.time += 5
    player.connect()
    player.orient(w=0.2)
    player.undo_all()
    assert [orientation.w for orientation in player.recorded[0].orientations] == [0.1, 0.2]


def test_orientations_do_not_change_the_timing(player):
    player.session.on_orientation(Orientation(1.0, 1.0, 0.0, 0.0, 0.0))
    player.scramble()
    count = len(player.turned)
    player.orient(gap=3)
    assert player.progress.phase is Phase.READY and player.progress.started_at is None
    player.undo_all()
    [solve] = player.recorded
    assert len(solve.moves) == count and solve.seconds == pytest.approx((count - 1) * 0.5)


def test_solve_without_a_gyroscope_has_no_orientations(player):
    player.scramble()
    player.undo_all()
    assert player.recorded[0].orientations == ()


def test_orientations_while_scrambling_are_not_collected(player):
    while player.progress.phase is Phase.SCRAMBLING:
        for turn in quarter_turns(player.progress.next_turn):
            player.orient(w=0.1)
            player.turn(turn, gap=0.05)
    player.orient(w=0.2)
    player.undo_all()                                # 打亂完 0.55 秒就開始，打亂中的方向也在 1 秒內
    assert [orientation.w for orientation in player.recorded[0].orientations] == [0.2]
