"""A storyboard page to open in a browser: the storyboard text with each clip's images."""

from __future__ import annotations

import os
from html import escape
from pathlib import Path
from urllib.parse import quote

from filmkit.figures import figure_path
from filmkit.footage import is_video
from filmkit.model import AiClip, BarChart, Clip, Cut, Film, FootageClip, Overlay
from filmkit.references import clip_references

PAGE_NAMES = {"ja": "絵コンテ_画像付き.html", "en": "storyboard.html"}

MODE_NAMES = {
    "ja": {"still": "静", "motion": "動", "figure": "図"},
    "en": {"still": "still", "motion": "motion", "figure": "figure"},
}

LABELS: dict[str, dict[str, str]] = {
    "ja": {
        "part": "第{no}部",
        "narration": "ナレーション",
        "text": "画面の文字",
        "tag": "名前の札",
        "number": "数字",
        "now": "いまの絵",
        "none": "まだ無い",
        "figure": "図（編集で作る）",
        "refs": "参考",
        "no_refs": "参考の画像なし",
        "built": "作った図",
        "video": "AI動画",
        "still": "静止画",
        "counts": "AI動画 {videos}本（計 {seconds} 秒） · 静止画 {stills}枚",
    },
    "en": {
        "part": "Part {no}",
        "narration": "Narration",
        "text": "On-screen text",
        "tag": "Name tag",
        "number": "Number",
        "now": "Now",
        "none": "none yet",
        "figure": "figure (built in the edit)",
        "refs": "References",
        "no_refs": "no reference images",
        "built": "Built figure",
        "video": "AI video",
        "still": "still",
        "counts": "AI video: {videos} clips ({seconds} s) · stills: {stills}",
    },
}

CSS = """
body { font-family: "Noto Sans JP", "Hiragino Sans", sans-serif; margin: 0; background: #f4f1ea;
  color: #1b1b1b; }
main { max-width: 1280px; margin: 0 auto; padding: 32px; }
h1 { font-size: 28px; margin: 0 0 24px; }
h2 { font-size: 22px; margin: 48px 0 4px; border-bottom: 3px solid #1f3a5f; padding-bottom: 6px; }
.summary { color: #555; margin: 0 0 16px; }
.cut { background: #fff; border-radius: 8px; padding: 16px 20px; margin: 16px 0; }
.cut h3 { font-size: 16px; margin: 0 0 8px; color: #1f3a5f; }
.cut dl { display: grid; grid-template-columns: 9em 1fr; gap: 4px 12px; margin: 0 0 12px; }
.cut dt { color: #777; } .cut dd { margin: 0; }
.clip { display: grid; grid-template-columns: 360px 1fr; gap: 16px; border-top: 1px solid #eee;
  padding-top: 12px; margin-top: 12px; }
.clip .id { font-family: monospace; color: #777; }
.clip .en { color: #777; font-size: 13px; }
.now img, .now video { width: 360px; aspect-ratio: 16 / 9; object-fit: cover; border-radius: 4px;
  background: #ddd; }
.empty { width: 360px; aspect-ratio: 16 / 9; display: flex; align-items: center;
  justify-content: center; background: #e6e1d6; color: #888; border-radius: 4px; }
.refs { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 8px; }
.ref img { height: 90px; border-radius: 3px; }
.ref.main img { height: 160px; outline: 3px solid #c8963e; }
.label { font-size: 12px; color: #777; margin: 8px 0 0; }
.counts { color: #555; margin: -12px 0 16px; }
.shown { display: inline-block; font-size: 12px; padding: 1px 8px; border-radius: 3px;
  margin-left: 6px; vertical-align: 1px; }
.shown.video { background: #1f3a5f; color: #fff; }
.shown.still { background: #e6e1d6; color: #1b1b1b; border: 1px solid #c9c1b0; }
"""


