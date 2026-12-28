import json
from dataclasses import replace

import pytest

from core.cube import SOLVED_FACELETS
from core.orientation import Orientation
from storage import solve_file
from storage.solve_file import append_solve, delete_solve, load_solves
from tests.simulated_solves import simulated_solves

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


def test_appended_solves_can_be_loaded_again(tmp_path):
    path = tmp_path / "新資料夾" / "solves.jsonl"
    originals = simulated_solves(3)
    for solve in originals:
        append_solve(path, solve)
    assert load_solves(path) == (originals, [])


def test_missing_file_is_reported(tmp_path):
    solves, problems = load_solves(tmp_path / "沒有.jsonl")
    assert solves == [] and len(problems) == 1


@pytest.fixture
def three(tmp_path):
    """三筆紀錄，中間夾一行讀不懂的內容。"""
    path, solves = tmp_path / "solves.jsonl", simulated_solves(3)
    append_solve(path, solves[0])
    with path.open("a", encoding="utf-8") as file:
        file.write("讀不懂的一行\n")
    append_solve(path, solves[1])
    append_solve(path, solves[2])
    return path, solves


def test_delete_removes_one_line_and_keeps_a_backup(three):
    path, solves = three
    before = path.read_text(encoding="utf-8").splitlines()
    delete_solve(path, solves[1])
    assert path.read_text(encoding="utf-8").splitlines() == [before[0], before[1], before[3]]
    delete_solve(path, solves[0])
    assert load_solves(path.with_name("deleted.jsonl")) == ([solves[1], solves[0]], [])
    append_solve(path, solves[0])                    # 刪除之後還能正常存檔
    assert load_solves(path)[0] == [solves[2], solves[0]]


def test_deleting_one_of_two_identical_records_keeps_the_other(tmp_path):
    path, solve = tmp_path / "solves.jsonl", simulated_solves(1)[0]
    append_solve(path, solve)
    append_solve(path, solve)
    delete_solve(path, solve)
    assert load_solves(path)[0] == [solve]


def test_deleting_a_record_that_was_never_saved_changes_nothing(three, tmp_path):
    path, _ = three
    before = path.read_bytes()
    delete_solve(path, simulated_solves(1, seed=9)[0])
    delete_solve(tmp_path / "沒有.jsonl", simulated_solves(1)[0])
    assert path.read_bytes() == before and not path.with_name("deleted.jsonl").exists()


def test_interrupted_delete_leaves_the_file_untouched(three, monkeypatch):
    path, solves = three
    before = path.read_bytes()

    def fail(*args):
        raise OSError("被中斷")
    monkeypatch.setattr(solve_file.os, "replace", fail)
    with pytest.raises(OSError):
        delete_solve(path, solves[1])
    assert path.read_bytes() == before


def test_solves_after_an_interrupted_save_are_kept(tmp_path):
    path, solves = tmp_path / "solves.jsonl", simulated_solves(3)
    append_solve(path, solves[0])
    with path.open("ab") as file:
        file.write(b'{"version": 1, "wall_ti')
    append_solve(path, solves[1])
    append_solve(path, solves[2])
    loaded, problems = load_solves(path)
    assert loaded == solves and len(problems) == 1 and "第 2 行" in problems[0]


def test_an_undecodable_line_only_affects_itself(tmp_path):
    path, solves = tmp_path / "solves.jsonl", simulated_solves(3)
    append_solve(path, solves[0])
    broken = b'{"ver\xffsion": 1}\r\n'
    with path.open("ab") as file:
        file.write(broken)
    append_solve(path, solves[1])
    append_solve(path, solves[2])
    loaded, problems = load_solves(path)
    assert loaded == solves and len(problems) == 1 and "第 2 行" in problems[0]

    lines = path.read_bytes().splitlines(keepends=True)
    delete_solve(path, solves[1])
    assert path.read_bytes() == lines[0] + broken + lines[3]          # 壞行連換行的寫法都不改
    assert load_solves(path.with_name("deleted.jsonl")) == ([solves[1]], [])


