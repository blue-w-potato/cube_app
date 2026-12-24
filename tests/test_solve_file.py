import json

import pytest

from core.cube import SOLVED_FACELETS, Cube, parse_turn
from storage.solve_file import append_solve, load_solves

GOOD = {
    "wall_time": "2026-12-03T10:23:30", "seconds": 1.0, "moves": 2, "pauses": [99],
    "move_log": [["R", 0.0], ["R'", 1.0]], "scramble": SOLVED_FACELETS,
}


def write(tmp_path, *lines):
    path = tmp_path / "紀錄.jsonl"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def test_loads_a_solve_and_recomputes_pauses(tmp_path):
    solves, problems = load_solves(write(tmp_path, json.dumps(GOOD)))
    assert problems == []
    assert [p.seconds for p in solves[0].pauses] == [1.0]    # 不採用檔案裡的 99
    assert solves[0].solved_at.day == 3


def test_missing_wall_time_is_allowed(tmp_path):
    solves, problems = load_solves(write(tmp_path, json.dumps({**GOOD, "wall_time": None})))
    assert solves[0].solved_at is None and problems == []


@pytest.mark.parametrize("bad_line", [
    "不是 JSON", "[]", "{}", "null",
    json.dumps({**GOOD, "move_log": []}),
    json.dumps({**GOOD, "move_log": None}),
    json.dumps({**GOOD, "move_log": [["Q", 0]]}),
    json.dumps({**GOOD, "move_log": [["R", "零"]]}),
    json.dumps({**GOOD, "move_log": [["R"]]}),
    json.dumps({**GOOD, "scramble": "UUU"}),
    json.dumps({**GOOD, "wall_time": "昨天"}),
])
def test_bad_line_is_skipped_and_reported(tmp_path, bad_line):
    solves, problems = load_solves(write(tmp_path, json.dumps(GOOD), bad_line, "", json.dumps(GOOD)))
    assert len(solves) == 2
    assert len(problems) == 1 and "第 2 行" in problems[0]


def test_appended_solves_can_be_loaded_again(tmp_path, sample_path):
    path = tmp_path / "新資料夾" / "solves.jsonl"
    originals = load_solves(sample_path)[0][:3]
    for solve in originals:
        append_solve(path, solve)
    assert load_solves(path) == (originals, [])


def test_missing_file_is_reported(tmp_path):
    solves, problems = load_solves(tmp_path / "沒有.jsonl")
    assert solves == [] and len(problems) == 1


def test_all_sample_solves_end_solved(sample_path):
    solves, problems = load_solves(sample_path)
    assert (len(solves), problems) == (339, [])
    for solve in solves:
        cube = Cube(solve.scramble)
        for move in solve.moves:
            assert not cube.is_solved()        # 還原前不該提早還原
            cube.turn(parse_turn(move.notation))
        assert cube.is_solved()