def build_storyboard_page(
    film: Film,
    workspace: Path,
    references: Path | None,
    lang: str,
    figures: frozenset[str] = frozenset(),
) -> str:
    t = LABELS[lang]
    parts = {p.no: p for p in film.parts}
    videos = film.video_clips()
    counts = t["counts"].format(
        videos=len(videos),
        seconds=sum(k.planned_sec for k in videos),
        stills=len(film.ai_clips()) - len(videos),
    )
    body: list[str] = [f"<h1>{escape(film.title)}</h1>", f'<p class="counts">{counts}</p>']
    current_part = None
    for cut in film.cuts:
        if cut.part != current_part:
            current_part = cut.part
            part = parts.get(cut.part)
            name = f" {escape(part.name)}" if part else ""
            body.append(f"<h2>{t['part'].format(no=cut.part)}{name}</h2>")
            if part and part.summary:
                body.append(f'<p class="summary">{escape(part.summary)}</p>')
        body.append(_cut(cut, workspace, references, lang, figures))
    return (
        f'<!doctype html>\n<html lang="{lang}">\n<head>\n<meta charset="UTF-8" />\n'
        f"<title>{escape(film.title)}</title>\n<style>{CSS}</style>\n</head>\n"
        f"<body>\n<main>\n" + "\n".join(body) + "\n</main>\n</body>\n</html>\n"
    )


def _cut(
    cut: Cut, workspace: Path, references: Path | None, lang: str, figures: frozenset[str]
) -> str:
    t = LABELS[lang]
    rows = [
        (t["narration"], cut.narration),
        (t["text"], cut.on_screen_text),
        (t["tag"], cut.name_tag),
        (t["number"], _figure_text(cut)),
    ]
    dl = "".join(f"<dt>{k}</dt><dd>{escape(v)}</dd>" for k, v in rows if v)
    clips = "".join(_clip(k, workspace, references, lang, k.id in figures) for k in cut.clips)
    head = f"{escape(cut.id)} · {cut.planned_sec}s · {MODE_NAMES[lang][cut.mode.value]}"
    return (
        f'<section class="cut" id="cut-{escape(cut.id)}">'
        f"<h3>{head}</h3><dl>{dl}</dl>{clips}</section>"
    )


def _figure_text(cut: Cut) -> str:
    if isinstance(cut.figure, Overlay):
        return f"{cut.figure.text}（{cut.figure.note}）" if cut.figure.note else cut.figure.text
    if isinstance(cut.figure, BarChart):
        return " / ".join(f"{b.label} {b.display}" for b in cut.figure.bars)
    return ""


def _clip(clip: Clip, workspace: Path, references: Path | None, lang: str, built: bool) -> str:
    t = LABELS[lang]
    refs = clip_references(references, clip.id) if references else ()
    thumbs = "".join(
        f'<a class="ref{" main" if i == 0 else ""}" href="{_src(workspace, p)}">'
        f'<img src="{_src(workspace, p)}" alt="" loading="lazy" /></a>'
        for i, p in enumerate(refs)
    )
    refs_html = (
        f'<p class="label">{t["refs"]}</p><div class="refs">{thumbs}</div>'
        if refs
        else f'<p class="label">{t["no_refs"]}</p>'
    )
    fig = figure_path(clip.id)
    figure = f'<p class="label">{t["built"]}: <a href="{fig}">{fig}</a></p>' if built else ""
    return (
        f'<div class="clip" id="clip-{escape(clip.id)}">'
        f'<div class="now">{_now(clip, lang)}<p class="label">{t["now"]}</p>{figure}</div>'
        f'<div><p><span class="id">{escape(clip.id)} · {clip.planned_sec}s</span>'
        f"{_shown(clip, lang)}<br />"
        f'{escape(clip.visual_ja)}</p><p class="en">{escape(clip.visual_en)}</p>{refs_html}</div>'
        f"</div>"
    )


def _shown(clip: Clip, lang: str) -> str:
    if not isinstance(clip, AiClip):
        return ""
    return f'<span class="shown {clip.shown.value}">{LABELS[lang][clip.shown.value]}</span>'


def _now(clip: Clip, lang: str) -> str:
    t = LABELS[lang]
    if isinstance(clip, AiClip) and clip.keyframe is not None:
        return f'<img src="{quote(clip.keyframe.path)}" alt="" loading="lazy" />'
    if isinstance(clip, FootageClip) and clip.footage is not None:
        src = quote(clip.footage.path)
        if is_video(clip.footage.path):
            return f'<video src="{src}" muted controls preload="metadata"></video>'
        return f'<img src="{src}" alt="" loading="lazy" />'
    if isinstance(clip, AiClip | FootageClip):
        return f'<div class="empty">{t["none"]}</div>'
    return f'<div class="empty">{t["figure"]}</div>'


def _src(workspace: Path, path: Path) -> str:
    return quote(Path(os.path.relpath(path.absolute(), workspace.absolute())).as_posix())
