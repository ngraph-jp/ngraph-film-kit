"""Finishing: the music's tail, and the handoff folder (how it was made, what is in it, sources)."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

from filmkit.clips import take_in_use
from filmkit.costs import read_ledger, total_usd
from filmkit.footage import credits
from filmkit.model import AiClip, Film, FootageClip, Generated, Imported, MusicCue, Take

TAIL_ECHO = "aecho=0.8:0.88:180|420|760|1200:0.5|0.38|0.26|0.16"


def tail_filter(file_sec: float, tail_sec: float) -> str:
    """Let the last note ring on: an echo of the end only (the song itself is untouched),
    fading out over `tail_sec` past the end of the file."""
    end = round(file_sec, 3)
    return (
        f"[0:a]apad=pad_dur={tail_sec:g},asplit[dry][w];"
        f"[w]volume=enable='lt(t,{max(0.0, end - 1.0):g})':volume=0,{TAIL_ECHO}[wet];"
        f"[dry][wet]amix=inputs=2:normalize=0,"
        f"afade=t=out:st={end:g}:d={tail_sec:g},atrim=0:{end + tail_sec:g}[out]"
    )


def add_tail(workspace: Path, cue: MusicCue, tail_sec: float) -> Path:  # pragma: no cover - ffmpeg
    src = workspace / cue.path
    out = src.with_name(f"{src.stem}-tail{tail_sec:g}s.wav")
    subprocess.run(
        [
            "ffmpeg", "-v", "error", "-y", "-i", str(src),
            "-filter_complex", tail_filter(cue.file_sec, tail_sec), "-map", "[out]", str(out),
        ],
        check=True,
    )  # fmt: skip
    return out


@dataclass(frozen=True)
class Handoff:
    name: str
    text: str


def _how(take: Take) -> str:
    match take.origin:
        case Imported(source=source):
            return f"made elsewhere: {source}"
        case Generated():
            return f"{take.model} {take.resolution}"


def handoff(workspace: Path, film: Film, ja: bool) -> list[Handoff]:
    """Three pages for whoever takes the film over: how it was made, every shot, every source."""
    spent = total_usd(read_ledger(workspace))
    steps = (
        ("絵コンテ", "storyboard"),
        (
            "絵の調子（全カット共通の一文と、避ける物）",
            "the look (one shared sentence, and what to avoid)",
        ),
        ("静止画（1カット1枚）", "key frames (one still per shot)"),
        ("仮編集（静止画とナレーション）", "animatic (stills and narration)"),
        ("ナレーション（声の生成）", "narration (generated voice)"),
        ("動画（静止画から動かし、良い秒だけ使う）", "video clips (only the good seconds used)"),
        ("音楽（曲を置き、映像の長さを曲に合わせる）", "music (placed, and the film fitted to it)"),
        ("仕上げ（全体の色・クレジット・書き出し）", "finish (one grade, credits, render)"),
    )
    style = film.style
    how = [f"# {'作り方' if ja else 'How it was made'}: {film.title}", ""]
    how += [f"{i}. {s[0] if ja else s[1]}" for i, s in enumerate(steps, 1)]
    how += ["", f"## {'絵の調子' if ja else 'Look'}", ""]
    how += [style.look if style else "-", "", f"{'避ける物' if ja else 'Avoid'}: "
            f"{style.avoid if style else '-'}", ""]  # fmt: skip
    how += [f"{'生成にかかった費用' if ja else 'Spent on generation'}: ${spent:.2f}", ""]
    how += [
        "どの数字も `データ表.md` に出どころがあり、修正の経緯は `修正台帳.md` にある。"
        if ja
        else "Every number has its source in `FACTS.md`; how each note was handled is in "
        "`CHANGE_LOG.md`."
    ]
    rows = [
        "| カット | 種類 | 使った物 | 作り方 | プロンプト |" if ja else
        "| Shot | Kind | In use | How | Prompt |",
        "|---|---|---|---|---|",
    ]  # fmt: skip
    for cut in film.cuts:
        for clip in cut.clips:
            if isinstance(clip, AiClip):
                take = take_in_use(clip)
                used = take.path if take else (clip.keyframe.path if clip.keyframe else "-")
                made = _how(take) if take else ("静止画" if ja else "still")
                prompt = (clip.motion_prompt or clip.image_prompt or "").replace("|", "/")
                rows.append(f"| {clip.id} | AI | {used} | {made} | {prompt[:120]} |")
            elif isinstance(clip, FootageClip):
                f = clip.footage
                rows.append(
                    f"| {clip.id} | {'実写' if ja else 'footage'} | {f.path if f else '-'} | "
                    f"{f.licence if f else '-'} | {(f.source_url if f else '').replace('|', '/')} |"
                )
            else:
                rows.append(
                    f"| {clip.id} | {'図' if ja else 'figure'} | figures/{clip.id}.html | HTML | |"
                )
    sources = [f"# {'出どころ' if ja else 'Sources'}", ""]
    sources += [f"- {c.path}: {c.source} ({c.use.value})" for c in film.music]
    sources += [f"- {line}" for line in credits(film)]
    sources += [f"- {line}" for line in film.settings.credit_lines]
    return [
        Handoff("作り方.md" if ja else "HOW_MADE.md", "\n".join(how) + "\n"),
        Handoff(
            "素材一覧.md" if ja else "SHOTS.md",
            f"# {'素材一覧' if ja else 'Shots'}\n\n" + "\n".join(rows) + "\n",
        ),
        Handoff("出どころ.md" if ja else "SOURCES.md", "\n".join(sources) + "\n"),
    ]