ORIENTATIONS = (Orientation(-0.98765, 0.0134, 0.83333, 0.552, -0.02764), Orientation(1.5, 1.0, 0.0, 0.0, 0.0))


def test_orientations_are_saved_as_the_last_field_only(tmp_path):
    plain, path, solve = tmp_path / "plain.jsonl", tmp_path / "solves.jsonl", simulated_solves(1)[0]
    append_solve(plain, solve)
    append_solve(path, replace(solve, orientations=ORIENTATIONS))
    added = b', "orientations": [[-0.988, 0.0134, 0.8333, 0.552, -0.0276], [1.5, 1.0, 0.0, 0.0, 0.0]]}\n'
    assert path.read_bytes() == plain.read_bytes().removesuffix(b"}\n") + added


def test_a_solve_without_orientations_is_saved_exactly_as_before(tmp_path):
    path, [solve] = tmp_path / "solves.jsonl", load_solves(write(tmp_path, json.dumps(GOOD)))[0]
    append_solve(path, solve)
    assert path.read_text(encoding="utf-8") == (
        '{"version": 1, "wall_time": "2026-12-03T10:23:30", "seconds": 1.0, "moves": 2, "pauses": [1.0], '
        '"move_log": [["R", 0.0], ["R\'", 1.0]], "scramble": "' + SOLVED_FACELETS + '"}\n')


def test_orientations_are_loaded(tmp_path):
    path = tmp_path / "solves.jsonl"
    append_solve(path, replace(simulated_solves(1)[0], orientations=ORIENTATIONS))
    [solve], problems = load_solves(path)
    assert problems == []
    assert solve.orientations == (Orientation(-0.988, 0.0134, 0.8333, 0.552, -0.0276), ORIENTATIONS[1])


def test_rounded_orientations_are_accepted(tmp_path):
    path = write(tmp_path, json.dumps({**GOOD, "orientations": [[0, 0.995, 0, 0, 0]]}))
    assert load_solves(path)[0][0].orientations == (Orientation(0, 0.995, 0, 0, 0),)


@pytest.mark.parametrize("orientations", [
    "看不懂", None, 5, {"a": 1}, [5], [[0, 1, 0, 0]], [[0, 1, 0, 0, 0, 0]], [[0, "1", 0, 0, 0]], [[0, None, 0, 0, 0]],
    [[0, 0.985, 0, 0, 0]], [[0, 1.015, 0, 0, 0]], [[float("nan"), 1, 0, 0, 0]], [[0, float("inf"), 0, 0, 0]],
    [[10 ** 400, 1, 0, 0, 0]], [[1, 1, 0, 0, 0], [0.5, 1, 0, 0, 0]], [[0, 1, 0, 0, 0], [1, 9, 0, 0, 0]],
])
def test_bad_orientations_do_not_lose_the_solve(tmp_path, orientations):
    path = write(tmp_path, json.dumps({**GOOD, "orientations": orientations}))
    [solve], problems = load_solves(path)
    assert problems == [] and solve.orientations == ()
    delete_solve(path, solve)
    assert path.read_bytes() == b""


@pytest.mark.parametrize("is_reloaded", [False, True])
def test_deleting_a_solve_with_orientations_moves_the_whole_line(tmp_path, is_reloaded):
    """剛解完的那筆方向沒有四捨五入，和重新開啟後讀到的不同；兩種都要刪得掉。"""
    path, solves = tmp_path / "solves.jsonl", simulated_solves(2)
    solves[0] = replace(solves[0], orientations=ORIENTATIONS)
    for solve in solves:
        append_solve(path, solve)
    lines = path.read_bytes().splitlines(keepends=True)
    delete_solve(path, load_solves(path)[0][0] if is_reloaded else solves[0])
    assert path.read_bytes() == lines[1]
    assert path.with_name("deleted.jsonl").read_bytes() == lines[0] and b"orientations" in lines[0]
