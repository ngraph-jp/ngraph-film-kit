"""Commands for the finish: fit the film to its music, let the music ring on, the handoff folder."""

from __future__ import annotations

import argparse
import dataclasses
import json
import shutil
from collections.abc import Callable
from pathlib import Path

from filmkit.beats import stretch_to, write_lengths
from filmkit.figures import FIGURE_KINDS, figure_from_template, figure_path
from filmkit.finish import add_tail, handoff
from filmkit.model import MusicCue
from filmkit.store import FILM_FILE, load_film, save_film
from filmkit.timeline import film_length

REVIEW_GUIDE_JA = "監督向け_修正の手順.md"
Import = Callable[[Path, Path | None], int]


def add_parsers(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:  # pyright: ignore[reportPrivateUsage]
    ft = sub.add_parser(
        "fit-music", help="lengthen or shorten cuts so the film ends with its music"
    )
    ft.add_argument("--end", type=float, help="film time to end on (default: where the track ends)")
    ft.add_argument("--apply", action="store_true", help="write the new lengths")
    tl = sub.add_parser("music-tail", help="let the track's last note ring on past its end")
    tl.add_argument("cue", type=int, help="the cue's number in `music list`")
    tl.add_argument("--sec", type=float, default=4.0)
    fg = sub.add_parser("figure-new", help="start a built figure from a template")
    fg.add_argument("clip", help="the clip it shows over or replaces")
    fg.add_argument("--kind", required=True, choices=FIGURE_KINDS)
    ho = sub.add_parser("handoff", help="write how it was made, every shot and every source")
    ho.add_argument("--out", type=Path, help="folder (default: handoff/ in the film folder)")
    ho.add_argument("--render", type=Path, help="the final render, copied in with the pages")


def song_end(cue: MusicCue) -> float:
    """Film time the cue stops: the end of the file (its ring-out included), or its --length."""
    plays = cue.file_sec - cue.from_sec
    if cue.length_sec is not None:
        plays = min(plays, cue.length_sec)
    return round(cue.at_sec + plays, 1)


def fit_music(workspace: Path, end: float | None, apply: bool, reimport: Import) -> int:
    film = load_film(workspace)
    if film is None:
        print(f"No {FILM_FILE} in {workspace}.")
        return 1
    if end is None:
        if not film.music:
            print("No music yet. Add a track with `music add`, or give --end.")
            return 1
        if len(film.music) > 1:
            print("Several tracks: fitting to where the last one ends.")
        end = max(song_end(c) for c in film.music)
    new, moves = stretch_to(film, end)
    for m in moves:
        print(f"  {m.subject}: {m.old:g} s -> {m.new:g} s")
    before, after = film_length(film), film_length(new)
    print(f"film {before:g} s -> {after:g} s; the music ends at {end:g} s")
    if round(after, 1) != round(end, 1):
        print("Can't reach it within the storyboard rules and the takes' lengths; change the "
              "storyboard (add or drop a shot), or start the music later.")  # fmt: skip
    if not apply or not moves:
        print("Nothing written." if apply else "Run again with --apply to write these lengths.")
        return 0
    if film.storyboard_source is None:
        save_film(workspace, new)
        print(f"Wrote the lengths to {FILM_FILE}.")
        return 0
    source = workspace / film.storyboard_source
    raw = json.loads(source.read_text("utf-8"))
    source.write_text(
        json.dumps(write_lengths(raw, new), ensure_ascii=False, indent=2) + "\n", "utf-8"
    )
    print(f"Wrote the lengths to the storyboard ({film.storyboard_source}); re-importing.")
    return reimport(workspace, None)


def music_tail(workspace: Path, number: int, sec: float) -> int:  # pragma: no cover - ffmpeg
    film = load_film(workspace)
    if film is None or not 1 <= number <= len(film.music):
        print("No such music cue; see `music list`.")
        return 1
    cue = film.music[number - 1]
    if cue.tail_sec:
        print(f"Cue {number} already rings on {cue.tail_sec:g} s. To change it, `music clear`,")
        print("`music add` the original track again, then `music-tail` once.")
        return 1
    out = add_tail(workspace, cue, sec)
    new = dataclasses.replace(
        cue,
        path=out.relative_to(workspace).as_posix(),
        file_sec=round(cue.file_sec + sec, 3),
        tail_sec=sec,
        length_sec=None if cue.length_sec is None else cue.length_sec + sec,
    )
    music = tuple(new if i == number - 1 else c for i, c in enumerate(film.music))
    save_film(workspace, dataclasses.replace(film, music=music))
    print(f"Cue {number} now plays {out.name}: the same track, ringing on {sec:g} s past its end.")
    print("The original file is kept; `music clear` and `music add` go back to it.")
    print("Now run `fit-music` so the film lasts until the ring-out ends.")
    return 0


HANDOFF_COPIES = ("データ表.md", "FACTS.md", "修正台帳.md", "CHANGE_LOG.md")


def write_handoff(workspace: Path, out: Path | None, render: Path | None = None) -> int:
    film = load_film(workspace)
    if film is None:
        print(f"No {FILM_FILE} in {workspace}.")
        return 1
    folder = out or workspace / "handoff"
    folder.mkdir(parents=True, exist_ok=True)
    for page in handoff(workspace, film, (workspace / REVIEW_GUIDE_JA).is_file()):
        (folder / page.name).write_text(page.text, "utf-8")
        print(f"Wrote {folder / page.name}")
    for name in HANDOFF_COPIES:
        if (workspace / name).is_file():
            shutil.copyfile(workspace / name, folder / name)
            print(f"Copied {name}")
    if render is not None:
        if not render.is_file():
            print(f"No render at {render}.")
            return 1
        shutil.copyfile(render, folder / render.name)
        print(f"Copied {render.name}")
    else:
        print("No render given: add the final film with `handoff --render <file>`.")
    print("Send this folder only, never the whole film folder.")
    return 0


def figure_new(workspace: Path, clip_id: str, kind: str) -> int:
    film = load_film(workspace)
    if film is None:
        print(f"No {FILM_FILE} in {workspace}.")
        return 1
    clip = next((k for c in film.cuts for k in c.clips if k.id == clip_id), None)
    if clip is None:
        print(f"No clip {clip_id}.")
        return 1
    path = workspace / figure_path(clip_id)
    if path.exists():
        print(f"{path} already exists; it is the user's file, so it is left as it is.")
        return 1
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(figure_from_template(kind, clip_id, clip.planned_sec), "utf-8")
    print(f"Wrote {path}. Replace the placeholder words with rows from the fact table, then")
    print("rebuild the animatic; from here on the file is yours (the plugin never changes it).")
    return 0
