"""提供重播資料給 JavaScript。"""
from __future__ import annotations

from core.history import SolveHistory
from core.solve import Pause, Solve, TimedMove
from core.stages import Stage, split_stages
from ui.payloads import stickers_payload, turn_payload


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
            "turns": [_turn(move) for move in solve.moves],
            "pauses": [_pause(pause) for pause in solve.pauses],
            "stages": [_stage(stage) for stage in split_stages(solve)],
        }


def _summary(solve_id: int, solve: Solve) -> dict:
    return {
        "id": solve_id,
        "solvedAt": solve.solved_at.strftime("%Y-%m-%d %H:%M") if solve.solved_at else "時間不明",
        "seconds": solve.seconds,
        "moveCount": len(solve.moves),
        "pauseCount": len(solve.pauses),
        "tps": solve.tps,
    }


def _turn(move: TimedMove) -> dict:
    return {**turn_payload(move.notation), "seconds": move.seconds}


def _pause(pause: Pause) -> dict:
    return {"startSeconds": pause.start_seconds, "endSeconds": pause.end_seconds}


def _stage(stage: Stage) -> dict:
    return {
        "name": stage.name,
        "startTurn": stage.start_turn,
        "endTurn": stage.end_turn,
        "startSeconds": stage.start_seconds,
        "endSeconds": stage.end_seconds,
        "pausedSeconds": stage.paused_seconds,
        "turningSeconds": stage.turning_seconds,
    }
