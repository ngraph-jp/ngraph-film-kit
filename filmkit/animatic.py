"""Build the film's Hyperframes composition (index.html) from film.json.

One slot per clip holds a placeholder card, then the key frame, then the chosen take, so the
timeline is built once and only the slot contents change. Figures, numbers and text are HTML.
"""

from __future__ import annotations

import json
from collections.abc import Container
from html import escape

from filmkit.clips import media_start, playback_rate
from filmkit.figures import figure_path
from filmkit.footage import is_video
from filmkit.model import (
    AiClip,
    BarChart,
    Clip,
    Cut,
    FigureClip,
    Film,
    FootageClip,
    Imported,
    MusicUse,
    Overlay,
    Shown,
    Take,
    TakeUse,
    Transition,
    TransitionKind,
)
from filmkit.music import VOICE_OFFSET_SEC, cue_length, duck_points, voice_intervals
from filmkit.narration import spoken_text
from filmkit.timeline import Slot, clip_slots, cut_length, cut_starts, film_length

GSAP_URL = "https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js"


class NotClearedForFinal(ValueError):
    """Material marked for reference only, which the delivered film can't use."""


class ReferenceMusicInFinal(NotClearedForFinal):
    pass


class ReferenceTakeInFinal(NotClearedForFinal):
    pass


TITLE_MAX_LARGE_LINES = 3
MODE_LABEL = {"still": "静", "motion": "動", "figure": "図"}

