"""pywebview 一個視窗只接受一個物件，所以把各畫面的介面合在一起。"""
from __future__ import annotations

from dataclasses import dataclass

from ui.analysis_api import AnalysisApi
from ui.appearance_api import AppearanceApi
from ui.live_api import LiveApi
from ui.records_api import RecordsApi
from ui.replay_api import ReplayApi
from ui.solve_api import SolveApi


@dataclass(frozen=True)
class AppApi:
    replay: ReplayApi
    live: LiveApi
    solve: SolveApi
    records: RecordsApi
    analysis: AnalysisApi
    appearance: AppearanceApi
