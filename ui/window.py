"""建立桌面視窗。畫面內容在 web 資料夾。"""
from __future__ import annotations

import os
from pathlib import Path

import webview
from webview.util import get_app_root

from ui.app_api import AppApi
from ui.window_placement import keep_on_screen
from ui.window_theme import WindowTheme

_PAGE = Path(__file__).parent / "web" / "index.html"
_SIZE, _MINIMUM = (1100, 760), (800, 560)


def create_window(api: AppApi) -> webview.Window:
    window = webview.create_window(
        "智慧方塊解題診斷器", _address(api.appearance.theme), js_api=api,
        width=_SIZE[0], height=_SIZE[1], min_size=_MINIMUM,
    )
    keep_on_screen(window)
    api.appearance.on_change(WindowTheme(window, api.appearance.theme).change)
    return window


def _address(theme: str) -> str:
    """網址帶著主題，第一個畫面就是對的。

    pywebview 會從第一個 # 切開，所以用相對路徑，避開使用者的資料夾名稱裡的 #。
    """
    page = os.path.relpath(os.path.realpath(_PAGE), os.path.realpath(get_app_root()))
    return f"{page}#{theme}"