CSS = """
@font-face { font-family: "FilmMincho"; src: local("Hiragino Mincho ProN W3"), local("HiraMinProN-W3"); }
:root {
  --washi: #f2ede4; --ink: #1b1b1b; --indigo: #1f2a44; --amber: #c8873a;
  --display: "FilmMincho", "Noto Sans JP", serif; --body: "Noto Sans JP", sans-serif;
}
* { margin: 0; padding: 0; box-sizing: border-box; }
html, body { width: 1920px; height: 1080px; overflow: hidden; background: #000; }
#root { position: relative; width: 1920px; height: 1080px; overflow: hidden; font-family: var(--body); }
.clip { position: absolute; inset: 0; }
.slot { width: 1920px; height: 1080px; object-fit: cover; }
.placeholder { background: linear-gradient(135deg, #1f2a44, #0f1626); color: var(--washi); }
.placeholder.figure-ph { background: var(--washi); color: var(--ink); }
.ph-inner { position: absolute; left: 144px; top: 190px; width: 1000px; }
.ph-kind { font-size: 26px; letter-spacing: 0.2em; opacity: 0.7; margin-bottom: 18px; }
.ph-ja { font-family: var(--display); font-size: 40px; line-height: 1.45; }
.ph-en { font-size: 26px; opacity: 0.65; margin-top: 14px; font-style: italic; }
.ph-id { font-family: "JetBrains Mono", monospace; font-size: 24px; opacity: 0.6; margin-top: 18px; }
.chart { background: var(--washi); color: var(--ink); display: flex; align-items: center;
  justify-content: center; z-index: 5; }
.chart-inner { width: 1500px; }
.bar-row { display: flex; align-items: center; gap: 32px; margin: 28px 0; }
.bar-label { width: 320px; font-size: 40px; text-align: right; }
.bar-track { flex: 1; height: 56px; }
.bar { height: 100%; background: var(--indigo); }
.bar-value { width: 300px; font-size: 40px; font-family: var(--display); }
.chart-note { font-size: 28px; opacity: 0.7; margin-top: 40px; text-align: right; }
.figure { z-index: 1; }
.figure.over { z-index: 6; }
.overlay { z-index: 10; }
.ov-inner { position: absolute; left: 144px; bottom: 200px; background: rgba(242, 237, 228, 0.9);
  color: var(--ink); padding: 32px 48px; max-width: 1400px; }
.ov-text { font-family: var(--display); font-size: 80px; line-height: 1.2; }
.ov-note { font-size: 30px; margin-top: 14px; opacity: 0.75; }
.ost { z-index: 11; display: flex; align-items: center; justify-content: center; }
.ost p { font-family: var(--display); font-size: 72px; color: var(--washi); max-width: 1760px;
  text-align: center; line-height: 1.5; padding: 64px 168px;
  text-shadow: 0 2px 14px rgba(0, 0, 0, 0.85), 0 0 36px rgba(0, 0, 0, 0.55); }
.ost p span.line { display: block; }
.ost.on-washi p { color: var(--ink); text-shadow: none; }
.ost.title p { font-size: 132px; line-height: 1.35; }
.ost.title p span { display: block; }
.ost.title.many p { font-size: 84px; }
.ost.heading p { font-size: 120px; letter-spacing: 0.06em; }
.ost.heading p::after { content: ""; display: block; width: 160px; height: 4px; margin: 28px auto 0;
  background: var(--amber); }
.ost.message p { font-size: 64px; letter-spacing: 0.12em; line-height: 1.9; }
.credits { z-index: 16; }
.credits p { position: absolute; right: 120px; bottom: 170px; text-align: right; font-size: 26px;
  line-height: 1.7; color: #fff; background: rgba(15, 20, 32, 0.62); padding: 18px 28px; }
.credits p span { display: block; }
.tag { z-index: 11; }
.tag span { position: absolute; right: 144px; bottom: 140px; font-size: 34px; color: var(--washi);
  border-left: 6px solid var(--amber); padding: 6px 18px;
  text-shadow: 0 2px 12px rgba(0, 0, 0, 0.9), 0 0 4px rgba(0, 0, 0, 0.6); }
.tag.plate span { background: rgba(27, 53, 102, 0.6); color: #fff; border-left: none;
  padding: 10px 24px; text-shadow: none; }
.group { z-index: 12; }
.group span { position: absolute; left: 144px; top: 96px; font-size: 30px; color: var(--washi);
  letter-spacing: 0.15em; border-left: 6px solid var(--amber); padding: 8px 18px;
  text-shadow: 0 2px 12px rgba(0, 0, 0, 0.9), 0 0 4px rgba(0, 0, 0, 0.6); }
.draftlabel { z-index: 20; }
.draftlabel span { position: absolute; right: 48px; top: 36px; font-family: "JetBrains Mono", monospace;
  font-size: 22px; color: #fff; background: rgba(0, 0, 0, 0.55); padding: 6px 14px; }
.clipmark { z-index: 20; }
.clipmark span { position: absolute; left: 48px; top: 36px; font-size: 22px; color: #fff;
  padding: 6px 14px; background: rgba(0, 0, 0, 0.55); border-left: 6px solid var(--amber); }
.clipmark.still span { border-left-color: var(--washi); }
.transition { z-index: 15; pointer-events: none; }
.transition.dip { background: #000; }
.transition.flash { background: #fff; }
.transition.glitch .band { position: absolute; left: -40px; width: 2000px; mix-blend-mode: screen;
  opacity: 0; }
.sub { z-index: 20; }
.sub p { position: absolute; left: 160px; width: 1600px; bottom: 64px; text-align: center;
  font-size: 36px; color: #fff; }
.sub p span { background: rgba(0, 0, 0, 0.55); padding: 4px 16px; line-height: 1.6; }
"""


