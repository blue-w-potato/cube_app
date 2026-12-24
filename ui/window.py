"""建立桌面視窗。畫面內容在 web 資料夾。"""
from __future__ import annotations

from pathlib import Path

import webview

from ui.app_api import AppApi

_PAGE = Path(__file__).parent / "web" / "index.html"


def create_window(api: AppApi) -> webview.Window:
    return webview.create_window(
        "智慧方塊解題診斷器", str(_PAGE), js_api=api,
        width=1100, height=760, min_size=(800, 560),
    )
