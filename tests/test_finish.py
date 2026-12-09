import dataclasses
import re
from pathlib import Path
from typing import Any

import pytest

from filmkit.animatic import build_animatic
from filmkit.beats import stretch_to
from filmkit.checks import Rule, check_film
from filmkit.cli import main
from filmkit.finish import handoff, tail_filter
from filmkit.import_storyboard import StoryboardError, import_storyboard
from filmkit.store import load_film, save_film
from filmkit.timeline import film_length


def _cut(raw: dict[str, Any], cut_id: str) -> dict[str, Any]:
    return next(c for c in raw["cuts"] if c["id"] == cut_id)


def test_end_credits_sit_over_the_last_seconds(storyboard_raw: dict[str, Any]) -> None:
    film = import_storyboard(storyboard_raw)
    assert 'id="credits"' not in build_animatic(film, draft=True)
    s = dataclasses.replace(film.settings, credit_lines=("制作 NGraph",), credits_sec=5.0)
    film = dataclasses.replace(film, settings=s)

    html = build_animatic(film, draft=False, credits=("地図 国土地理院",))

    m = re.search(r'id="credits" class="clip credits" data-start="([\d.]+)"', html)
    assert m and float(m.group(1)) == film_length(film) - 5
    assert html.index("制作 NGraph") < html.index("地図 国土地理院")


def test_one_finishing_grade_over_the_pictures(storyboard_raw: dict[str, Any]) -> None:
    film = import_storyboard(storyboard_raw)
    assert "brightness(" not in build_animatic(film, draft=True)
    s = dataclasses.replace(film.settings, finish_brightness=1.1, finish_saturation=0.9)

    html = build_animatic(dataclasses.replace(film, settings=s), draft=True)

    assert ".slot { filter: brightness(1.1) contrast(1) saturate(0.9); }" in html


def test_a_message_fades_in_and_out_and_has_no_punctuation(storyboard_raw: dict[str, Any]) -> None:
    c = _cut(storyboard_raw, "1-1")
    c["on_screen_text"], c["text_style"] = "手で、つなぐ。", "message"
    film = import_storyboard(storyboard_raw)

    html = build_animatic(film, draft=True)

    assert 'class="clip ost message"' in html
    assert 'tl.to("#ost-1-1-in", { opacity: 0' in html
    assert any(i.rule is Rule.MESSAGE_PUNCTUATION for i in check_film(film))


def test_a_heading_is_large_with_a_rule(storyboard_raw: dict[str, Any]) -> None:
    c = _cut(storyboard_raw, "1-1")
    c["on_screen_text"], c["text_style"] = "第一章", "heading"

    html = build_animatic(import_storyboard(storyboard_raw), draft=True)

    assert 'class="clip ost heading"' in html


def test_an_unknown_text_style_is_refused(storyboard_raw: dict[str, Any]) -> None:
    _cut(storyboard_raw, "1-1")["text_style"] = "big"
    with pytest.raises(StoryboardError):
        import_storyboard(storyboard_raw)


def test_a_name_tag_can_come_in_and_go_mid_cut(storyboard_raw: dict[str, Any]) -> None:
    c = _cut(storyboard_raw, "1-2")
    c["tag_at"], c["tag_until"] = 7, 11
    film = import_storyboard(storyboard_raw)

    html = build_animatic(film, draft=True)

    m = re.search(
        r'id="tag-1-2" class="clip tag" data-start="([\d.]+)" data-duration="([\d.]+)"', html
    )
    assert m and (float(m.group(1)), float(m.group(2))) == (13, 4)
    assert 'tl.to("#tag-1-2-in", { opacity: 0' in html
    assert not any(i.rule is Rule.TAG_TIMES for i in check_film(film))
    c["tag_at"], c["tag_until"] = 20, None
    late = import_storyboard(storyboard_raw)
    assert any(i.rule is Rule.TAG_TIMES for i in check_film(late))
    m = re.search(r'id="tag-1-2"[^>]*data-duration="([\d.-]+)"', build_animatic(late, draft=True))
    assert m and float(m.group(1)) >= 1  # kept inside the cut, never a negative length
    c["tag_at"], c["tag_until"] = 8, 5
    with pytest.raises(StoryboardError):
        import_storyboard(storyboard_raw)


