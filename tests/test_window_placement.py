"""螢幕放不下時，視窗要縮小並完整留在可用範圍內。pywebview 一個程序只啟動一次，所以另開程序。"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

_SCRIPT = """
import json, sys
import webview
from tests.test_live_cube import FakeSource
from tests.test_window import _build_api, window_bounds
from ui import window as module

module._SIZE = module._MINIMUM = (20000, 20000)      # 比任何螢幕都大，連最小大小也是
window = module.create_window(_build_api([], FakeSource()))

def check():
    try:
        window.events.loaded.wait(10)
        print(json.dumps(window_bounds(window)))
    finally:
        window.destroy()
webview.start(check)
"""


def test_oversized_window_fits_the_screen():
    done = subprocess.run([sys.executable, "-c", _SCRIPT], cwd=Path(__file__).parent.parent,
                          capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert done.returncode == 0, done.stderr
    bounds, area, _ = json.loads(done.stdout.splitlines()[-1])
    assert bounds == area
