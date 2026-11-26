import copy
import dataclasses
import re
from typing import Any

from filmkit.animatic import build_animatic
from filmkit.import_storyboard import import_storyboard
from filmkit.model import AiClip, Film, Keyframe, Narration, Take, TakeId
from filmkit.narration import text_hash
from filmkit.timeline import clip_slots


def _film(raw: dict[str, Any]) -> Film:
    return import_storyboard(raw)


def _attr(html: str, element_id: str, name: str) -> str:
    m = re.search(rf'id="{re.escape(element_id)}"[^>]*\b{name}="([^"]*)"', html)
    assert m, f"{element_id} {name} not found"
    return m.group(1)


def test_root_duration_is_film_length(storyboard_raw: dict[str, Any]) -> None:
    html = build_animatic(_film(storyboard_raw), draft=True)

    assert _attr(html, "root", "data-duration") == "27"
    assert 'window.__timelines["main"]' in html


def test_one_slot_per_clip_in_sequence(storyboard_raw: dict[str, Any]) -> None:
    html = build_animatic(_film(storyboard_raw), draft=True)

    assert _attr(html, "slot-1-2-1", "data-start") == "6"
    assert _attr(html, "slot-1-2-2", "data-start") == "13"
    assert _attr(html, "slot-1-2-2", "data-duration") == "6"
    assert _attr(html, "slot-2-1-1", "data-start") == "19"


def test_last_clip_stretches_when_narration_runs_long(storyboard_raw: dict[str, Any]) -> None:
    film = _film(storyboard_raw)
    cut = film.cuts[1]
    voiced = dataclasses.replace(
        cut, voiced=Narration(text_hash(cut.narration), "audio/1-2.wav", 14.0)
    )

    slots = clip_slots(voiced, start=6.0, length=14.6)

    assert [(s.start, s.duration) for s in slots] == [(6.0, 7.0), (13.0, 7.6)]


def test_slot_shows_placeholder_then_keyframe_then_take(storyboard_raw: dict[str, Any]) -> None:
    film = _film(storyboard_raw)
    html = build_animatic(film, draft=True)
    assert "Snowy morning" in html
    assert 'src="clips/' not in html

    clip = film.cuts[0].clips[0]
    assert isinstance(clip, AiClip)
    with_kf = dataclasses.replace(clip, keyframe=Keyframe("clips/1-1-1/keyframe-001.png"))
    film_kf = dataclasses.replace(
        film, cuts=(dataclasses.replace(film.cuts[0], clips=(with_kf,)), *film.cuts[1:])
    )
    assert '<img id="slot-1-1-1"' in build_animatic(film_kf, draft=True)

    take = Take(TakeId("take-001"), "clips/1-1-1/take-001.mp4", "p", "m", "1080p", 7, 0.7, "t")
    with_take = dataclasses.replace(with_kf, takes=(take,), chosen=take.id)
    film_take = dataclasses.replace(
        film, cuts=(dataclasses.replace(film.cuts[0], clips=(with_take,)), *film.cuts[1:])
    )
    html_take = build_animatic(film_take, draft=True)
    assert '<video id="slot-1-1-1"' in html_take
    assert 'src="clips/1-1-1/take-001.mp4"' in html_take
    assert "muted" in html_take


def test_figures_overlays_and_tags(storyboard_raw: dict[str, Any]) -> None:
    html = build_animatic(_film(storyboard_raw), draft=False)

    assert "全国の51%" in html and "1895年" in html
    assert "2時間51分" in html and 'id="chart-2-1"' in html
    assert "職人" in html
    assert "Strategy 1" in html


def test_draft_shows_narration_subtitles_final_does_not(storyboard_raw: dict[str, Any]) -> None:
    film = _film(storyboard_raw)

    assert "人は手を動かした。" in build_animatic(film, draft=True)
    assert "人は手を動かした。" not in build_animatic(film, draft=False)


def test_voiced_cut_gets_an_audio_track(storyboard_raw: dict[str, Any]) -> None:
    film = _film(storyboard_raw)
    cut = film.cuts[1]
    voiced = dataclasses.replace(
        cut, voiced=Narration(text_hash(cut.narration), "audio/1-2.wav", 3.2)
    )
    film = dataclasses.replace(film, cuts=(film.cuts[0], voiced, film.cuts[2]))

    html = build_animatic(film, draft=False)

    assert '<audio id="vo-1-2"' in html
    assert 'src="audio/1-2.wav"' in html


def test_text_is_escaped_and_ids_unique(storyboard_raw: dict[str, Any]) -> None:
    storyboard_raw["cuts"][0]["clips"][0]["visual_en"] = '<script>alert("x")</script>'
    html = build_animatic(_film(storyboard_raw), draft=True)

    assert '<script>alert("x")' not in html
    ids = re.findall(r'\bid="([^"]+)"', html)
    assert len(ids) == len(set(ids))


