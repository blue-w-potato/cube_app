"""檢查 SOLID 的界線：依賴方向錯了，測試就會失敗。"""
import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
OUTER = {"sources", "storage", "ui"}
CORE_ALLOWED = {"__future__", "collections", "core", "dataclasses", "datetime", "enum", "itertools",
                "math", "random", "threading", "time", "typing"}


def imported_packages(folder):
    for path in (ROOT / folder).glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                yield from (alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                yield node.module.split(".")[0]


def test_core_is_pure():
    assert set(imported_packages("core")) <= CORE_ALLOWED
    for path in (ROOT / "core").glob("*.py"):
        names = {n.id for n in ast.walk(ast.parse(path.read_text(encoding="utf-8"))) if isinstance(n, ast.Name)}
        assert "open" not in names


@pytest.mark.parametrize("folder", OUTER)
def test_outer_folders_do_not_know_each_other(folder):
    assert not (OUTER - {folder}) & set(imported_packages(folder))
