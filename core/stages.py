"""把一次解題切成七個階段（CFOP 解法）。

只看方塊「變成什麼樣子」，不看用了什麼公式，所以用好幾個公式湊出來的也能正確切開。
"""
from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

from core.cube import FACE_NORMALS, Cube, Vector, parse_turn
from core.solve import Solve

STAGE_NAMES = ("十字", "F2L 1", "F2L 2", "F2L 3", "F2L 4", "OLL", "PLL")

# 「完成到第幾個階段」的編號，和 STAGE_NAMES 的順序相同；0 代表十字還沒完成
_CROSS, _F2L, _OLL = 1, 5, 6


@dataclass(frozen=True)
class Stage:
    name: str
    start_turn: int            # 從第幾次轉動之後開始
    end_turn: int              # 到第幾次轉動為止
    start_step: int            # 換算成步；跨越兩階段的半轉算前一階段
    end_step: int
    start_seconds: float
    end_seconds: float
    paused_seconds: float

    @property
    def is_skipped(self) -> bool:
        """完成前一階段時，這一階段也同時完成了。"""
        return self.start_turn == self.end_turn

    @property
    def seconds(self) -> float:
        return self.end_seconds - self.start_seconds

    @property
    def turning_seconds(self) -> float:
        return self.seconds - self.paused_seconds


def split_stages(solve: Solve) -> tuple[Stage, ...]:
    """切成七個階段；沒有解完的紀錄無法判斷，回傳空的。"""
    states = list(_states(solve))
    if not states[-1].is_solved():
        return ()

    progress_by_face = _progress_by_face(states)
    # 從十字到 F2L 一路領先的那一面就是底面，因此十字用哪個顏色都可以。
    # 不能只比 F2L：最後一層整個跳過時，旁邊的面會早一次轉動看起來像完成了
    progress = min(progress_by_face.values(), key=lambda progress: sum(
        _first_reach(progress, number) for number in range(_CROSS, _F2L + 1)))

    # 取「第一次達成」：最後一層的公式會暫時拆開 F2L，不能因此把切點往後延
    ends = [_first_reach(progress, number) for number in range(_CROSS, _OLL + 1)]
    ends.append(len(solve.moves))
    starts = [0, *ends[:-1]]
    first_turns = [step.first_turn for step in solve.steps]
    return tuple(_build_stage(solve, first_turns, *stage) for stage in zip(STAGE_NAMES, starts, ends, strict=True))


def _states(solve: Solve) -> Iterator[Cube]:
    """依序產生打亂後，以及每次轉動之後的方塊。"""
    cube = Cube(solve.scramble)
    yield cube
    for move in solve.moves:
        cube = Cube(cube.facelets())
        cube.turn(parse_turn(move.notation))
        yield cube


def _build_stage(solve: Solve, first_turns: list[int], name: str, start_turn: int, end_turn: int) -> Stage:
    def finished_at(turn_count: int) -> float:
        return solve.moves[turn_count - 1].seconds if turn_count else 0.0

    def steps_until(turn_count: int) -> int:
        """切點落在半轉中間時，等那一步轉完；取最後轉完的，是因為半轉可能夾著對面的步。"""
        return max((number for number, first_turn in enumerate(first_turns, 1) if first_turn <= turn_count), default=0)

    return Stage(
        name, start_turn, end_turn, steps_until(start_turn), steps_until(end_turn),
        finished_at(start_turn), finished_at(end_turn),
        paused_seconds=sum(
            pause.seconds for pause in solve.pauses if start_turn <= pause.before_turn < end_turn),
    )


def _progress_by_face(states: list[Cube]) -> dict[str, list[int]]:
    """假設每一面都可能是底面，各自算出每個時刻完成到第幾階段。"""
    progress = {face: [] for face in FACE_NORMALS}
    for cube in states:
        stickers = cube.stickers()
        misplaced = {position for position, normal, color in stickers if FACE_NORMALS[color] != normal}
        for face, bottom in FACE_NORMALS.items():
            progress[face].append(_stages_done(stickers, misplaced, bottom))
    return progress


def _stages_done(stickers: list, misplaced: set[Vector], bottom: Vector) -> int:
    edges, corners = _BOTTOM_PIECES[bottom]
    if any(edge in misplaced for edge in edges):
        return 0
    pairs = sum(corner not in misplaced and _above(corner, bottom) not in misplaced for corner in corners)
    if pairs < len(corners):
        return _CROSS + pairs
    top = tuple(-value for value in bottom)
    top_colors = {color for _, normal, color in stickers if normal == top}
    return _OLL if len(top_colors) == 1 else _F2L


def _first_reach(progress: list[int], number: int) -> int:
    """第一次完成第 number 個階段時，轉了幾次。"""
    return next(turn_count for turn_count, done in enumerate(progress) if done >= number)


def _above(corner: Vector, bottom: Vector) -> Vector:
    """角塊正上方、中間層的邊塊位置；兩者合起來就是一組 F2L。"""
    return tuple(value - down for value, down in zip(corner, bottom))


def _pieces_of(bottom: Vector) -> tuple[list[Vector], list[Vector]]:
    """底面那一層的（四個邊塊、四個角塊）位置。"""
    axis = next(index for index, value in enumerate(bottom) if value)
    layer = {position for position, _, _ in Cube().stickers() if position[axis] == bottom[axis]}
    # 座標有幾個不是 0，就是有幾面顏色：兩面是邊塊，三面是角塊
    return ([p for p in layer if p.count(0) == 1], [p for p in layer if p.count(0) == 0])


_BOTTOM_PIECES = {bottom: _pieces_of(bottom) for bottom in FACE_NORMALS.values()}
