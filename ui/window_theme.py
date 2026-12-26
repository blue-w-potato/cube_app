"""讓標題列與網頁載入前的底色符合選擇的主題。只有這個檔案會用到 pywebview 的內部物件。

網頁內的顏色由 style.css 負責。選「使用裝置主題」時，Windows 切換由 pywebview 通知標題列。
"""
from __future__ import annotations

import webview

from ui.appearance_api import DARK, DEVICE

# 和 style.css 的 --background 相同，開啟時才不會閃一下
BACKGROUNDS = {False: "#eceef1", True: "#16191f"}


class WindowTheme:
    def __init__(self, window: webview.Window, theme: str):
        self._window = window
        self._theme = theme
        window.events.before_show += self._prepare

    def change(self, theme: str) -> None:
        from System import Action                    # .NET 要等 pywebview 啟動後才能匯入
        self._theme = theme
        form = self._window.native
        form.Invoke(Action(form.update_title_bar_theme))      # 視窗只能由建立它的執行緒修改

    def _prepare(self) -> None:
        from System.Drawing import ColorTranslator
        form = self._window.native
        self._device_is_dark = form.is_dark_theme
        form.is_dark_theme = self._is_dark           # pywebview 用它決定標題列的顏色
        form.update_title_bar_theme()
        blank = ColorTranslator.FromHtml(BACKGROUNDS[self._is_dark()])
        form.BackColor = blank
        form.browser.webview.DefaultBackgroundColor = blank

    def _is_dark(self) -> bool:
        return bool(self._device_is_dark()) if self._theme == DEVICE else self._theme == DARK
