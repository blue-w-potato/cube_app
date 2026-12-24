from pathlib import Path

import pytest


@pytest.fixture
def sample_path():
    return Path(__file__).parent.parent / "sample_data" / "history.jsonl"
