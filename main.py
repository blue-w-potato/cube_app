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
from storage.solve_file import append_solve, delete_solve, load_solves
from storage.theme_file import load_theme, save_theme
from storage.user_folder import user_history_path
from ui.analysis_api import AnalysisApi
from ui.app_api import AppApi
from ui.appearance_api import AppearanceApi
from ui.live_api import LiveApi
from ui.records_api import RecordsApi
from ui.replay_api import ReplayApi
from ui.solve_api import SolveApi
from ui.window import create_window


def build_api(source: CubeSource, user_history: Path) -> AppApi:
    # 還沒解過就不會有這個檔案，不算錯誤
    solves, problems = load_solves(user_history) if user_history.exists() else ([], [])
    history = SolveHistory(solves)
    theme_file = user_history.with_name("theme.txt")

    live_cube = LiveCube()

    def record(solve: Solve) -> None:
        history.add(solve)          # 先放進清單，存檔失敗時至少還看得到
        live_cube.align_to(solve.orientations)
        append_solve(user_history, solve)

    session = SolveSession(record)
    return AppApi(
        ReplayApi(history, problems),
        LiveApi(live_cube, source, ListenerGroup(live_cube, session)),
        SolveApi(session, history),
        RecordsApi(history, lambda solve: delete_solve(user_history, solve)),
        AnalysisApi(history),
        AppearanceApi(load_theme(theme_file), lambda theme: save_theme(theme_file, theme)),
    )


def main() -> None:
    source = BluetoothCube()
    create_window(build_api(source, user_history_path()))
    webview.start()          # 視窗關閉後才會往下執行
    source.stop()


if __name__ == "__main__":
    main()
