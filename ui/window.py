"""建立桌面視窗。畫面內容在 web 資料夾。"""
from __future__ import annotations

from pathlib import Path

import webview

from ui.app_api import AppApi
from ui.window_theme import WindowTheme

_PAGE = Path(__file__).parent / "web" / "index.html"


def create_window(api: AppApi) -> webview.Window:
    window = webview.create_window(
        "智慧方塊解題診斷器", f"{_PAGE}#{api.appearance.theme}", js_api=api,      # 網址帶著主題，第一個畫面就是對的
        width=1100, height=760, min_size=(800, 560),
    )
    api.appearance.on_change(WindowTheme(window, api.appearance.theme).change)
    return window