def build_animatic(
    film: Film,
    draft: bool,
    figures: frozenset[str] = frozenset(),
    credits: tuple[str, ...] = (),
) -> str:
    """Draft adds clip labels and narration subtitles for review; final leaves them out.

    figures: clip ids with a built figure file, mounted in place of (figure clips) or over
    (AI and footage clips) the clip. A cut with one leaves its number and title to the figure.

    credits: lines the licences ask for (footage, maps); shown after the film's own
    `credit_lines` over its last `credits_sec` seconds.

    A final build refuses music and takes marked for reference only.
    """
    if not draft and any(c.use is MusicUse.REFERENCE for c in film.music):
        raise ReferenceMusicInFinal(
            "music marked 'reference' can't go in the final film; replace it or mark it cleared"
        )
    if not draft and (held := reference_takes_in_use(film)):
        raise ReferenceTakeInFinal(
            f"takes marked 'reference' can't go in the final film: {', '.join(held)}; "
            "choose a cleared take"
        )
    elements: list[str] = []
    tweens: list[str] = []
    parts = {p.no: p for p in film.parts}
    starts = cut_starts(film)

    group_runs = _group_runs(film, starts)
    fade_in, hold_on = _dissolves(film)
    for index, (cut, start) in enumerate(zip(film.cuts, starts, strict=True)):
        length = cut_length(cut, film.settings)
        built = {k.id for k in cut.clips} & figures
        for slot in clip_slots(cut, start, length):
            if slot.clip.id in built:
                elements.append(_figure_mount(slot))
                if isinstance(slot.clip, FigureClip):
                    continue
            pre = fade_in.get(slot.clip.id, 0.0)
            post = hold_on.get(slot.clip.id, 0.0)
            track = 1 + index % 2 if pre else 0
            elements.append(_slot(slot, cut, pre, post, track))
            if pre:
                tweens.append(
                    f'tl.fromTo("#slot-{slot.clip.id}", {{ opacity: 0 }}, {{ opacity: 1, '
                    f'duration: {_n(2 * pre)}, ease: "none" }}, {_n(slot.start - pre)});'
                )
            if draft and film.settings.clip_marks and isinstance(slot.clip, AiClip):
                elements.append(_clip_mark(slot))
            if _is_still(slot.clip):
                tweens.append(
                    f'tl.fromTo("#slot-{slot.clip.id}", {{ scale: 1 }}, '
                    f'{{ scale: 1.06, duration: {_n(slot.duration)}, ease: "none" }}, {_n(slot.start)});'
                )
        if cut.transition is not None and cut.transition.kind is not TransitionKind.DISSOLVE:
            el, tw = _transition_layers(cut, cut.transition, start, built)
            elements += el
            tweens += tw
        el, tw = _cut_layers(
            cut, start, length, figure_built=bool(built), tag_plate=film.settings.tag_plate
        )
        elements += el
        tweens += tw
        if cut.id in group_runs:
            run_len = group_runs[cut.id]
            elements.append(
                _timed("div", f"grp-{cut.id}", "clip group", start, run_len, 3)
                + f'<span id="grp-{cut.id}-in">{escape(cut.group)}</span></div>'
            )
            tweens.append(_fade_in(f"#grp-{cut.id}-in", start + 0.2))
        if draft and film.settings.review_labels:
            part = parts.get(cut.part)
            part_name = f"第{cut.part}部 {part.name} ｜ " if part else ""
            label = f"{part_name}{cut.id} · {_n(length)}s · {MODE_LABEL[cut.mode.value]}"
            elements.append(
                _timed("div", f"lbl-{cut.id}", "clip draftlabel", start, length, 4)
                + f"<span>{escape(label)}</span></div>"
            )
        if draft:
            text = spoken_text(cut.narration) if film.settings.narrated else ""
            if text:
                elements.append(
                    _timed("div", f"sub-{cut.id}", "clip sub", start, length, 4)
                    + f"<p><span>{escape(text)}</span></p></div>"
                )
        if cut.voiced is not None and film.settings.narrated:
            elements.append(
                f'<audio id="vo-{cut.id}" src="{escape(cut.voiced.audio)}" '
                f'data-start="{_n(start + VOICE_OFFSET_SEC)}" '
                f'data-duration="{_n(cut.voiced.audio_sec)}" data-volume="1" '
                f'data-track-index="5"></audio>'
            )

    el, tw = _credits(film, credits)
    elements += el
    tweens += tw
    elements += _music(film)
    body = "\n      ".join(elements)
    script = "\n      ".join(tweens)
    return f"""<!doctype html>
<html lang="ja">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=1920, height=1080" />
    <title>{escape(film.title)}</title>
    <script src="{GSAP_URL}"></script>
    <style>{CSS}{_finish_css(film)}</style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{_n(film_length(film))}"
      data-width="1920" data-height="1080">
      {body}
    </div>
    <script>
      window.__timelines = window.__timelines || {{}};
      const tl = gsap.timeline({{ paused: true }});
      {script}
      window.__timelines["main"] = tl;
    </script>
  </body>
</html>
"""


def reference_takes_in_use(film: Film) -> tuple[str, ...]:
    """Clip ids whose take in use is an imported take marked for reference only."""
    return tuple(
        k.id
        for k in film.ai_clips()
        if (t := _take_used(k)) is not None
        and isinstance(t.origin, Imported)
        and t.origin.use is TakeUse.REFERENCE
    )


