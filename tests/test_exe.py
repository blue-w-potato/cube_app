"""打開打包好的執行檔，確認它自己就能用。要先執行 python -m tools.build_exe。

透過 WebView2 的除錯連線操作真正的畫面；連線用到的 WebSocket 只實作測試需要的部分。
"""
import base64
import json
import os
import shutil
import socket
import struct
import subprocess
import time
import urllib.request
from pathlib import Path

import pytest

from storage.solve_file import append_solve, load_solves
from tests.simulated_solves import simulated_solves
from tools.build_exe import APP_FOLDER, ICON, ZIP_FILE

pytestmark = pytest.mark.skipif(not APP_FOLDER.exists(), reason="還沒打包執行檔")


class Page:
    def __init__(self, port):
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=1) as reply:
            target = next(item for item in json.load(reply) if item["type"] == "page")
        self.socket = socket.create_connection(("127.0.0.1", port), timeout=10)
        path = target["webSocketDebuggerUrl"].split(str(port), 1)[1]
        key = base64.b64encode(os.urandom(16)).decode()
        self.socket.sendall((f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nUpgrade: websocket\r\n"
                             f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n"
                             "Sec-WebSocket-Version: 13\r\n\r\n").encode())
        self.stream = self.socket.makefile("rb")
        while self.stream.readline() != b"\r\n":
            pass

    def call(self, method, **params):
        data = json.dumps({"id": 1, "method": method, "params": params}).encode()
        # 用戶端送出的內容必須加遮罩；遮罩全為 0 時內容不變
        self.socket.sendall(bytes([0x81, 0xFE]) + len(data).to_bytes(2, "big") + bytes(4) + data)
        while True:
            size = self.stream.read(2)[1]
            if size >= 126:
                size = int.from_bytes(self.stream.read(2 if size == 126 else 8), "big")
            reply = json.loads(self.stream.read(size))
            if reply.get("id") == 1:
                return reply["result"]

    def js(self, code):
        return self.call("Runtime.evaluate", expression=code, awaitPromise=True,
                         returnByValue=True)["result"].get("value")


def _wait(condition, seconds=20):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            if value := condition():
                return value
        except (OSError, StopIteration):
            pass
        time.sleep(0.1)
    raise AssertionError("等太久")


@pytest.fixture
def app(tmp_path):
    """把執行檔搬到別的資料夾，並且不給它 Python 的路徑，模擬別人的電腦。"""
    folder = shutil.copytree(APP_FOLDER, tmp_path / "C# 100% 資料夾" / "CubeApp")
    records = tmp_path / "data" / "CubeApp" / "solves.jsonl"
    for solve in simulated_solves(6):
        append_solve(records, solve)
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    environment = {name: value for name, value in os.environ.items() if not name.startswith(("PYTHON", "VIRTUAL"))}
    environment |= {
        "PATH": r"C:\Windows\System32;C:\Windows",
        "LOCALAPPDATA": str(tmp_path / "data"),
        "WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS": f"--remote-debugging-port={port}",
    }
    process = subprocess.Popen([folder / "CubeApp.exe"], env=environment, cwd=tmp_path)
    try:
        page = _wait(lambda: Page(port))
        _wait(lambda: page.js("!!window.app"))
        yield process, page, records
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()


def test_exe_works_on_its_own(app):
    process, page, records = app
    assert page.js("document.querySelectorAll('#solve-list button').length") == 6
    page.js("app.replay.player.seekToStep(app.replay.replay.steps.length)")
    faces = page.js("JSON.stringify(app.view.readStickers())")
    assert faces and page.js("document.querySelectorAll('#stage-list button').length") == 7
    hosts = page.js("performance.getEntriesByType('resource').map(item => new URL(item.name).hostname)")
    assert set(hosts) == {"127.0.0.1"}

    page.js("document.querySelector('#appearance-choices [data-key=dark]').click()")
    _wait(lambda: records.with_name("theme.txt").exists())
    assert records.with_name("theme.txt").read_text(encoding="utf-8") == "dark\n"
    assert page.js("getComputedStyle(document.body).backgroundColor") == "rgb(22, 25, 31)"

    page.js("document.querySelector('#delete-solve').click(); document.querySelector('#confirm-delete').click()")
    _wait(lambda: page.js("document.querySelectorAll('#solve-list button').length") == 5)
    assert len(load_solves(records)[0]) == 5
    assert len(load_solves(records.with_name("deleted.jsonl"))[0]) == 1

    subprocess.run(["taskkill", "/pid", str(process.pid)], capture_output=True)       # 等同按下視窗的關閉
    assert process.wait(timeout=15) == 0


def test_package_contents():
    import zipfile
    with zipfile.ZipFile(ZIP_FILE) as archive:
        names = set(archive.namelist())
    files = {f"CubeApp/{path.relative_to(APP_FOLDER).as_posix()}" for path in APP_FOLDER.rglob("*") if path.is_file()}
    assert {name for name in names if not name.endswith("/")} == files
    assert not [name for name in names if name.endswith(".jsonl")]           # 不含任何人的成績
    assert {"CubeApp/CubeApp.exe", "CubeApp/使用說明.txt", "CubeApp/licenses/LICENSE"} <= names
    for package in ("bleak", "pywebview", "pythonnet", "three.js", "Python", "WebView2", "smartcube-web-bluetooth"):
        assert any(name.startswith(f"CubeApp/licenses/{package}/") for name in names), package


def test_exe_uses_our_icon():
    """每一種大小的圖和它們的目錄，都要原封不動放在執行檔裡；視窗的圖示也取自執行檔。"""
    icon, exe = ICON.read_bytes(), (APP_FOLDER / "CubeApp.exe").read_bytes()
    count = struct.unpack_from("<H", icon, 4)[0]
    sizes, directory = [], icon[:6]
    for index in range(count):
        entry = icon[6 + 16 * index:22 + 16 * index]
        width, length, start = struct.unpack("<B7xII", entry)
        image = icon[start:start + length]
        assert image and len(image) == length and image in exe, width
        sizes.append(width or 256)                                   # 只有一個位元組，256 記成 0
        directory += entry[:12] + struct.pack("<H", index + 1)       # 執行檔的目錄記編號，不記位置
    assert sizes == [16, 20, 24, 32, 40, 48, 60, 64, 80, 96, 128, 256]
    assert directory in exe                                          # Windows 靠目錄找圖
