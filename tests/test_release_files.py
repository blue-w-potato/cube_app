"""檢查對外的文件：連結沒有斷、授權沒有漏。"""
import re
from pathlib import Path
from urllib.parse import unquote

import pytest

from tools.build_exe import runtime_packages

ROOT = Path(__file__).parent.parent


@pytest.mark.parametrize("name", ["README.md", "THIRD_PARTY.md", "docs/示範影片腳本.md"])
def test_local_links_exist(name):
    page = ROOT / name
    links = re.findall(r"\]\(([^)#]+)\)", page.read_text(encoding="utf-8"))
    for link in links:
        if not link.startswith("https://"):
            assert (page.parent / unquote(link)).exists(), link


def test_license_is_gpl_3():
    text = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert "GNU GENERAL PUBLIC LICENSE" in text and "Version 3, 29 June 2007" in text
    assert "END OF TERMS AND CONDITIONS" in text


def test_every_runtime_package_is_credited():
    credits = (ROOT / "THIRD_PARTY.md").read_text(encoding="utf-8").lower()
    packages = runtime_packages()
    assert {"bleak", "pycryptodome", "pywebview", "bottle", "pythonnet"} <= set(packages)
    assert "pytest" not in packages and "pyinstaller" not in packages
    for name in [*packages, "three.js", "cstimer", "python"]:
        assert name.lower() in credits, name


def test_architecture_diagram_matches_the_code():
    """README 圖中的箭頭，要和資料夾之間實際的 import 相同。"""
    from tests.test_architecture import OUTER, imported_packages
    ours = OUTER | {"core"}
    actual = {(folder, used) for folder in ours for used in set(imported_packages(folder)) & ours - {folder}}
    diagram = (ROOT / "README.md").read_text(encoding="utf-8").split("```mermaid")[1].split("```")[0]
    drawn = set(re.findall(r"^\s*(\w+) --> (\w+)", diagram, re.MULTILINE))
    assert {(a, b) for a, b in drawn if a in ours and b in ours} == actual


def test_project_contains_no_personal_records():
    """git 會收進去的檔案裡，不能有任何人的成績。"""
    import subprocess
    listed = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                            cwd=ROOT, capture_output=True, check=True).stdout.decode().split("\0")
    assert not [name for name in listed if name.endswith(".jsonl") and (ROOT / name).exists()]
