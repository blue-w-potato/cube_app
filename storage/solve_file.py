"""讀寫 JSONL 解題紀錄（每行一次解題）。"""
from __future__ import annotations

import json
import math
import os
from datetime import datetime
from itertools import starmap
from pathlib import Path
from threading import Lock

from core.cube import Cube, parse_turn
from core.orientation import Orientation
from core.solve import Solve, TimedMove

_LENGTH_TOLERANCE = 0.01      # 方向的四元數長度應該是 1，存檔時有四捨五入

_write_lock = Lock()      # 存檔在藍牙執行緒、刪除在畫面執行緒；同時改檔案會互相蓋掉


def load_solves(path: Path) -> tuple[list[Solve], list[str]]:
    """回傳（讀到的紀錄, 問題說明）。一行壞掉不該讓其他紀錄也看不到，所以跳過並回報。"""
    try:
        lines = path.read_bytes().splitlines()          # 逐行解碼，壞掉的位元組才只影響那一行
    except OSError as error:
        return [], [f"無法讀取 {path.name}：{error}"]

    solves, problems = [], []
    for number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        try:
            solves.append(_parse_solve(line, with_orientations=True))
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
    if solve.orientations:
        record["orientations"] = [
            [round(each.seconds, 3), *(round(value, 4) for value in (each.w, each.x, each.y, each.z))]
            for each in solve.orientations]
    with _write_lock:
        _append_line(path, json.dumps(record, ensure_ascii=False).encode("utf-8"))


def delete_solve(path: Path, solve: Solve) -> None:
    """刪除一筆，並把它留在同資料夾的 deleted.jsonl。檔案裡沒有這筆時什麼都不做。"""
    with _write_lock:
        lines = path.read_bytes().splitlines(keepends=True) if path.exists() else []
        index = next((index for index, line in enumerate(lines) if _is_same(line, solve)), None)
        if index is None:
            return
        deleted = lines.pop(index)
        # 先寫好新的內容再一次取代，中途失敗時原本的檔案還是完整的
        replacement = path.with_suffix(".tmp")
        replacement.write_bytes(b"".join(lines))
        _append_line(path.with_name("deleted.jsonl"), deleted.rstrip(b"\r\n"))
        os.replace(replacement, path)


def _append_line(path: Path, line: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as file:
        # 上次可能只寫到一半；先換行，這一筆才不會和它黏在一起
        if file.tell() > 0:
            file.seek(-1, os.SEEK_END)
            if file.read(1) != b"\n":
                line = b"\n" + line
        file.write(line + b"\n")                        # 附加模式一定寫在最後


def _is_same(line: bytes, solve: Solve) -> bool:
    try:
        return _parse_solve(line) == solve
    except (ValueError, TypeError, KeyError):
        return False                                   # 讀不懂的行原樣保留


def _parse_solve(line: bytes, with_orientations: bool = False) -> Solve:
    """方向不影響兩筆是否相同，只是要比對時不必花時間讀。"""
    record = json.loads(line.decode("utf-8"))
    solved_at = record["wall_time"]
    solve = Solve(
        solved_at=None if solved_at is None else datetime.fromisoformat(solved_at),
        scramble=record["scramble"],
        moves=tuple(TimedMove(notation, seconds) for notation, seconds in record["move_log"]),
        orientations=_parse_orientations(record.get("orientations", [])) if with_orientations else (),
    )
    # 在入口就檢查內容，後面的程式便能放心使用
    Cube(solve.scramble)
    for move in solve.moves:
        parse_turn(move.notation)
    return solve


def _parse_orientations(rows) -> tuple[Orientation, ...]:
    """方向只影響重播的角度，內容不對時當作沒有，紀錄仍然可以使用。

    一筆紀錄有數百個方向，所以整欄一起檢查，讀檔才不會變慢。
    """
    if not rows:
        return ()
    try:
        seconds, w, x, y, z = zip(*rows, strict=True)
        lengths = [*map(math.hypot, w, x, y, z)]
        is_valid = (
            all(map(math.isfinite, (*seconds, *lengths))) and list(seconds) == sorted(seconds)
            and 1 - _LENGTH_TOLERANCE <= min(lengths) and max(lengths) <= 1 + _LENGTH_TOLERANCE)
        return tuple(starmap(Orientation, rows)) if is_valid else ()
    except (TypeError, ValueError, OverflowError):
        return ()