def _music(film: Film) -> list[str]:
    total = film_length(film)
    voices = voice_intervals(film)
    tags: list[str] = []
    for i, cue in enumerate(film.music, start=1):
        length = cue_length(cue, total)
        if length <= 0:
            continue
        lane = {
            "version": 1,
            "lanes": [
                {
                    "target": "volume",
                    "points": [
                        {"t": t, "v": v}
                        for t, v in duck_points(
                            voices, cue.at_sec, length, duck=film.settings.duck_level
                        )
                    ],
                }
            ],
        }
        tags.append(
            f'<audio id="music-{i}" src="{escape(cue.path)}" data-start="{_n(cue.at_sec)}" '
            f'data-duration="{_n(length)}" data-media-start="{_n(cue.from_sec)}" '
            f'data-volume="{_n(cue.volume)}" data-fade-in="{_n(cue.fade_in)}" '
            f'data-fade-out="{_n(cue.fade_out)}" data-track-index="{5 + i}" '
            f"data-automation='{json.dumps(lane, separators=(',', ':'))}'></audio>"
        )
    return tags


def _dissolves(film: Film) -> tuple[dict[str, float], dict[str, float]]:
    """For each dissolve: the next cut's first clip starts half the dissolve early, fading in,
    and the last cut's last clip plays on for the other half underneath it."""
    fade_in: dict[str, float] = {}
    hold_on: dict[str, float] = {}
    for before, cut in zip(film.cuts, film.cuts[1:], strict=False):
        tr = cut.transition
        if tr is None or tr.kind is not TransitionKind.DISSOLVE or not before.clips:
            continue
        fade_in[cut.clips[0].id] = tr.sec / 2
        hold_on[before.clips[-1].id] = tr.sec / 2
    return fade_in, hold_on


def _slot(slot: Slot, cut: Cut, pre: float = 0.0, post: float = 0.0, track: int = 0) -> str:
    clip = slot.clip
    sid = f"slot-{clip.id}"
    timing = (
        f'data-start="{_n(slot.start - pre)}" data-duration="{_n(slot.duration + pre + post)}" '
        f'data-track-index="{track}"'
    )
    if isinstance(clip, AiClip):
        take = _take_used(clip)
        if take is not None:
            rate = playback_rate(take)
            speed = "" if rate == 1 else f'data-playback-rate="{_n(rate)}" '
            return (
                f'<video id="{sid}" class="clip slot" src="{escape(take.path)}" {timing} '
                f'data-media-start="{_n(max(0.0, media_start(take, slot.duration) - pre))}" {speed}'
                f"muted playsinline></video>"
            )
        if clip.keyframe is not None:
            return f'<img id="{sid}" class="clip slot" src="{escape(clip.keyframe.path)}" {timing} alt="" />'
        kind, extra = f"AI映像 · {clip.planned_sec}s", ""
    elif isinstance(clip, FootageClip):
        if clip.footage is not None and is_video(clip.footage.path):
            return (
                f'<video id="{sid}" class="clip slot" src="{escape(clip.footage.path)}" {timing} '
                f'data-media-start="0" muted playsinline></video>'
            )
        if clip.footage is not None:
            return f'<img id="{sid}" class="clip slot" src="{escape(clip.footage.path)}" {timing} alt="" />'
        kind, extra = f"実写（素材待ち） · {clip.planned_sec}s", ""
    elif isinstance(cut.figure, BarChart) or (cut.on_screen_text and _washi(cut)):
        return f'<div id="{sid}" class="clip slot placeholder figure-ph" {timing}></div>'
    else:
        kind, extra = f"HTMLの図 · {clip.planned_sec}s", " figure-ph"
    return (
        f'<div id="{sid}" class="clip slot placeholder{extra}" {timing}><div class="ph-inner">'
        f'<p class="ph-kind">{escape(kind)}</p><p class="ph-ja">{escape(clip.visual_ja)}</p>'
        f'<p class="ph-en">{escape(clip.visual_en)}</p><p class="ph-id">{escape(clip.id)}</p>'
        f"</div></div>"
    )


