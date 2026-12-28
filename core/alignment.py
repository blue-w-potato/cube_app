"""對齊正面：請使用者把方塊放平，放好不動就記下正面。不處理多執行緒，由使用它的人負責。"""
from __future__ import annotations

from collections.abc import Iterable

from core.front import find_front, front_of, is_flat, turned_degrees
from core.orientation import Orientation

_STILL_SECONDS = 0.5
_ALREADY_FLAT_SECONDS = 3.0    # 開始問時就已經平放，可能還沒照提示擺好，留時間讓使用者看完再動手
_STILL_DEGREES = 3.0
_LONGEST_GAP = 0.3             # 正常約 0.05 秒一筆；隔太久就不知道中間有沒有動過


class Alignment:
    def __init__(self) -> None:
        self.front: float | None = None       # None 表示從來沒有對齊過
        self.is_wanted = False                # 正在等使用者放平
        self.count = 0                        # 放平對齊過幾次，畫面依此顯示「已對齊」
        self._still_since: Orientation | None = None       # 從哪一筆開始沒有動過；None 表示沒有放平
        self._latest: Orientation | None = None            # 開始問之後最近的一筆
        self._still_seconds = _STILL_SECONDS

    def ask(self) -> None:
        self.is_wanted = True
        self._still_since = self._latest = None

    def skip(self) -> None:
        self.is_wanted = False

    def follow(self, orientation: Orientation) -> None:
        if not self.is_wanted:
            return
        previous, self._latest = self._latest, orientation
        if previous is None:
            self._still_seconds = _ALREADY_FLAT_SECONDS if is_flat(orientation) else _STILL_SECONDS
        if not is_flat(orientation):
            self._still_since, self._still_seconds = None, _STILL_SECONDS
        elif self._still_since is None or not 0 <= orientation.seconds - previous.seconds <= _LONGEST_GAP:
            self._still_since = orientation
        elif turned_degrees(self._still_since, orientation) > _STILL_DEGREES:
            self._still_since, self._still_seconds = orientation, _STILL_SECONDS
        elif orientation.seconds - self._still_since.seconds >= self._still_seconds:
            self.front = front_of(orientation)
            self.is_wanted = False
            self.count += 1

    def learn_from(self, orientations: Iterable[Orientation]) -> None:
        """用剛解完的那次修正，因為水平方向會慢慢偏。推算不出來就保持原本的。"""
        front = find_front(orientations)
        if front is not None:
            self.front = front
            self.is_wanted = False
