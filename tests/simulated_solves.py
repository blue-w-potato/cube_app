"""產生測試與截圖用的模擬紀錄。步驟像真人一樣依序完成各階段，但不是任何人的成績。"""
from datetime import datetime, timedelta
from random import Random

from core.cube import Cube, Turn, parse_turn
from core.solve import Solve, TimedMove

SUNE = ["R", "U", "R'", "U", "R", "U2", "R'"]   # 一個 OLL 公式
T_PERM = ["R", "U", "R'", "U'", "R'", "F", "R2", "U'", "R'", "U'", "R", "U", "R'", "F'"]
_PAIRS = [["R", "U", "R'"], ["L'", "U'", "L"], ["L", "U", "L'"], ["R'", "U'", "R"]]      # 各放好一組 F2L


def solve_by(moves, times=None, solved_at=None):
    """倒著轉解法，得到剛好能被這串步驟解開的起始狀態。"""
    cube = Cube()
    for notation in reversed(moves):
        turn = parse_turn(notation)
        cube.turn(Turn(turn.axis, turn.layers, -turn.quarter_turns))
    times = times or range(len(moves))
    return Solve(solved_at, cube.facelets(), tuple(map(TimedMove, moves, times)))


def crossing_solve():
    """F2L 最後的 R' 和 OLL 開頭的 R' 連成半轉。每次轉動間隔 0.4 秒，兩組半轉間隔 0.1 秒。"""
    moves = ["D", "R", "U", "R'", "R'", "U'", "R", "U'", "R'", "U", "U", "R"]
    return solve_by(moves, [0, 0.4, 0.8, 1.2, 1.3, 1.7, 2.0, 2.4, 2.8, 3.2, 3.3, 3.7])


def simulated_solves(count, seed=1):
    random = Random(seed)
    start = datetime(2026, 1, 1, 20, 0)
    return [_simulate(random, start + timedelta(minutes=index)) for index in range(count)]


def _simulate(random, solved_at):
    moves = ["D", "L'", "B", random.choice(["R", "R'"]), "D'", "F"]                     # 十字
    for pair in random.sample(_PAIRS, len(_PAIRS)):
        moves += [random.choice(["U", "U'", "U2"]), *pair]
    moves += [random.choice(["U", "U'"]), *SUNE, *T_PERM]
    # 真方塊把 180 度回報成兩次轉動
    moves = [turn for move in moves for turn in ([move[0]] * 2 if move.endswith("2") else [move])]

    pace, now, times = random.uniform(0.2, 0.36), 0.0, [0.0]
    for _ in moves[1:]:
        is_thinking = random.random() < 0.08
        now += random.uniform(0.85, 1.8) if is_thinking else pace * random.uniform(0.6, 1.4)
        times.append(round(now, 3))
    return solve_by(moves, times, solved_at)
