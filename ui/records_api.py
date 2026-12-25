"""提供統計與刪除紀錄給 JavaScript。"""
from __future__ import annotations

from collections.abc import Callable

from core.history import SolveHistory
from core.solve import Solve
from core.statistics import summarize


class RecordsApi:
    def __init__(self, history: SolveHistory, delete_saved: Callable[[Solve], None]):
        """delete_saved：把一筆紀錄從存放的地方刪掉；存在哪裡由外面決定。"""
        self._history = history
        self._delete_saved = delete_saved

    def get_statistics(self) -> dict:
        statistics = summarize(self._history.solves)
        best = statistics.best
        return {
            "count": statistics.count,
            "best": {"id": self._history.id_of(best), "seconds": best.seconds} if best else None,
            "mean": statistics.mean,
            "tps": statistics.tps,
            "averages": [
                {"size": item.size, "current": item.current, "best": item.best} for item in statistics.averages],
        }

    def delete(self, solve_id: int) -> str:
        """回傳失敗的原因；成功時是空字串。"""
        solve = self._history.get(solve_id)
        if solve is None:
            return ""
        try:
            self._delete_saved(solve)          # 檔案先刪成功才更新清單，兩邊才不會不一致
        except OSError as error:
            return f"刪除失敗，紀錄仍然保留：{error}"
        self._history.remove(solve_id)
        return ""
