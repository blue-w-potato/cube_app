"""把程式打包成 Windows 執行檔，並附上授權文件。用法：python -m tools.build_exe"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
from importlib.metadata import distribution
from pathlib import Path

from packaging.requirements import Requirement

ROOT = Path(__file__).parent.parent
APP_FOLDER = ROOT / "dist" / "CubeApp"
ZIP_FILE = ROOT / "dist" / "CubeApp-windows.zip"
ICON = ROOT / "tools" / "icon.ico"


def runtime_packages() -> list[str]:
    """requirements.txt 列出的套件，加上它們需要的所有套件。"""
    waiting = (ROOT / "requirements.txt").read_text(encoding="utf-8").split()
    found: set[str] = set()
    while waiting:
        requirement = Requirement(waiting.pop())
        is_needed = requirement.marker is None or requirement.marker.evaluate({"extra": ""})
        package = distribution(requirement.name) if is_needed else None
        if package and package.name not in found:
            found.add(package.name)
            waiting += package.requires or []
    return sorted(found, key=str.lower)


def build() -> None:
    _run_pyinstaller()
    _copy_documents()
    ZIP_FILE.unlink(missing_ok=True)
    shutil.make_archive(str(ZIP_FILE.with_suffix("")), "zip", APP_FOLDER.parent, APP_FOLDER.name)
    print(f"完成：{ZIP_FILE}（{ZIP_FILE.stat().st_size / 1e6:.0f} MB）")


def _run_pyinstaller() -> None:
    # PyInstaller 只比較圖示的路徑；圖換了但檔名沒變時會沿用舊的執行檔，所以先刪掉讓它重做
    (ROOT / "build" / APP_FOLDER.name / f"{APP_FOLDER.name}.exe").unlink(missing_ok=True)
    subprocess.run([
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--log-level", "WARN",
        "--name", APP_FOLDER.name, "--icon", ICON, "--windowed", "--exclude-module", "setuptools",
        "--distpath", APP_FOLDER.parent, "--workpath", ROOT / "build", "--specpath", ROOT / "build",
        "--add-data", f"{ROOT / 'ui' / 'web'};ui/web",
        ROOT / "main.py",
    ], check=True)


def _copy_documents() -> None:
    shutil.copy(ROOT / "tools" / "使用說明.txt", APP_FOLDER)
    licenses = APP_FOLDER / "licenses"
    licenses.mkdir()
    shutil.copy(ROOT / "LICENSE", licenses)
    shutil.copy(ROOT / "THIRD_PARTY.md", licenses)
    _copy_into(licenses / "Python", Path(sys.base_prefix) / "LICENSE.txt")
    _copy_into(licenses / "three.js", ROOT / "ui" / "web" / "vendor" / "three" / "LICENSE")
    _copy_into(licenses / "WebView2", ROOT / "tools" / "licenses" / "WebView2.txt")     # pywebview 帶了它卻沒附授權
    _copy_into(licenses / "smartcube-web-bluetooth", ROOT / "tools" / "licenses" / "smartcube-web-bluetooth.txt")
    for name in runtime_packages():
        package = distribution(name)
        for file in package.files or []:
            if re.search(r"licen[sc]e|copying|notice", file.name, re.IGNORECASE) and file.suffix != ".py":
                # 同一個套件可能有好幾份同名的授權，保留原本的資料夾才不會互相覆蓋
                _copy_into(licenses / name / file.parent.name, Path(package.locate_file(file)))


def _copy_into(folder: Path, file: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copy(file, folder)


if __name__ == "__main__":
    build()