def test_figure_card_text_is_large_with_one_line_per_slash(storyboard_raw: dict[str, Any]) -> None:
    film = _film(storyboard_raw)
    cut = dataclasses.replace(film.cuts[2], on_screen_text="AXの推進／人への投資")
    html = build_animatic(dataclasses.replace(film, cuts=(*film.cuts[:2], cut)), draft=True)

    assert 'class="clip ost on-washi title"' in html
    assert re.search(r'<span id="ost-2-1-l0">AXの推進</span>', html)
    assert re.search(r'<span id="ost-2-1-l1">人への投資</span>', html)
    assert html.index('"#ost-2-1-l0"') < html.index('"#ost-2-1-l1"')


def test_text_over_footage_stays_one_line(storyboard_raw: dict[str, Any]) -> None:
    film = _film(storyboard_raw)
    cut = dataclasses.replace(film.cuts[0], on_screen_text="技術を磨き、次の産業へ。")
    html = build_animatic(dataclasses.replace(film, cuts=(cut, *film.cuts[1:])), draft=True)

    assert '<p id="ost-1-1-in">技術を磨き、次の産業へ。</p>' in html


def test_figure_card_with_title_text_has_no_description_behind_it(
    storyboard_raw: dict[str, Any],
) -> None:
    film = _film(storyboard_raw)
    cut = dataclasses.replace(film.cuts[2], on_screen_text="嶺北｜嶺南", figure=None)
    html = build_animatic(dataclasses.replace(film, cuts=(*film.cuts[:2], cut)), draft=True)

    slot = re.search(r'<div id="slot-2-1-1"[^>]*>(.*?)</div>', html)
    assert slot and slot.group(1) == ""


def test_many_title_lines_use_a_smaller_size(storyboard_raw: dict[str, Any]) -> None:
    film = _film(storyboard_raw)
    cut = dataclasses.replace(film.cuts[2], on_screen_text="一／二／三／四／五")
    html = build_animatic(dataclasses.replace(film, cuts=(*film.cuts[:2], cut)), draft=True)

    assert 'class="clip ost on-washi title many"' in html


def _rule(html: str, selector: str) -> str:
    m = re.search(re.escape(selector) + r" \{([^}]*)\}", html)
    assert m, selector
    return m.group(1)


def test_on_screen_text_has_a_soft_backing_so_it_reads_on_light_images(
    storyboard_raw: dict[str, Any],
) -> None:
    html = build_animatic(_film(storyboard_raw), draft=False)

    assert "radial-gradient" in _rule(html, ".ost p")
    assert "background: none" in _rule(html, ".ost.on-washi p")


def test_the_text_backing_stays_dark_out_to_the_ends_of_the_line(
    storyboard_raw: dict[str, Any],
) -> None:
    # 5-17 in v9: the first character sat where the backing had faded, over a white menu card
    html = build_animatic(_film(storyboard_raw), draft=False)

    stops = re.findall(r"rgba\([^)]*, ([\d.]+)\) (\d+)%", _rule(html, ".ost p"))
    dark = [int(at) for alpha, at in stops if float(alpha) >= 0.65]
    assert dark and max(dark) >= 70


def test_name_tags_have_a_backing_so_they_read_on_bright_footage(
    storyboard_raw: dict[str, Any],
) -> None:
    html = build_animatic(_film(storyboard_raw), draft=False)

    alpha = re.search(r"background: rgba\([^)]*, ([\d.]+)\)", _rule(html, ".tag span"))
    assert alpha and float(alpha.group(1)) >= 0.7


def test_a_scenery_pause_ends_the_group_heading(storyboard_raw: dict[str, Any]) -> None:
    raw = copy.deepcopy(storyboard_raw)
    heading = raw["cuts"][-1]
    pause = copy.deepcopy(heading)
    pause.update(
        id="2-2", sec=3, narration="", on_screen_text="", name_tag="", chart=None, group=""
    )
    pause["clips"] = [
        {"id": "2-2-1", "sec": 3, "kind": "AIで作る", "visual_ja": "景色", "visual_en": "Scenery"}
    ]
    raw["cuts"].append(pause)
    film = _film(raw)

    html = build_animatic(film, draft=False)

    assert float(_attr(html, f"grp-{heading['id']}", "data-duration")) == heading["sec"]


def test_text_over_footage_breaks_at_the_slash_one_line_at_a_time(
    storyboard_raw: dict[str, Any],
) -> None:
    raw = copy.deepcopy(storyboard_raw)
    cut = next(c for c in raw["cuts"] if c["id"] == "1-2")
    cut["on_screen_text"] = "生きるとは、つくること。／福井で、つくる。"

    html = build_animatic(import_storyboard(raw), draft=True)

    assert '<span id="ost-1-2-l0" class="line">生きるとは、つくること。</span>' in html
    assert '<span id="ost-1-2-l1" class="line">福井で、つくる。</span>' in html
    assert '"#ost-1-2-l1"' in html
