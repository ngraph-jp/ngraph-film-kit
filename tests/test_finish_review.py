"""Holes found in review of the finish step: each test pins one."""

import dataclasses
from pathlib import Path
from typing import Any

import pytest

from filmkit.animatic import build_animatic
from filmkit.checks import Rule, check_film
from filmkit.cli import main
from filmkit.cli_finish import song_end
from filmkit.facts import placeholders as fx_placeholders
from filmkit.finish import handoff
from filmkit.import_storyboard import import_storyboard
from filmkit.model import (
    AiClip,
    Film,
    Generated,
    MusicCue,
    MusicUse,
    Shown,
    Take,
    TakeId,
    Transition,
    TransitionKind,
)
from filmkit.narration import narration_cost
from filmkit.store import load_film, save_film


def _cut(raw: dict[str, Any], cut_id: str) -> dict[str, Any]:
    return next(c for c in raw["cuts"] if c["id"] == cut_id)


def _with_take(film: Film, clip_id: str, sec: float, start: float | None = None) -> Film:
    take = Take(
        TakeId("take-001"),
        f"clips/{clip_id}/take-001.mp4",
        "p",
        "m",
        "720p",
        sec,
        0.5,
        "",
        Generated(start_sec=start),
    )
    cuts = tuple(
        dataclasses.replace(
            c,
            clips=tuple(
                dataclasses.replace(k, takes=(take,), chosen=take.id)
                if isinstance(k, AiClip) and k.id == clip_id
                else k
                for k in c.clips
            ),
        )
        for c in film.cuts
    )
    return dataclasses.replace(film, cuts=cuts)


@pytest.mark.parametrize("style", ["message", "heading"])
def test_a_text_style_survives_line_breaks(storyboard_raw: dict[str, Any], style: str) -> None:
    c = _cut(storyboard_raw, "1-1")
    c["on_screen_text"], c["text_style"] = "手でつなぐ／未来へ", style

    html = build_animatic(import_storyboard(storyboard_raw), draft=True)

    assert f'class="clip ost {style}"' in html


def test_handoff_shows_the_key_frame_for_a_still(
    storyboard_raw: dict[str, Any], tmp_path: Path
) -> None:
    film = _with_take(import_storyboard(storyboard_raw), "1-1-1", 8)
    cuts = tuple(
        dataclasses.replace(
            c,
            clips=tuple(
                dataclasses.replace(k, shown=Shown.STILL) if isinstance(k, AiClip) else k
                for k in c.clips
            ),
        )
        for c in film.cuts
    )

    page = handoff(tmp_path, dataclasses.replace(film, cuts=cuts), True)[1].text

    assert "take-001.mp4" not in page


def test_handoff_copies_the_tables_and_the_render(
    storyboard_raw: dict[str, Any], tmp_path: Path
) -> None:
    save_film(tmp_path, import_storyboard(storyboard_raw))
    (tmp_path / "データ表.md").write_text("# データ表\n", "utf-8")
    (tmp_path / "修正台帳.md").write_text("# 修正台帳\n", "utf-8")
    render = tmp_path / "film.mp4"
    render.write_bytes(b"x")

    assert main(["--workspace", str(tmp_path), "handoff", "--render", str(render)]) == 0
    names = {p.name for p in (tmp_path / "handoff").iterdir()}
    assert {"データ表.md", "修正台帳.md", "film.mp4"} <= names


def test_check_reads_built_figures_for_numbers_and_template_words(
    storyboard_raw: dict[str, Any], tmp_path: Path
) -> None:
    save_film(tmp_path, import_storyboard(storyboard_raw))
    ws = ["--workspace", str(tmp_path)]
    assert main([*ws, "figure-new", "2-1-1", "--kind", "pair"]) == 0
    fig = tmp_path / "figures" / "2-1-1.html"

    assert main([*ws, "check"]) == 1
    html = fig.read_text("utf-8")
    for word in ("[[何の数字か]]", "[[こちら]]", "[[全国]]", "[[年・出どころ]]"):
        html = html.replace(word, "説明")
    fig.write_text(html.replace("[[00.0%]]", "38.2%"), "utf-8")
    edited = fig.read_text("utf-8")
    assert not fx_placeholders(edited)

    from filmkit import facts as fx

    figures = {"2-1-1": edited}
    film = load_film(tmp_path)
    assert film is not None
    assert ("2-1", "38.2", "38.2%") in fx.unsourced(film, (), figures)
    assert not fx.placeholders(edited)


def test_a_dissolve_needs_the_seconds_on_both_sides(storyboard_raw: dict[str, Any]) -> None:
    film = import_storyboard(storyboard_raw)
    cuts = tuple(
        dataclasses.replace(c, transition=Transition(TransitionKind.DISSOLVE, 0.8))
        if c.id == "1-2"
        else c
        for c in film.cuts
    )
    film = dataclasses.replace(film, cuts=cuts)
    short = _with_take(_with_take(film, "1-1-1", 6.0, start=0), "1-2-1", 9.0, start=0)
    roomy = _with_take(_with_take(film, "1-1-1", 8.0), "1-2-1", 9.0)

    found = {i.subject for i in check_film(short) if i.rule is Rule.DISSOLVE_TAKE}

    assert found == {"1-1-1", "1-2-1"}
    assert not [i for i in check_film(roomy) if i.rule is Rule.DISSOLVE_TAKE]


def test_credits_must_not_land_on_a_name_tag(storyboard_raw: dict[str, Any]) -> None:
    _cut(storyboard_raw, "2-1")["name_tag"] = "駅"
    film = import_storyboard(storyboard_raw)
    with_credits = dataclasses.replace(
        film, settings=dataclasses.replace(film.settings, credit_lines=("制作 A",))
    )

    assert not [i for i in check_film(film) if i.rule is Rule.CREDITS_OVER_TAG]
    assert [i for i in check_film(with_credits) if i.rule is Rule.CREDITS_OVER_TAG]


def test_the_song_ends_at_its_length_and_after_its_ring_out() -> None:
    cue = MusicCue("music/a.wav", MusicUse.CLEARED, "s", at_sec=2, from_sec=10, file_sec=100)

    assert song_end(cue) == 92
    assert song_end(dataclasses.replace(cue, length_sec=30)) == 32


def test_music_tail_runs_once(storyboard_raw: dict[str, Any], tmp_path: Path) -> None:
    cue = MusicCue("music/a-tail4s.wav", MusicUse.CLEARED, "s", 0, 0, 44, tail_sec=4)
    save_film(tmp_path, dataclasses.replace(import_storyboard(storyboard_raw), music=(cue,)))

    assert main(["--workspace", str(tmp_path), "music-tail", "1"]) == 1
    film = load_film(tmp_path)
    assert film is not None and film.music[0].tail_sec == 4


def test_narration_stops_at_the_cap(storyboard_raw: dict[str, Any], tmp_path: Path) -> None:
    film = import_storyboard(storyboard_raw)
    film = dataclasses.replace(
        film, settings=dataclasses.replace(film.settings, voice="ja-JP-Chirp3-HD-Aoede")
    )
    assert narration_cost(film) > 0
    save_film(tmp_path, film)
    ws = ["--workspace", str(tmp_path)]
    assert main([*ws, "set", "budget_usd", "0.000001"]) == 0

    assert main([*ws, "narrate"]) == 1
    assert not (tmp_path / "audio").exists()
