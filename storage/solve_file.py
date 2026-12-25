"""讀寫 JSONL 解題紀錄（每行一次解題）。"""
from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from threading import Lock

from core.cube import Cube, parse_turn
from core.solve import Solve, TimedMove

_write_lock = Lock()      # 存檔在藍牙執行緒、刪除在畫面執行緒；同時改檔案會互相蓋掉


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
    with _write_lock:
        _append_line(path, json.dumps(record, ensure_ascii=False))


def delete_solve(path: Path, solve: Solve) -> None:
    """刪除一筆，並把它留在同資料夾的 deleted.jsonl。檔案裡沒有這筆時什麼都不做。"""
    with _write_lock:
        lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        index = next((index for index, line in enumerate(lines) if _is_same(line, solve)), None)
        if index is None:
            return
        deleted = lines.pop(index)
        # 先寫好新的內容再一次取代，中途失敗時原本的檔案還是完整的
        replacement = path.with_suffix(".tmp")
        replacement.write_text("".join(line + "\n" for line in lines), encoding="utf-8", newline="\n")
        _append_line(path.with_name("deleted.jsonl"), deleted)
        os.replace(replacement, path)


def _append_line(path: Path, line: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as file:
        file.write(line + "\n")


def _is_same(line: str, solve: Solve) -> bool:
    try:
        return _parse_solve(line) == solve
    except (ValueError, TypeError, KeyError):
        return False                                   # 讀不懂的行原樣保留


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
