import json
from pathlib import Path
from typing import Any

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def storyboard_raw() -> dict[str, Any]:
    data: dict[str, Any] = json.loads((FIXTURES / "storyboard_small.json").read_text("utf-8"))
    return data
