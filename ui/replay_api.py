"""提供重播資料給 JavaScript。"""
from __future__ import annotations

from core.cube import parse_turn
from core.front import find_front
from core.history import SolveHistory
from core.solve import Pause, Solve
from core.stages import Stage, split_stages
from core.steps import Step
from ui.payloads import stickers_payload, turn_payload
from ui.view_rotation import view_rotation


class ReplayApi:
    """公開的方法會被 pywebview 開放給網頁呼叫，因此回傳值都必須能轉成 JSON。"""

    def __init__(self, history: SolveHistory, problems: list[str]):
        self._history = history
        self._problems = problems

    def get_history(self) -> dict:
        """清單用的摘要，最新的在前，沒有日期的放最後。"""
        newest_first = sorted(
            self._history.items,
            key=lambda item: item[1].solved_at.timestamp() if item[1].solved_at else float("-inf"),
            reverse=True,
        )
        return {
            "solves": [_summary(solve_id, solve) for solve_id, solve in newest_first],
            "problems": self._problems,
        }

    def get_replay(self, solve_id: int) -> dict:
        solve = self._history.get(solve_id)
        return {
            "stickers": stickers_payload(solve.scramble),
            "steps": [_step(step) for step in solve.steps],
            "tps": solve.tps,
            "pauses": [_pause(pause) for pause in solve.pauses],
            "stages": [_stage(stage) for stage in split_stages(solve)],
            "rotations": _rotations(solve),
        }


def _summary(solve_id: int, solve: Solve) -> dict:
    return {
        "id": solve_id,
        "solvedAt": solve.solved_at.strftime("%Y-%m-%d %H:%M") if solve.solved_at else "時間不明",
        "seconds": solve.seconds,
        "stepCount": len(solve.steps),
        "pauseCount": len(solve.pauses),
        "tps": solve.tps,
    }


def _rotations(solve: Solve) -> list[list[float]]:
    """每一筆是 [秒, x, y, z, w]。沒有方向資料或推算不出正面時是空的。"""
    front = find_front(solve.orientations)
    if front is None:
        return []
    return [[orientation.seconds, *view_rotation(orientation, front)] for orientation in solve.orientations]


def _step(step: Step) -> dict:
    payload = turn_payload(step.notation)
    # R' R' 也叫 R2，但畫面要照實際的方向轉，所以由每次轉動相加
    quarter_turns = sum(parse_turn(turn.notation).quarter_turns for turn in step.turns)
    return {**payload, "quarterTurns": quarter_turns, "seconds": step.seconds}


def _pause(pause: Pause) -> dict:
    return {"startSeconds": pause.start_seconds, "endSeconds": pause.end_seconds}


def _stage(stage: Stage) -> dict:
    return {
        "name": stage.name,
        "startStep": stage.start_step,
        "endStep": stage.end_step,
        "isSkipped": stage.is_skipped,
        "startSeconds": stage.start_seconds,
        "endSeconds": stage.end_seconds,
        "pausedSeconds": stage.paused_seconds,
        "turningSeconds": stage.turning_seconds,
    }
