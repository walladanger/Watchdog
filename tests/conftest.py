from __future__ import annotations

import json
from pathlib import Path

import pytest


@pytest.fixture
def fixture_loader():
    def load(name: str):
        return json.loads((Path(__file__).parent / "fixtures" / name).read_text(encoding="utf-8"))

    return load

