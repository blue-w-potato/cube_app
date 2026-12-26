"""讀寫使用者選擇的主題（一個檔案，只有一行字）。"""
from __future__ import annotations

from pathlib import Path


def load_theme(path: Path) -> str:
    """讀不到就回傳空字串；主題不值得讓程式打不開。"""
    try:
        return path.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        return ""


def save_theme(path: Path, theme: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(theme + "\n", encoding="utf-8", newline="\n")
