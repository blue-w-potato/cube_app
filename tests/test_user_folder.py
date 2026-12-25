import sys
from pathlib import Path

from storage.user_folder import user_history_path


def test_running_from_source_uses_the_project_folder():
    assert user_history_path() == Path(__file__).parent.parent / "user_data" / "solves.jsonl"


def test_exe_keeps_records_outside_the_program_folder(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)      # PyInstaller 的執行檔會有這個標記
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert user_history_path() == tmp_path / "CubeApp" / "solves.jsonl"
