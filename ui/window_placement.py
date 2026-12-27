"""讓視窗完整留在螢幕上。大小固定時，螢幕較小或縮放較大的電腦會看不到底部的按鈕。"""
from __future__ import annotations

import webview


def keep_on_screen(window: webview.Window) -> None:
    """顯示之前，縮小到螢幕可用範圍（不含工作列）以內，並放在正中間。"""
    window.events.before_show += lambda: _place(window.native)


def _place(form) -> None:
    from System.Drawing import Point, Size            # .NET 要等 pywebview 啟動後才能匯入
    from System.Windows.Forms import Screen
    area = Screen.FromControl(form).WorkingArea

    def fit(size):
        return Size(min(size.Width, area.Width), min(size.Height, area.Height))
    form.MinimumSize = fit(form.MinimumSize)          # 先改最小大小，否則縮不下去
    form.Size = fit(form.Size)
    form.Location = Point(area.X + (area.Width - form.Width) // 2, area.Y + (area.Height - form.Height) // 2)