def _figure_mount(slot: Slot) -> str:
    clip = slot.clip
    over = "" if isinstance(clip, FigureClip) else " over"
    return (
        f'<div id="fig-{clip.id}" class="clip figure{over}" data-composition-id="fig-{clip.id}" '
        f'data-composition-src="{figure_path(clip.id)}" data-start="{_n(slot.start)}" '
        f'data-duration="{_n(slot.duration)}" data-track-index="1" '
        f'data-width="1920" data-height="1080"></div>'
    )


def _cut_layers(
    cut: Cut, start: float, length: float, figure_built: bool = False, tag_plate: bool = False
) -> tuple[list[str], list[str]]:
    elements: list[str] = []
    tweens: list[str] = []
    fig = None if figure_built else cut.figure
    if isinstance(fig, BarChart):
        top = max((b.value for b in fig.bars), default=1.0) or 1.0
        rows = "".join(
            f'<div class="bar-row"><span class="bar-label">{escape(b.label)}</span>'
            f'<div class="bar-track"><div id="bar-{cut.id}-{i}" class="bar" '
            f'style="width: {round(b.value / top * 100, 1)}%"></div></div>'
            f'<span class="bar-value">{escape(b.display)}</span></div>'
            for i, b in enumerate(fig.bars)
        )
        note = f'<p class="chart-note">{escape(fig.note)}</p>' if fig.note else ""
        elements.append(
            _timed("div", f"chart-{cut.id}", "clip chart", start, length, 1)
            + f'<div class="chart-inner">{rows}{note}</div></div>'
        )
        tweens += [
            f'tl.from("#bar-{cut.id}-{i}", {{ scaleX: 0, transformOrigin: "left center", '
            f'duration: 0.8, ease: "power2.out" }}, {_n(start + 0.3 + i * 0.15)});'
            for i in range(len(fig.bars))
        ]
    elif isinstance(fig, Overlay):
        note = f'<p class="ov-note">{escape(fig.note)}</p>' if fig.note else ""
        elements.append(
            _timed("div", f"ov-{cut.id}", "clip overlay", start, length, 2)
            + f'<div id="ov-{cut.id}-in" class="ov-inner"><p class="ov-text">{escape(fig.text)}</p>'
            + f"{note}</div></div>"
        )
        tweens.append(_fade_in(f"#ov-{cut.id}-in", start + 0.5))
    if cut.on_screen_text and _washi(cut) and figure_built:
        pass  # the built figure shows the title text itself
    elif cut.on_screen_text and _washi(cut):
        lines = [t.strip() for t in cut.on_screen_text.split("／") if t.strip()]
        many = " many" if len(lines) > TITLE_MAX_LARGE_LINES else ""
        spans = "".join(
            f'<span id="ost-{cut.id}-l{i}">{escape(t)}</span>' for i, t in enumerate(lines)
        )
        elements.append(
            _timed("div", f"ost-{cut.id}", f"clip ost on-washi title{many}", start, length, 2)
            + f"<p>{spans}</p></div>"
        )
        tweens += [
            _fade_in(f"#ost-{cut.id}-l{i}", start + 0.4 + i * 0.7) for i in range(len(lines))
        ]
    elif "／" in cut.on_screen_text:
        lines = [t.strip() for t in cut.on_screen_text.split("／") if t.strip()]
        spans = "".join(
            f'<span id="ost-{cut.id}-l{i}" class="line">{escape(t)}</span>'
            for i, t in enumerate(lines)
        )
        elements.append(
            _timed("div", f"ost-{cut.id}", "clip ost", start, length, 2) + f"<p>{spans}</p></div>"
        )
        tweens += [
            _fade_in(f"#ost-{cut.id}-l{i}", start + 0.4 + i * 1.2) for i in range(len(lines))
        ]
    elif cut.on_screen_text and cut.text_style == "message":
        elements.append(
            _timed("div", f"ost-{cut.id}", "clip ost message", start, length, 2)
            + f'<p id="ost-{cut.id}-in">{escape(cut.on_screen_text)}</p></div>'
        )
        tweens += [
            f'tl.fromTo("#ost-{cut.id}-in", {{ opacity: 0 }}, {{ opacity: 1, duration: 1.2, '
            f'ease: "power1.out" }}, {_n(start + 0.5)});',
            f'tl.to("#ost-{cut.id}-in", {{ opacity: 0, duration: 1, ease: "power1.in" }}, '
            f"{_n(start + max(1.7, length - 1.2))});",
        ]
    elif cut.on_screen_text:
        style = " heading" if cut.text_style == "heading" else ""
        elements.append(
            _timed("div", f"ost-{cut.id}", f"clip ost{style}", start, length, 2)
            + f'<p id="ost-{cut.id}-in">{escape(cut.on_screen_text)}</p></div>'
        )
        tweens.append(_fade_in(f"#ost-{cut.id}-in", start + 0.4))
    if cut.name_tag:
        at = 0.0 if cut.tag_at is None else min(cut.tag_at, length - 1)
        until = length if cut.tag_until is None else min(cut.tag_until, length)
        elements.append(
            _timed(
                "div",
                f"tag-{cut.id}",
                "clip tag plate" if tag_plate else "clip tag",
                start + at,
                until - at,
                3,
            )
            + f'<span id="tag-{cut.id}-in">{escape(cut.name_tag)}</span></div>'
        )
        tweens.append(_fade_in(f"#tag-{cut.id}-in", start + at + (0.6 if at == 0 else 0)))
        if cut.tag_until is not None:
            tweens.append(
                f'tl.to("#tag-{cut.id}-in", {{ opacity: 0, duration: 0.4 }}, '
                f"{_n(start + until - 0.4)});"
            )
    return elements, tweens


