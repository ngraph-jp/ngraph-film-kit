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
    _source_every_number(tmp_path)
    capsys.readouterr()

    code = main(["--workspace", str(tmp_path), "check"])

    out = capsys.readouterr().out
    assert code == 1
    assert "check NG 1" in out
    assert "2-1-1" in out


def _source_every_number(ws: Path) -> None:
    from filmkit import facts as fx
    from filmkit.store import load_film

    film = load_film(ws)
    assert film is not None
    texts = {text for cut in film.cuts for text in fx.shown_texts(cut) if fx.numbers_in(text)}
    facts: tuple[fx.Fact, ...] = ()
    for text in sorted(texts):
        facts = fx.add(facts, text, "test source", "2026")
    fx.save(ws, facts, "en")


def test_check_fails_on_a_number_without_a_source(
    tmp_path: Path, storyboard_raw: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    src = tmp_path / "s.json"
    src.write_text(json.dumps(storyboard_raw, ensure_ascii=False), "utf-8")
    main(["--workspace", str(tmp_path), "import", str(src)])
    _source_every_number(tmp_path)
    assert main(["--workspace", str(tmp_path), "check"]) == 0
    capsys.readouterr()

    main(["--workspace", str(tmp_path), "fact", "drop", "1"])
    code = main(["--workspace", str(tmp_path), "check"])

    out = capsys.readouterr().out
    assert code == 1
    assert "number_without_source" in out
