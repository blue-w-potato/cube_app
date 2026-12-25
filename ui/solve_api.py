"""提供解題流程的進度與操作給 JavaScript。"""
from __future__ import annotations

import time

from core.history import SolveHistory
from core.session import SolveSession
from ui.payloads import shown_notation


class SolveApi:
    def __init__(self, session: SolveSession, history: SolveHistory):
        self._session = session
        self._history = history

    def restart(self) -> None:
        self._session.restart()

    def get_progress(self) -> dict:
        progress = self._session.progress
        started_at, last_solve = progress.started_at, progress.last_solve
        return {
            "phase": progress.phase.value,
            "steps": [shown_notation(step) for step in progress.steps],
            "done": list(progress.done),
            "next": shown_notation(progress.next_turn) if progress.next_turn else None,
            "isCorrection": progress.is_correction,
            "elapsedSeconds": 0 if started_at is None else max(0, time.perf_counter() - started_at),
            "notice": progress.notice,
            "lastSolveId": self._history.id_of(last_solve) if last_solve else None,      # 刪除後也是 None
        }