def _credits(film: Film, licensed: tuple[str, ...]) -> tuple[list[str], list[str]]:
    """End credits over the film's last seconds: the film's own lines, then the licences'."""
    lines = tuple(dict.fromkeys((*film.settings.credit_lines, *licensed)))
    if not lines:
        return [], []
    total = film_length(film)
    sec = min(film.settings.credits_sec, total)
    rows = "".join(f"<span>{escape(t)}</span>" for t in lines)
    return (
        [
            _timed("div", "credits", "clip credits", total - sec, sec, 6)
            + f'<p id="credits-in">{rows}</p></div>'
        ],
        [
            f'tl.fromTo("#credits-in", {{ opacity: 0 }}, {{ opacity: 1, duration: 0.8 }}, '
            f"{_n(total - sec + 0.2)});"
        ],
    )


def _finish_css(film: Film) -> str:
    """One finishing grade over every picture (not the text laid over it)."""
    s = film.settings
    if (s.finish_brightness, s.finish_contrast, s.finish_saturation) == (1.0, 1.0, 1.0):
        return ""
    return (
        f"\n.slot {{ filter: brightness({s.finish_brightness:g}) "
        f"contrast({s.finish_contrast:g}) saturate({s.finish_saturation:g}); }}\n"
    )


GLITCH_BANDS = (  # top, height, colour, x shift: a fixed pattern, so every build is the same
    (120, 46, "rgba(0, 255, 255, 0.55)", -36),
    (310, 18, "rgba(255, 0, 170, 0.6)", 28),
    (520, 72, "rgba(0, 255, 120, 0.35)", -18),
    (760, 24, "rgba(255, 0, 170, 0.5)", 42),
    (930, 54, "rgba(0, 200, 255, 0.45)", -30),
)
SHAKE_X = (14, -10, 8, -5, 0)


