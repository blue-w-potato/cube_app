"""決定使用者的個人紀錄放在哪裡。"""
from __future__ import annotations

import os
import sys
from pathlib import Path

_PROJECT = Path(__file__).parent.parent


def user_history_path() -> Path:
    is_exe = getattr(sys, "frozen", False)           # PyInstaller 的執行檔才有這個標記
    # 執行檔換新版時整個資料夾會被取代，所以紀錄要放在程式資料夾之外
    folder = Path(os.environ["LOCALAPPDATA"]) / "CubeApp" if is_exe else _PROJECT / "user_data"
    return folder / "solves.jsonl"
