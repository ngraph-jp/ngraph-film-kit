import dataclasses
from pathlib import Path
from typing import Any

import pytest

from filmkit import facts as fx
from filmkit.cli import main
from filmkit.clips import GRADE_FILTER
from filmkit.costs import log_cost
from filmkit.import_storyboard import import_storyboard
from filmkit.store import load_film, save_film
from filmkit.tags import tag_name, tag_rows


def test_every_number_on_screen_needs_a_fact(storyboard_raw: dict[str, Any]) -> None:
    film = import_storyboard(storyboard_raw)

    missing = fx.unsourced(film, ())

    assert ("1-2", "51", "全国の51%") in missing
    assert ("2-1", "2", "2時間51分") in missing
    facts = fx.add((), "全国の51%（1895年）", "農商務統計表", "1895")
    assert all(
        cut != "1-2" or num not in ("51", "1895") for cut, num, _ in fx.unsourced(film, facts)
    )


def test_a_fact_can_be_limited_to_its_cuts(storyboard_raw: dict[str, Any]) -> None:
    film = import_storyboard(storyboard_raw)
    facts = fx.add((), "全国の51%（1895年）", "農商務統計表", "1895", cuts=("2-1",))

    assert ("1-2", "51", "全国の51%") in fx.unsourced(film, facts)


def test_a_fact_needs_a_number_a_source_and_a_year() -> None:
    with pytest.raises(fx.FactError, match="no number"):
        fx.add((), "全国トップクラス", "x", "2020")
    with pytest.raises(fx.FactError, match="source"):
        fx.add((), "全国1位", "", "2020")


def test_the_fact_table_is_written_for_people(tmp_path: Path) -> None:
    facts = fx.add((), "経済成長率 全国1位（2023年度）", "内閣府 県民経済計算", "2023年度",
                   url="https://example.org/t", note="名目")  # fmt: skip

    path = fx.save(tmp_path, facts, "ja")

    assert path.name == "データ表.md"
    assert "[内閣府 県民経済計算](https://example.org/t)" in path.read_text("utf-8")
    assert fx.load(tmp_path) == facts


def test_a_tag_must_name_what_the_shot_shows(storyboard_raw: dict[str, Any]) -> None:
    film = import_storyboard(storyboard_raw)

    rows = tag_rows(film)

    assert [(r.cut, r.name, r.matches) for r in rows] == [("1-2", "職人", False)]
    cut = film.cuts[1]
    clip = dataclasses.replace(cut.clips[0], visual_ja="職人の手")
    fixed_cut = dataclasses.replace(cut, clips=(clip, *cut.clips[1:]))
    fixed = dataclasses.replace(film, cuts=(film.cuts[0], fixed_cut, film.cuts[2]))
    assert tag_rows(fixed)[0].matches


def test_tag_names_drop_the_town_and_notes() -> None:
    assert tag_name("気比神宮　敦賀市") == "気比神宮"
    assert tag_name("三方五湖 美浜町・若狭町") == "三方五湖"
    assert tag_name("東京タワー（港区）") == "東京タワー"


def test_tags_command_fails_on_a_tag_over_the_wrong_shot(
    tmp_path: Path, storyboard_raw: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    save_film(tmp_path, import_storyboard(storyboard_raw))

    assert main(["--workspace", str(tmp_path), "tags"]) == 1
    assert "?? 1-2" in capsys.readouterr().out


def test_paid_steps_stop_at_the_cap(
    tmp_path: Path, storyboard_raw: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    save_film(tmp_path, import_storyboard(storyboard_raw))
    ws = ["--workspace", str(tmp_path)]
    assert main([*ws, "set", "budget_usd", "0.05"]) == 0
    film = load_film(tmp_path)
    assert film is not None and film.settings.budget_usd == 0.05
    log_cost(tmp_path, "keyframe", "m", "1-1-1", 1, "image", 0.04)
    main([*ws, "style", "--look", "warm film", "--avoid", "text"])
    capsys.readouterr()

    code = main([*ws, "keyframe", "1-1-1", "1-2-1"])

    out = capsys.readouterr().out
    assert code == 1
    assert "would pass the cap" in out
    assert main([*ws, "set", "budget_usd", "off"]) == 0


def test_the_grade_softens_and_adds_grain() -> None:
    assert "gblur" in GRADE_FILTER and "noise" in GRADE_FILTER and "saturation=0.82" in GRADE_FILTER
