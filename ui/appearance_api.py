"""提供主題清單與切換給 JavaScript。"""
from __future__ import annotations

from collections.abc import Callable

DEVICE, DARK, LIGHT = "device", "dark", "light"
_TITLES = {DEVICE: "使用裝置主題", DARK: "深色主題", LIGHT: "淺色主題"}


class AppearanceApi:
    def __init__(self, saved_theme: str, save: Callable[[str], None]):
        """saved_theme：上次的選擇，不認得就當作沒選過。save：把選擇存起來；存在哪裡由外面決定。"""
        self.theme = saved_theme if saved_theme in _TITLES else DEVICE
        self._save = save
        self._listener: Callable[[str], None] = lambda theme: None

    def on_change(self, listener: Callable[[str], None]) -> None:
        self._listener = listener

    def get_themes(self) -> dict:
        return {"choices": [{"key": key, "title": title} for key, title in _TITLES.items()], "current": self.theme}

    def choose(self, theme: str) -> str:
        """立刻套用並存檔。回傳沒有存成功的原因；成功時是空字串。"""
        if theme not in _TITLES:
            raise ValueError(f"沒有這個主題：{theme}")
        self.theme = theme
        self._listener(theme)
        try:
            self._save(theme)
        except OSError as error:
            return f"這次沒有記住，下次打開會恢復原本的主題：{error}"
        return ""
