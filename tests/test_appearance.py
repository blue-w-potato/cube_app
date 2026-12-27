"""主題的選擇、存檔，以及兩套顏色是否看得清楚。"""
import re
from pathlib import Path

import pytest

from storage.theme_file import load_theme, save_theme
from ui.appearance_api import AppearanceApi
from ui.window_theme import BACKGROUNDS

STYLE = (Path(__file__).parent.parent / "ui" / "web" / "style.css").read_text(encoding="utf-8")
_PAIRS = re.findall(r"--([\w-]+): light-dark\((#[0-9a-f]{6}), (#[0-9a-f]{6})\);", STYLE)
LIGHT = {name: light for name, light, _ in _PAIRS}
DARK = {name: dark for name, _, dark in _PAIRS}
ON_PANELS = ["text", "muted", "accent", "danger"]


def test_theme_is_saved_and_loaded(tmp_path):
    path = tmp_path / "還沒有的資料夾" / "theme.txt"
    save_theme(path, "dark")
    save_theme(path, "light")
    assert load_theme(path) == "light"


def test_missing_or_broken_file_is_not_an_error(tmp_path):
    broken = tmp_path / "theme.txt"
    broken.write_bytes(b"\xff\xfe\xff")
    assert load_theme(tmp_path / "沒有這個檔案") == load_theme(broken) == load_theme(tmp_path) == ""


@pytest.mark.parametrize("saved, current", [("", "device"), ("purple", "device"), ("dark", "dark"), ("light", "light")])
def test_starts_with_the_saved_theme(saved, current):
    themes = AppearanceApi(saved, lambda theme: None).get_themes()
    assert [item["title"] for item in themes["choices"]] == ["使用裝置主題", "深色主題", "淺色主題"]
    assert themes["current"] == current


def test_choosing_applies_and_saves():
    saved, applied = [], []
    api = AppearanceApi("", saved.append)
    api.on_change(applied.append)
    assert api.choose("dark") == ""
    assert saved == applied == ["dark"] and api.theme == "dark"
    with pytest.raises(ValueError):
        api.choose("purple")
    assert saved == applied == ["dark"]


def test_theme_still_applies_when_it_cannot_be_saved():
    def fail(theme):
        raise OSError("磁碟已滿")
    applied = []
    api = AppearanceApi("", fail)
    api.on_change(applied.append)
    assert "磁碟已滿" in api.choose("light")
    assert applied == ["light"] and api.get_themes()["current"] == "light"


def _contrast(first, second):
    def brightness(color):
        parts = [int(color[start:start + 2], 16) / 255 for start in (1, 3, 5)]
        parts = [part / 12.92 if part <= 0.04045 else ((part + 0.055) / 1.055) ** 2.4 for part in parts]
        return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]
    dark, light = sorted([brightness(first), brightness(second)])
    return (light + 0.05) / (dark + 0.05)


@pytest.mark.parametrize("colors", [LIGHT, DARK], ids=["淺色", "深色"])
def test_text_is_readable(colors):
    pairs = [(text, back) for text in ON_PANELS for back in ("panel", "raised", "hover", "selected")]
    pairs += [("text", "background"), ("muted", "background"), ("text", "notice"), ("success", "panel"),
              ("on-accent", "accent"), ("on-accent", "accent-hover")]
    too_weak = {pair: ratio for pair in pairs if (ratio := _contrast(colors[pair[0]], colors[pair[1]])) < 4.5}
    assert not too_weak


def test_blank_window_has_the_same_background_as_the_page():
    assert BACKGROUNDS == {False: LIGHT["background"], True: DARK["background"]}


def test_cube_stays_visible_on_the_dark_background():
    """方塊本體是 #17181c，背景最暗的地方也要分得出來。"""
    assert min(_contrast("#17181c", DARK[name]) for name in ("stage-center", "stage-edge")) >= 1.35


def test_colors_are_only_written_in_the_theme_blocks():
    rules = re.sub(r":root \{.*?\}", "", STYLE, count=1, flags=re.DOTALL)
    assert re.findall(r"#[0-9a-f]{3,6}\b(?=[^{]*\})|rgb\(", rules) == []


@pytest.mark.parametrize("colors", [LIGHT, DARK], ids=["淺色", "深色"])
def test_trend_line_is_visible(colors):
    assert _contrast(colors["trend"], colors["panel"]) >= 4.5