def _transition_layers(
    cut: Cut, tr: Transition, start: float, built: Container[str]
) -> tuple[list[str], list[str]]:
    """An overlay across the boundary into the cut: half before it, half after (from 0 for the
    first cut). A glitch also shakes the cut's first clip."""
    half = tr.sec / 2
    begin = max(0.0, start - half)
    end = start + half
    tid = f"tr-{cut.id}"
    opened = f'<div id="{tid}" class="clip transition {tr.kind.value}" data-start="{_n(begin)}" '
    opened += f'data-duration="{_n(end - begin)}" data-track-index="13">'
    if tr.kind is TransitionKind.GLITCH:
        bands = "".join(
            f'<div id="{tid}-b{i}" class="band" style="top: {top}px; height: {h}px; '
            f'background: {colour}"></div>'
            for i, (top, h, colour, _) in enumerate(GLITCH_BANDS)
        )
        tweens: list[str] = []
        step = tr.sec / len(SHAKE_X)
        for i, (_, _, _, dx) in enumerate(GLITCH_BANDS):
            at = begin + (i % 3) * step
            tweens.append(
                f'tl.fromTo("#{tid}-b{i}", {{ opacity: 0, x: 0 }}, {{ opacity: 1, x: {dx}, '
                f'duration: {_n(step)}, ease: "steps(2)", yoyo: true, repeat: 1 }}, {_n(at)});'
            )
        first = cut.clips[0]
        target = (
            f"#fig-{first.id}"
            if first.id in built and isinstance(first, FigureClip)
            else (f"#slot-{first.id}")
        )
        for i, dx in enumerate(SHAKE_X):
            tweens.append(
                f'tl.to("{target}", {{ x: {dx}, duration: {_n(step)}, ease: "steps(1)" }}, '
                f"{_n(start + i * step)});"
            )
        return [opened + bands + "</div>"], tweens
    if begin < start:
        tweens = [
            f'tl.fromTo("#{tid}", {{ opacity: 0 }}, {{ opacity: 1, duration: {_n(start - begin)}, '
            f'ease: "power1.in" }}, {_n(begin)});',
            f'tl.to("#{tid}", {{ opacity: 0, duration: {_n(half)}, ease: "expo.out" }}, '
            f"{_n(start)});",
        ]
    else:
        tweens = [
            f'tl.fromTo("#{tid}", {{ opacity: 1 }}, {{ opacity: 0, duration: {_n(half)}, '
            f'ease: "expo.out" }}, {_n(start)});'
        ]
    return [opened + "</div>"], tweens


SHOWN_MARK = {Shown.VIDEO: "AI動画", Shown.STILL: "静止画"}


def _clip_mark(slot: Slot) -> str:
    clip = slot.clip
    assert isinstance(clip, AiClip)
    return (
        _timed(
            "div",
            f"mark-{clip.id}",
            f"clip clipmark {clip.shown.value}",
            slot.start,
            slot.duration,
            4,
        )
        + f"<span>{SHOWN_MARK[clip.shown]} · {escape(clip.id)}</span></div>"
    )


def _take_used(clip: AiClip) -> Take | None:
    if clip.shown is Shown.STILL:
        return None
    return next((t for t in clip.takes if t.id == clip.chosen), None)


def _is_still(clip: Clip) -> bool:
    """A photo or key frame on screen, which gets a slow zoom so it doesn't look frozen."""
    if isinstance(clip, AiClip):
        return _take_used(clip) is None and clip.keyframe is not None
    if isinstance(clip, FootageClip):
        return clip.footage is not None and not is_video(clip.footage.path)
    return False


def _washi(cut: Cut) -> str:
    return " on-washi" if all(isinstance(k, FigureClip) for k in cut.clips) else ""


def _group_runs(film: Film, starts: tuple[float, ...]) -> dict[str, float]:
    """A group heading starts a section that runs until the next heading, the next part, or a
    pause (a cut with nothing on it: no narration, text, name tag or number).

    Maps the heading's cut id to the section's length.
    """
    runs: dict[str, float] = {}
    current: Cut | None = None
    for cut, start in zip(film.cuts, starts, strict=True):
        if cut.group or _is_pause(cut) or (current is not None and cut.part != current.part):
            current = cut if cut.group else None
        if current is not None:
            first = starts[film.cuts.index(current)]
            runs[current.id] = round(start + cut_length(cut, film.settings) - first, 3)
    return runs


def _is_pause(cut: Cut) -> bool:
    return not (cut.narration or cut.on_screen_text or cut.name_tag or cut.figure or cut.group)


def _timed(tag: str, element_id: str, cls: str, start: float, duration: float, track: int) -> str:
    return (
        f'<{tag} id="{element_id}" class="{cls}" data-start="{_n(start)}" '
        f'data-duration="{_n(duration)}" data-track-index="{track}">'
    )


def _fade_in(selector: str, at: float) -> str:
    return (
        f'tl.from("{selector}", {{ opacity: 0, y: 24, duration: 0.6, ease: "power2.out" }}, '
        f"{_n(at)});"
    )


def _n(x: float) -> str:
    return f"{round(x, 3):g}"
