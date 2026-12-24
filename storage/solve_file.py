"""讀寫 JSONL 解題紀錄（每行一次解題）。"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from core.cube import Cube, parse_turn
from core.solve import Solve, TimedMove


def load_solves(path: Path) -> tuple[list[Solve], list[str]]:
    """回傳（讀到的紀錄, 問題說明）。一行壞掉不該讓其他紀錄也看不到，所以跳過並回報。"""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as error:
        return [], [f"無法讀取 {path.name}：{error}"]

    solves, problems = [], []
    for number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        try:
            solves.append(_parse_solve(line))
        except (ValueError, TypeError, KeyError) as error:
            problems.append(f"第 {number} 行無法使用，已跳過（{type(error).__name__}：{error}）")
    return solves, problems


def append_solve(path: Path, solve: Solve) -> None:
    """加到檔案最後一行。格式與原型相同，舊紀錄和新紀錄才能放在一起。"""
    record = {
        "version": 1,
        "wall_time": solve.solved_at.isoformat() if solve.solved_at else None,
        "seconds": solve.seconds,
        "moves": len(solve.moves),
        "pauses": [pause.seconds for pause in solve.pauses],
        "move_log": [[move.notation, move.seconds] for move in solve.moves],
        "scramble": solve.scramble,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as file:
        file.write(json.dumps(record, ensure_ascii=False) + "\n")


def _parse_solve(line: str) -> Solve:
    record = json.loads(line)
    solved_at = record["wall_time"]
    solve = Solve(
        solved_at=None if solved_at is None else datetime.fromisoformat(solved_at),
        scramble=record["scramble"],
        moves=tuple(TimedMove(notation, seconds) for notation, seconds in record["move_log"]),
    )
    # 在入口就檢查內容，後面的程式便能放心使用
    Cube(solve.scramble)
    for move in solve.moves:
        parse_turn(move.notation)
    return solve
