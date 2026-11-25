import json
from pathlib import Path
from typing import Any

import pytest

from filmkit.cli import main


def test_check_prints_count_and_fails_on_issues(
    tmp_path: Path, storyboard_raw: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    storyboard_raw["cuts"][2]["clips"][0]["sec"] = 3
    storyboard_raw["cuts"][2]["sec"] = 3
    src = tmp_path / "s.json"
    src.write_text(json.dumps(storyboard_raw, ensure_ascii=False), "utf-8")
    main(["--workspace", str(tmp_path), "import", str(src)])
    capsys.readouterr()

    code = main(["--workspace", str(tmp_path), "check"])

    out = capsys.readouterr().out
    assert code == 1
    assert "check NG 1" in out
    assert "2-1-1" in out