def test_the_film_stretches_to_end_with_its_music(storyboard_raw: dict[str, Any]) -> None:
    film = import_storyboard(storyboard_raw)
    start = film_length(film)

    longer, moves = stretch_to(film, start + 1.3)
    shorter, _ = stretch_to(film, start - 0.6)

    assert film_length(longer) == pytest.approx(start + 1.3)
    assert film_length(shorter) == pytest.approx(start - 0.6)
    assert moves
    for cut in longer.cuts:
        assert sum(k.planned_sec for k in cut.clips) == pytest.approx(cut.planned_sec)


def test_the_tail_rings_on_the_end_only() -> None:
    f = tail_filter(120.0, 4.0)

    assert "apad=pad_dur=4" in f
    assert "volume=enable='lt(t,119)':volume=0" in f
    assert "afade=t=out:st=120:d=4" in f


def test_handoff_lists_every_shot_and_source(
    storyboard_raw: dict[str, Any], tmp_path: Path
) -> None:
    film = import_storyboard(storyboard_raw)
    s = dataclasses.replace(film.settings, credit_lines=("音楽 Suno で制作",))
    pages = {p.name: p.text for p in handoff(tmp_path, dataclasses.replace(film, settings=s), True)}

    assert set(pages) == {"作り方.md", "素材一覧.md", "出どころ.md"}
    for clip_id in ("1-1-1", "1-2-1", "1-2-2", "2-1-1"):
        assert f"| {clip_id} |" in pages["素材一覧.md"]
    assert "音楽 Suno で制作" in pages["出どころ.md"]


def test_new_settings_and_cut_fields_are_saved(
    storyboard_raw: dict[str, Any], tmp_path: Path
) -> None:
    c = _cut(storyboard_raw, "1-2")
    c["tag_at"], c["text_style"] = 2, "heading"
    film = import_storyboard(storyboard_raw)
    save_film(tmp_path, film)
    assert main(["--workspace", str(tmp_path), "set", "credit_lines", "制作 A | 音楽 B"]) == 0
    assert main(["--workspace", str(tmp_path), "set", "finish_contrast", "0.9"]) == 0

    loaded = load_film(tmp_path)

    assert loaded is not None
    assert loaded.settings.credit_lines == ("制作 A", "音楽 B")
    assert loaded.settings.finish_contrast == 0.9
    cut = next(c for c in loaded.cuts if c.id == "1-2")
    assert (cut.tag_at, cut.text_style) == (2, "heading")


def test_fit_music_needs_a_track_or_an_end(storyboard_raw: dict[str, Any], tmp_path: Path) -> None:
    save_film(tmp_path, import_storyboard(storyboard_raw))
    ws = ["--workspace", str(tmp_path)]

    assert main([*ws, "fit-music"]) == 1
    assert main([*ws, "fit-music", "--end", "28", "--apply"]) == 0
    film = load_film(tmp_path)
    assert film is not None and film_length(film) == pytest.approx(28)


@pytest.mark.parametrize("kind", ["rank-roll", "pair"])
def test_a_figure_starts_from_a_template(
    kind: str, storyboard_raw: dict[str, Any], tmp_path: Path
) -> None:
    save_film(tmp_path, import_storyboard(storyboard_raw))
    ws = ["--workspace", str(tmp_path)]

    assert main([*ws, "figure-new", "2-1-1", "--kind", kind]) == 0
    html = (tmp_path / "figures" / "2-1-1.html").read_text("utf-8")
    assert 'data-composition-id="fig-2-1-1"' in html and 'data-duration="8"' in html
    assert 'window.__timelines["fig-2-1-1"]' in html and "{{" not in html
    assert main([*ws, "figure-new", "2-1-1", "--kind", kind]) == 1  # never overwrites
