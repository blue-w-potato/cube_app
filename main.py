"""程式入口：把資料、方塊來源、解題流程與視窗組裝起來。"""
from pathlib import Path

import webview

from core.cube_source import CubeSource
from core.history import SolveHistory
from core.listener_group import ListenerGroup
from core.live_cube import LiveCube
from core.session import SolveSession
from core.solve import Solve
from sources.bluetooth_cube import BluetoothCube
from storage.solve_file import append_solve, load_solves
from ui.app_api import AppApi
from ui.live_api import LiveApi
from ui.replay_api import ReplayApi
from ui.solve_api import SolveApi
from ui.window import create_window

_FOLDER = Path(__file__).parent
SAMPLE_HISTORY = _FOLDER / "sample_data" / "history.jsonl"      # 展示用，只讀不寫
USER_HISTORY = _FOLDER / "user_data" / "solves.jsonl"


def build_api(source: CubeSource, user_history: Path) -> AppApi:
    solves, problems = load_solves(SAMPLE_HISTORY)
    if user_history.exists():                                   # 還沒解過就不會有這個檔案
        user_solves, user_problems = load_solves(user_history)
        solves += user_solves
        problems += user_problems
    history = SolveHistory(solves)

    def record(solve: Solve) -> None:
        history.add(solve)                                      # 先放進清單，存檔失敗時至少還看得到
        append_solve(user_history, solve)

    live_cube, session = LiveCube(), SolveSession(record)
    return AppApi(
        ReplayApi(history, problems),
        LiveApi(live_cube, source, ListenerGroup(live_cube, session)),
        SolveApi(session, history),
    )


def main() -> None:
    source = BluetoothCube()
    create_window(build_api(source, USER_HISTORY))
    webview.start()          # 視窗關閉後才會往下執行
    source.stop()


if __name__ == "__main__":
    main()
