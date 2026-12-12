"""Command line: `python -m filmkit --workspace <folder> <command>`."""

from __future__ import annotations

import argparse
import dataclasses
import json
import os
import shutil
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from filmkit import cli_changes, cli_facts, cli_finish
from filmkit import facts as fact_table
from filmkit.animatic import NotClearedForFinal, build_animatic
from filmkit.checks import Issue, Rule, check_figure_media, check_film
from filmkit.cli_tools import (
    beats_measure,
    beats_snap,
    contact_sheet_cmd,
    lookalike,
    map_dive,
    map_relief,
    verify_render,
)
from filmkit.clips import (
    NoKeyframe,
    VideoGen,
    choose_take,
    estimate_clips,
    import_take,
    make_clips,
    media_start,
    set_shown,
    set_take_start,
)
from filmkit.costs import read_ledger, total_usd, tts_cost
from filmkit.figures import built_figures, figure_path
from filmkit.footage import attach_footage, credits, footage_clips, footage_path
from filmkit.gsi_map import map_credits
from filmkit.import_storyboard import ReimportReport, import_storyboard, merge_reimport
from filmkit.keyframes import ImageGen, NoStyle, estimate_keyframes, make_keyframes, select_clips
from filmkit.lookalike import SAME_PICTURE
from filmkit.model import (
    AiClip,
    ClipId,
    Film,
    Footage,
    Gate,
    MusicCue,
    MusicUse,
    Shown,
    Style,
    TakeId,
    TakeUse,
)
from filmkit.music import cue_length
from filmkit.narration import (
    NoVoiceChosen,
    Speech,
    narrate,
    narration_cost,
    sample_voices,
    spoken_text,
)
from filmkit.project_files import hyperframes_files, write_missing
from filmkit.review_kit import FILE_NAMES, review_kit_files
from filmkit.status import next_step
from filmkit.store import FILM_FILE, load_film, save_film
from filmkit.storyboard_page import PAGE_NAMES, build_storyboard_page
from filmkit.timeline import film_length


def parse_switch(value: str) -> bool:
    word = value.strip().lower()
    if word in ("true", "on", "yes", "1"):
        return True
    if word in ("false", "off", "no", "0"):
        return False
    raise ValueError(f"expected on or off, got {value!r}")


SETTABLE: dict[str, Callable[[str], Any]] = {
    "voice": str,
    "video_model": str,
    "image_model": str,
    "resolution": str,
    "pause_sec": float,
    "duck_level": float,
    "narrated": parse_switch,
    "review_labels": parse_switch,
    "clip_marks": parse_switch,
    "references_dir": str,
    "tag_plate": parse_switch,
    "budget_usd": cli_facts.parse_budget,
    "credit_lines": lambda v: tuple(s.strip() for s in v.split("|") if s.strip()),
    "credits_sec": float,
    "finish_brightness": float,
    "finish_contrast": float,
    "finish_saturation": float,
}


def speech_engine() -> Speech:
    """Google Cloud TTS, or ElevenLabs for voices named elevenlabs:<model>:<voice id>."""
    from filmkit import elevenlabs_api
    from filmkit.google_api import synthesize as google_synthesize

    def speak(text: str, voice: str) -> bytes:
        if elevenlabs_api.parse_voice(voice) is not None:
            return elevenlabs_api.synthesize(text, voice)
        return google_synthesize(text, voice)

    return speak


def image_engine() -> ImageGen:
    from filmkit.google_api import generate_image

    return generate_image


def video_engine() -> VideoGen:
    from filmkit.google_api import generate_video

    return generate_video


def audio_seconds(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True,
        text=True,
        check=True,
    )
    return round(float(out.stdout.strip()), 3)


def video_info(path: Path) -> tuple[float, str]:
    """(seconds, resolution such as 720p) of a video file."""
    out = subprocess.run(
        [
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=height:format=duration", "-of", "json", str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )  # fmt: skip
    info: dict[str, Any] = json.loads(out.stdout)
    return round(float(info["format"]["duration"]), 3), f"{info['streams'][0]['height']}p"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="filmkit")
    parser.add_argument("--workspace", type=Path, default=Path.cwd())
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status", help="show where the film is and the next step")
    imp = sub.add_parser("import", help="create or update film.json from storyboard JSON")
    imp.add_argument(
        "source", type=Path, nargs="?", help="storyboard JSON (default: the one imported before)"
    )
    sub.add_parser("check", help="check pacing and number rules")
    ani = sub.add_parser("animatic", help="write index.html (the Hyperframes composition)")
    ani.add_argument("--final", action="store_true", help="leave out review labels and subtitles")
    appr = sub.add_parser("approve", help="record an approval gate")
    appr.add_argument("gate", choices=[g.value for g in Gate])
    st = sub.add_parser("set", help="change a setting in film.json")
    st.add_argument("key", help=", ".join(SETTABLE))
    st.add_argument("value")
    nar = sub.add_parser(
        "narrate", help="voice new or changed narration lines (Cloud TTS or ElevenLabs)"
    )
    nar.add_argument("--samples", nargs="+", metavar="VOICE", help="read one line in each voice")
    nar.add_argument("--text", help="what the samples read (default: the first spoken line)")
    vo = sub.add_parser("voices", help="list ElevenLabs voices, ready for `set voice`")
    vo.add_argument("engine", choices=["elevenlabs"])
    vo.add_argument("--model", default="eleven_v4", help="ElevenLabs model id")
    sub.add_parser("cost", help="show the running total of API costs")
    sty = sub.add_parser("style", help="set the film's shared look (put in front of every prompt)")
    sty.add_argument("--look", required=True, help="camera, light, palette, texture, realism")
    sty.add_argument("--avoid", required=True, help="what must never appear, e.g. no text")
    pr = sub.add_parser("prompt", help="set a clip's image and/or motion prompt")
    pr.add_argument("clip", nargs="?", help="clip id, e.g. 1-4-1")
    pr.add_argument("--image", help="what the key frame shows")
    pr.add_argument("--motion", help="how the shot moves")
    pr.add_argument("--file", type=Path, help='JSON: {"<clip id>": {"image": ..., "motion": ...}}')
    kf = sub.add_parser("keyframe", help="make key frames (Google image model)")
    kf.add_argument("clips", nargs="*", help="clip ids, e.g. 1-4-1 3-2-1")
    kf.add_argument("--part", type=int, help="every AI clip in this part")
    kf.add_argument("--missing", action="store_true", help="every AI clip without a key frame")
    kf.add_argument("--estimate", action="store_true", help="show count and cost, make nothing")
    kf.add_argument("--workers", type=int, default=3, help="images made at the same time")
    cl = sub.add_parser("clip", help="make video takes from key frames (Gemini Omni)")
    cl.add_argument("clips", nargs="*", help="clip ids, e.g. 1-4-1 3-2-1")
    cl.add_argument("--part", type=int, help="every AI clip in this part")
    cl.add_argument("--missing", action="store_true", help="every AI clip without a take")
    cl.add_argument("--resolution", default="720p", choices=["360p", "720p", "1080p", "4k"])
    cl.add_argument("--estimate", action="store_true", help="show count and cost, make nothing")
    cl.add_argument("--workers", type=int, default=3, help="clips made at the same time")
    sh = sub.add_parser("shown", help="show AI clips as an AI video or as a still key frame")
    sh.add_argument("as_", nargs="?", choices=["video", "still"], metavar="video|still")
    sh.add_argument("clips", nargs="*", help="clip ids, e.g. 1-4-1 3-2-1")
    ch = sub.add_parser("choose", help="mark which take of a clip the film uses")
    ch.add_argument("clip")
    ch.add_argument("take", help="e.g. take-002")
    ch.add_argument("--start", type=float, help="where in the take's file to start (s)")
    ch.add_argument("--rate", type=float, help="imported takes: playback speed (0.5: half speed)")
    tk = sub.add_parser("take", help="add a video made elsewhere as a take")
    tsub = tk.add_subparsers(dest="take_command", required=True)
    tadd = tsub.add_parser("add", help="copy a video into clips/<id>/ as a new take")
    tadd.add_argument("clip", help="AI clip id, e.g. B-g25")
    tadd.add_argument("file", type=Path)
    tadd.add_argument("--source", required=True, help="where it came from and who made it")
    tadd.add_argument(
        "--use",
        required=True,
        choices=[u.value for u in TakeUse],
        help="reference: internal review only; cleared: rights clear for the film",
    )
    tadd.add_argument("--start", type=float, default=0.0, help="where in the file to start (s)")
    tadd.add_argument("--rate", type=float, default=1.0, help="playback speed (0.5: half speed)")
    tadd.add_argument("--model", default="", help="the model that made it")
    tadd.add_argument("--prompt", default="", help="the prompt it was made with")
    tadd.add_argument("--prompt-file", type=Path, help="read the prompt from a file")
    tadd.add_argument("--cost-usd", type=float, default=0.0, help="what making it cost")
    tadd.add_argument("--choose", action="store_true", help="use it even if a take is chosen")
    mus = sub.add_parser("music", help="add, list or clear music cues")
    msub = mus.add_subparsers(dest="music_command", required=True)
    madd = msub.add_parser("add", help="copy a track into the film folder and place it")
    madd.add_argument("file", type=Path)
    madd.add_argument(
        "--use",
        required=True,
        choices=[u.value for u in MusicUse],
        help="reference: internal review only; cleared: owned or licensed",
    )
    madd.add_argument("--source", required=True, help="where it came from, e.g. 'Suno, made by X'")
    madd.add_argument("--at", type=float, default=0.0, help="film time it starts (seconds)")
    madd.add_argument(
        "--from",
        dest="from_sec",
        type=float,
        default=0.0,
        help="where in the file to start (seconds)",
    )
    madd.add_argument("--length", type=float, help="how long it plays (default: to the end)")
    madd.add_argument("--volume", type=float, default=0.5)
    madd.add_argument(
        "--fade-in", type=float, default=2.0, help="seconds; short (e.g. 0.05) to splice a track"
    )
    madd.add_argument("--fade-out", type=float, default=3.0, help="seconds")
    msub.add_parser("list", help="show the music cues")
    msub.add_parser("clear", help="remove all music cues")
    cli_finish.add_parsers(sub)
    ftg = sub.add_parser("footage", help="attach licensed real footage to 【実写】 clips")
    fsub = ftg.add_subparsers(dest="footage_command", required=True)
    fset = fsub.add_parser("set", help="copy a licensed photo or video into the film folder")
    fset.add_argument("clip", help="clip id, e.g. 5-18-1")
    fset.add_argument("file", type=Path)
    fset.add_argument("--source", required=True, help="the page it came from (URL)")
    fset.add_argument("--licence", required=True, help="e.g. 'CC BY 4.0' or '写真AC'")
    fset.add_argument("--credit", default="", help="name for the end credits, if the licence asks")
    fsub.add_parser("list", help="show real-footage clips and the credits they need")
    sbp = sub.add_parser(
        "storyboard-page",
        help="write a storyboard page with each clip's images (open in a browser)",
    )
    sbp.add_argument("--lang", choices=sorted(PAGE_NAMES), default="en")
    rk = sub.add_parser("review-kit", help="write the director's guide and change list")
    rk.add_argument("--lang", choices=sorted(FILE_NAMES), default="en")
    sub.add_parser("beats", help="measure the first music track's beats, bars and rises")
    sn = sub.add_parser("snap", help="move cut and clip changes onto the music's beat")
    sn.add_argument("--keep", nargs="*", default=[], help="cut ids that keep their timing")
    sn.add_argument("--apply", action="store_true", help="write the new lengths")
    lk = sub.add_parser(
        "lookalike", help="find the same picture used twice, and key frames that copy a reference"
    )
    lk.add_argument("--limit", type=float, default=SAME_PICTURE)
    vr = sub.add_parser("verify-render", help="check a rendered video has every frame and sound")
    vr.add_argument("video", type=Path)
    vr.add_argument("--lead-in", type=float, default=0.0, help="seconds of black added in front")
    cli_changes.add_parser(sub)
    cli_facts.add_parsers(sub)
    tgrade = tsub.add_parser("grade", help="soften the chosen take so it sits with filmed footage")
    tgrade.add_argument("clip")
    cs = sub.add_parser("contact-sheet", help="a rendered video as pages of labelled stills")
    cs.add_argument("video", type=Path)
    cs.add_argument("--every", type=float, default=2.5, help="seconds between stills")
    mp = sub.add_parser("map", help="map materials from GSI (Japan) tiles, with their credit")
    msub2 = mp.add_subparsers(dest="map_command", required=True)
    mr = msub2.add_parser("relief", help="shaded relief and height map of an area")
    mr.add_argument("name", help="folder under maps/")
    mr.add_argument("--box", required=True, help="west,south,east,north in degrees")
    mr.add_argument(
        "--zoom", type=int, default=10, help="tile zoom (8: all Japan, 10: a prefecture)"
    )
    mr.add_argument("--exaggeration", type=float, default=0.02)
    md = msub2.add_parser("dive", help="a video falling from above Japan down to one point")
    md.add_argument("name", help="folder under maps/")
    md.add_argument("--at", required=True, help="lon,lat of the point")
    md.add_argument("--sec", type=float, default=6.0)
    md.add_argument("--from-zoom", type=float, default=7.5)
    md.add_argument("--to-zoom", type=float, default=16.2)
    args = parser.parse_args(argv)

    workspace: Path = args.workspace
    if args.command == "status":
        return _status(workspace)
    if args.command == "import":
        return _import(workspace, args.source)
    if args.command == "check":
        return _check(workspace)
    if args.command == "storyboard-page":
        return _storyboard_page(workspace, args.lang)
    if args.command == "set":
        return _set(workspace, args.key, args.value)
    if args.command == "narrate":
        return _narrate(workspace, args.samples, args.text)
    if args.command == "cost":
        return _cost(workspace)
    if args.command == "style":
        return _style(workspace, Style(look=args.look.strip(), avoid=args.avoid.strip()))
    if args.command == "prompt":
        return _prompt(workspace, args.clip, args.image, args.motion, args.file)
    if args.command == "keyframe":
        return _keyframe(
            workspace, args.clips, args.part, args.missing, args.estimate, args.workers
        )
    if args.command == "clip":
        return _clip(
            workspace,
            args.clips,
            args.part,
            args.missing,
            args.resolution,
            args.estimate,
            args.workers,
        )
    if args.command == "choose":
        return _choose(workspace, args.clip, args.take, args.start, args.rate)
    if args.command == "take":
        if args.take_command == "grade":
            return cli_facts.run_grade(workspace, args.clip)
        return _take_add(workspace, args)
    if args.command == "fact":
        return cli_facts.run_fact(workspace, args)
    if args.command == "tags":
        return cli_facts.run_tags(workspace)
    if args.command == "shown":
        return _shown(workspace, args.as_, args.clips)
    if args.command == "fit-music":
        return cli_finish.fit_music(workspace, args.end, args.apply, _import)
    if args.command == "music-tail":
        return cli_finish.music_tail(workspace, args.cue, args.sec)
    if args.command == "figure-new":
        return cli_finish.figure_new(workspace, args.clip, args.kind)
    if args.command == "handoff":
        return cli_finish.write_handoff(workspace, args.out, args.render)
    if args.command == "music":
        if args.music_command == "add":
            return _music_add(workspace, args)
        return _music_list(workspace) if args.music_command == "list" else _music_clear(workspace)
    if args.command == "footage":
        if args.footage_command == "set":
            return _footage_set(workspace, args)
        return _footage_list(workspace)
    if args.command == "review-kit":
        return _review_kit(workspace, args.lang)
    if args.command == "approve":
        return _approve(workspace, Gate(args.gate))
    if args.command == "animatic":
        return _animatic(workspace, final=args.final)
    if args.command == "voices":
        return _voices(args.model)
    if args.command == "beats":
        return beats_measure(workspace)
    if args.command == "snap":
        return beats_snap(workspace, args.keep, args.apply, _import)
    if args.command == "lookalike":
        film = load_film(workspace)
        return lookalike(workspace, film and _refs_root(workspace, film), args.limit)
    if args.command == "verify-render":
        return verify_render(workspace, args.video, args.lead_in)
    if args.command == "change":
        return cli_changes.run(workspace, args)
    if args.command == "contact-sheet":
        return contact_sheet_cmd(workspace, args.video, args.every)
    if args.command == "map":
        if args.map_command == "relief":
            return map_relief(workspace, args.name, args.box, args.zoom, args.exaggeration)
        return map_dive(workspace, args.name, args.at, args.sec, args.from_zoom, args.to_zoom)
    return 2


def _voices(model_id: str) -> int:
    from filmkit import elevenlabs_api

    try:
        voices = elevenlabs_api.list_voices()
    except elevenlabs_api.MissingApiKey as e:
        print(f"No ElevenLabs API key: {e} (see dev-guides/elevenlabs-setup.md).")
        return 1
    for line in elevenlabs_api.voice_lines(voices, model_id):
        print(line)
    return 0


def _import(workspace: Path, source: Path | None) -> int:
    old = load_film(workspace)
    if source is None:
        if old is None or old.storyboard_source is None:
            print("Give the storyboard JSON file to import.")
            return 1
        source = workspace / old.storyboard_source
    new = import_storyboard(json.loads(source.read_text("utf-8")))
    new = dataclasses.replace(
        new,
        storyboard_source=Path(os.path.relpath(source.resolve(), workspace.resolve())).as_posix(),
    )
    if old is None:
        film = new
        print(f"Imported {len(new.cuts)} cuts, {len(new.ai_clips())} AI clips.")
    else:
        film, report = merge_reimport(old, new)
        film = dataclasses.replace(film, storyboard_source=new.storyboard_source)
        print("Re-imported; kept style, prompts, key frames, takes, narration and music.")
        _print_report(report, film.settings.narrated)
    save_film(workspace, film)
    return _status(workspace)


def _print_report(report: ReimportReport, narrated: bool = True) -> None:
    if not report.any_change():
        print("No changes.")
        return
    rows = [
        ("added", report.added, "write prompts and make key frames"),
        ("removed", report.removed, "its files stay in clips/"),
        ("visual changed", report.visual_changed, "check its image prompt and key frame"),
        ("length changed", report.length_changed, "make its video clip again"),
        ("narration changed", report.narration_changed if narrated else (), "run narrate"),
        ("text or figure changed", report.text_changed, "rebuild the animatic"),
    ]
    for label, ids, todo in rows:
        if ids:
            print(f"{label}: {' '.join(ids)}  -> {todo}")
    print("The director needs to approve the animatic again.")


def _status(workspace: Path) -> int:
    film = load_film(workspace)
    if film is None:
        print(f"No {FILM_FILE} in {workspace}.")
    else:
        print(f"Film: {film.title} — {len(film.cuts)} cuts, {len(film.ai_clips())} AI clips")
    print(f"Next step: {next_step(film).value}")
    changes = cli_changes.status_line(workspace)
    if changes:
        print(changes)
    return 0


def _check(workspace: Path) -> int:
    film = load_film(workspace)
    if film is None:
        print(f"No {FILM_FILE} in {workspace}.")
        return 1
    figure_html = _figure_html(workspace)
    issues = check_film(film) + check_figure_media(film, figure_html)
    for clip_id, html in sorted(figure_html.items()):
        left = fact_table.placeholders(html)
        if left:
            issues.append(
                Issue(clip_id, Rule.FIGURE_PLACEHOLDER, f"template words left: {', '.join(left)}")
            )
    for issue in issues:
        print(f"  {issue.subject}  {issue.rule.value}: {issue.message}")
    unsourced = fact_table.unsourced(film, fact_table.load(workspace), figure_html)
    for cut_id, num, text in unsourced:
        print(f"  {cut_id}  number_without_source: {num} in {text!r} (add it with `fact add`)")
    issues = [*issues, *unsourced]
    print(f"check NG {len(issues)}")
    return 1 if issues else 0


def _animatic(workspace: Path, final: bool) -> int:
    film = load_film(workspace)
    if film is None:
        print(f"No {FILM_FILE} in {workspace}.")
        return 1
    write_missing(workspace, hyperframes_files(film.title))
    try:
        html = build_animatic(
            film,
            draft=not final,
            figures=built_figures(workspace),
            credits=_licensed(workspace, film),
        )
    except NotClearedForFinal as e:
        print(f"Not built: {e}.")
        return 1
    (workspace / "index.html").write_text(html, "utf-8")
    print(f"Wrote {workspace / 'index.html'} ({'final' if final else 'draft'}).")
    return 0


def _figure_html(workspace: Path) -> dict[str, str]:
    return {i: (workspace / figure_path(i)).read_text("utf-8") for i in built_figures(workspace)}


def _approve(workspace: Path, gate: Gate) -> int:
    film = load_film(workspace)
    if film is None:
        print(f"No {FILM_FILE} in {workspace}.")
        return 1
    issues = check_film(film) + check_figure_media(film, _figure_html(workspace))
    if issues:
        print(f"Not approved: check NG {len(issues)}. Run `check` and fix these first.")
        return 1
    if gate is Gate.STYLE and film.style is None:
        print("Not approved: no style yet. Set one with `style --look ... --avoid ...`.")
        return 1
    save_film(workspace, dataclasses.replace(film, approvals=film.approvals | {gate}))
    print(f"Approved: {gate.value}")
    return _status(workspace)


def _set(workspace: Path, key: str, value: str) -> int:
    film = load_film(workspace)
    if film is None:
        print(f"No {FILM_FILE} in {workspace}.")
        return 1
    if key not in SETTABLE:
        print(f"Unknown setting {key!r}. Settable: {', '.join(SETTABLE)}")
        return 1
    try:
        parsed = SETTABLE[key](value)
    except ValueError as e:
        print(f"Can't set {key}: {e}")
        return 1
    settings = dataclasses.replace(film.settings, **{key: parsed})
    save_film(workspace, dataclasses.replace(film, settings=settings))
    print(f"{key} = {value}")
    return 0


def _narrate(workspace: Path, samples: list[str] | None, text: str | None = None) -> int:
    film = load_film(workspace)
    if film is None:
        print(f"No {FILM_FILE} in {workspace}.")
        return 1
    if not film.settings.narrated:
        print("This film has no narration (music and on-screen text only).")
        print("To voice it, run: filmkit set narrated on")
        return 1
    voice = film.settings.voice
    if samples:
        lines = len(text or "") or max(
            (len(spoken_text(c.narration)) for c in film.cuts), default=0
        )
        usd = sum(tts_cost(v, lines) for v in samples)
    else:
        usd = narration_cost(film) if voice else 0.0
    if usd and cli_facts.over_budget(workspace, film, usd):
        return 1
    speech = speech_engine()
    if samples:
        for path in sample_voices(workspace, film, samples, speech, text=text):
            print(f"sample: {path}")
        return _cost(workspace)
    before = sum(c.voiced is not None for c in film.cuts)
    try:
        film = narrate(workspace, film, speech)
    except NoVoiceChosen as e:
        print(f"Can't narrate: {e}")
        return 1
    save_film(workspace, film)
    voiced = sum(c.voiced is not None for c in film.cuts)
    print(f"voiced {voiced} cuts ({voiced - before} new). Rebuild the animatic to hear them.")
    return _cost(workspace)


def _cost(workspace: Path) -> int:
    entries = read_ledger(workspace)
    by_step: dict[str, float] = {}
    for e in entries:
        by_step[e.step] = by_step.get(e.step, 0.0) + e.usd
    for step, usd in by_step.items():
        print(f"  {step}: ${usd:.2f}")
    print(f"Total: ${total_usd(entries):.2f} over {len(entries)} calls")
    return 0


def _style(workspace: Path, style: Style) -> int:
    film = load_film(workspace)
    if film is None:
        print(f"No {FILM_FILE} in {workspace}.")
        return 1
    approvals = film.approvals - {Gate.STYLE} if film.style != style else film.approvals
    save_film(workspace, dataclasses.replace(film, style=style, approvals=approvals))
    print(f"look: {style.look}\navoid: {style.avoid}")
    return 0


def _prompt(
    workspace: Path, clip_id: str | None, image: str | None, motion: str | None, file: Path | None
) -> int:
    film = load_film(workspace)
    if film is None:
        print(f"No {FILM_FILE} in {workspace}.")
        return 1
    if file is not None:
        updates: dict[str, dict[str, str]] = json.loads(file.read_text("utf-8"))
    elif clip_id is not None:
        updates = {clip_id: {k: v for k, v in (("image", image), ("motion", motion)) if v}}
    else:
        print("Give a clip id or --file.")
        return 1
    ai = {k.id: k for k in film.ai_clips()}
    unknown = [i for i in updates if ClipId(i) not in ai]
    if unknown:
        print(f"Not an AI clip: {', '.join(unknown)}")
        return 1

    def apply(clip: AiClip) -> AiClip:
        u = updates.get(clip.id)
        if u is None:
            return clip
        return dataclasses.replace(
            clip,
            image_prompt=u.get("image", clip.image_prompt),
            motion_prompt=u.get("motion", clip.motion_prompt),
        )

    cuts = tuple(
        dataclasses.replace(
            c, clips=tuple(apply(k) if isinstance(k, AiClip) else k for k in c.clips)
        )
        for c in film.cuts
    )
    updated = dataclasses.replace(film, cuts=cuts)
    save_film(workspace, updated)
    missing = sum(k.image_prompt is None for k in updated.ai_clips())
    print(f"Updated {len(updates)} clips.")
    print(f"{missing} AI clips still without an image prompt.")
    return 0


def _keyframe(
    workspace: Path,
    ids: list[str],
    part: int | None,
    missing: bool,
    estimate: bool,
    workers: int,
) -> int:
    film = load_film(workspace)
    if film is None:
        print(f"No {FILM_FILE} in {workspace}.")
        return 1
    if not ids and part is None and not missing:
        print("Choose clips: ids (e.g. 1-4-1 3-2-1), --part N, or --missing.")
        return 1
    try:
        chosen = select_clips(film, ids=ids, part=part, missing=missing)
    except ValueError as e:
        print(f"Can't make key frames: {e}")
        return 1
    count, usd = estimate_keyframes(film, chosen)
    print(f"{count} key frames, about ${usd:.2f}: {' '.join(chosen)}")
    if estimate or not chosen:
        return 0
    if cli_facts.over_budget(workspace, film, usd):
        return 1
    try:
        film, failed = make_keyframes(
            workspace,
            film,
            chosen,
            image_engine(),
            workers=workers,
            references=_refs_root(workspace, film),
        )
    except NoStyle as e:
        print(f"Can't make key frames: {e}")
        return 1
    save_film(workspace, film)
    for clip_id, error in failed.items():
        print(f"  failed {clip_id}: {error}")
    print(f"Made {count - len(failed)} of {count}.")
    (workspace / "index.html").write_text(
        build_animatic(
            film, draft=True, figures=built_figures(workspace), credits=_licensed(workspace, film)
        ),
        "utf-8",
    )
    print("Rebuilt the animatic (index.html).")
    _cost(workspace)
    return 1 if failed else 0


def _clip(
    workspace: Path,
    ids: list[str],
    part: int | None,
    missing: bool,
    resolution: str,
    estimate: bool,
    workers: int,
) -> int:
    film = load_film(workspace)
    if film is None:
        print(f"No {FILM_FILE} in {workspace}.")
        return 1
    if not ids and part is None and not missing:
        print("Choose clips: ids (e.g. 1-4-1 3-2-1), --part N, or --missing.")
        return 1
    try:
        chosen = select_clips(film, ids=ids, part=part)
    except ValueError as e:
        print(f"Can't make clips: {e}")
        return 1
    stills = {k.id for k in film.ai_clips() if k.shown is Shown.STILL}
    if ids and stills & set(chosen):
        named = " ".join(i for i in chosen if i in stills)
        print(f"Shown as stills, so no video is made: {named}. To make one: shown video {named}")
        return 1
    chosen = tuple(i for i in chosen if i not in stills)
    if missing:
        has_take = {k.id for k in film.ai_clips() if k.takes}
        chosen = tuple(i for i in chosen if i not in has_take)
    count, seconds, usd = estimate_clips(film, chosen, resolution)
    print(f"{count} clips, {seconds} s at {resolution}, about ${usd:.2f}: {' '.join(chosen)}")
    if estimate or not chosen:
        return 0
    if cli_facts.over_budget(workspace, film, usd):
        return 1
    try:
        film, failed = make_clips(
            workspace,
            film,
            chosen,
            video_engine(),
            resolution,
            workers,
            on_take=lambda f: save_film(workspace, f),
        )
    except NoKeyframe as e:
        print(f"Can't make clips: {e}")
        return 1
    save_film(workspace, film)
    for clip_id, error in failed.items():
        print(f"  failed {clip_id}: {error}")
    print(f"Made {count - len(failed)} of {count}.")
    _rebuild_animatic(workspace, film)
    _cost(workspace)
    return 1 if failed else 0


def _shown(workspace: Path, as_: str | None, ids: list[str]) -> int:
    film = load_film(workspace)
    if film is None:
        print(f"No {FILM_FILE} in {workspace}.")
        return 1
    if as_ is None or not ids:
        for shown in Shown:
            group = [k.id for k in film.ai_clips() if k.shown is shown]
            print(f"{shown.value} ({len(group)}): {' '.join(group)}")
        return 0
    try:
        film = set_shown(film, tuple(ClipId(i) for i in ids), Shown(as_))
    except ValueError as e:
        print(f"Can't change: {e}")
        return 1
    save_film(workspace, film)
    print(f"{' '.join(ids)}: {as_}")
    _rebuild_animatic(workspace, film)
    return 0


def _choose(
    workspace: Path,
    clip_id: str,
    take_id: str,
    start: float | None = None,
    rate: float | None = None,
) -> int:
    film = load_film(workspace)
    if film is None:
        print(f"No {FILM_FILE} in {workspace}.")
        return 1
    try:
        film = choose_take(film, clip_id, take_id)
        if start is not None or rate is not None:
            take = next(
                t for k in film.ai_clips() if k.id == clip_id for t in k.takes if t.id == take_id
            )
            begin = start if start is not None else media_start(take, 0)
            film = set_take_start(film, ClipId(clip_id), TakeId(take_id), begin, rate)
    except ValueError as e:
        print(f"Can't choose: {e}")
        return 1
    save_film(workspace, film)
    print(f"{clip_id} uses {take_id}.")
    _rebuild_animatic(workspace, film)
    return 0


def _take_add(workspace: Path, args: argparse.Namespace) -> int:
    film = load_film(workspace)
    if film is None:
        print(f"No {FILM_FILE} in {workspace}.")
        return 1
    file: Path = args.file
    if not file.is_file():
        print(f"Not added: no such file: {file}")
        return 1
    prompt: str = args.prompt_file.read_text("utf-8").strip() if args.prompt_file else args.prompt
    seconds, resolution = video_info(file)
    try:
        film, take = import_take(
            workspace,
            film,
            ClipId(args.clip),
            file,
            source=args.source,
            use=TakeUse(args.use),
            start_sec=args.start,
            rate=args.rate,
            duration_s=seconds,
            resolution=resolution,
            model=args.model,
            prompt=prompt,
            cost_usd=args.cost_usd,
            choose=args.choose,
        )
    except ValueError as e:
        print(f"Not added: {e}")
        return 1
    save_film(workspace, film)
    chosen = next(k.chosen for k in film.ai_clips() if k.id == args.clip)
    used = "in use" if chosen == take.id else f"{chosen} stays in use"
    print(f"{args.clip}: {take.path} ({seconds:g}s, {resolution}, {args.use}; {used}).")
    _rebuild_animatic(workspace, film)
    return 0


def _licensed(workspace: Path, film: Film) -> tuple[str, ...]:
    """Credit lines the footage and map licences ask for."""
    return credits(film) + map_credits(workspace)


def _rebuild_animatic(workspace: Path, film: Film) -> None:
    (workspace / "index.html").write_text(
        build_animatic(
            film, draft=True, figures=built_figures(workspace), credits=_licensed(workspace, film)
        ),
        "utf-8",
    )
    print("Rebuilt the animatic (index.html).")


def _music_add(workspace: Path, args: argparse.Namespace) -> int:
    film = load_film(workspace)
    if film is None:
        print(f"No {FILM_FILE} in {workspace}.")
        return 1
    source: Path = args.file
    rel = f"music/{source.name}"
    (workspace / "music").mkdir(parents=True, exist_ok=True)
    if source.resolve() != (workspace / rel).resolve():
        shutil.copyfile(source, workspace / rel)
    cue = MusicCue(
        path=rel,
        use=MusicUse(args.use),
        source=args.source,
        at_sec=args.at,
        from_sec=args.from_sec,
        file_sec=audio_seconds(workspace / rel),
        length_sec=args.length,
        volume=args.volume,
        fade_in=args.fade_in,
        fade_out=args.fade_out,
    )
    save_film(workspace, dataclasses.replace(film, music=(*film.music, cue)))
    print(f"Added {rel} at {cue.at_sec:g}s ({cue.use.value}).")
    return _music_list(workspace)


def _music_list(workspace: Path) -> int:
    film = load_film(workspace)
    if film is None:
        print(f"No {FILM_FILE} in {workspace}.")
        return 1
    total = film_length(film)
    for i, c in enumerate(film.music, start=1):
        length = cue_length(c, total)
        print(
            f"  {i}. {c.path}  {c.at_sec:g}s–{c.at_sec + length:g}s  "
            f"(file from {c.from_sec:g}s)  {c.use.value}: {c.source}"
        )
    if not film.music:
        print("  no music")
    return 0


def _music_clear(workspace: Path) -> int:
    film = load_film(workspace)
    if film is None:
        print(f"No {FILM_FILE} in {workspace}.")
        return 1
    save_film(workspace, dataclasses.replace(film, music=()))
    print("Removed all music cues (files stay in music/).")
    return 0


def _review_kit(workspace: Path, lang: str) -> int:
    film = load_film(workspace)
    if film is None:
        print(f"No {FILM_FILE} in {workspace}.")
        return 1
    files = review_kit_files(lang, film.title, film.storyboard_source, film.settings.references_dir)
    guide, changes = FILE_NAMES[lang]["guide"], FILE_NAMES[lang]["changes"]
    (workspace / guide).write_text(files[guide], "utf-8")
    print(f"wrote: {workspace / guide}")
    kept = not write_missing(workspace, {changes: files[changes]})
    print(f"{'kept (the director’s)' if kept else 'wrote'}: {workspace / changes}")
    return 0


def _footage_set(workspace: Path, args: argparse.Namespace) -> int:
    film = load_film(workspace)
    if film is None:
        print(f"No {FILM_FILE} in {workspace}.")
        return 1
    source: Path = args.file
    clip_id = ClipId(args.clip)
    rel = footage_path(clip_id, source)
    footage = Footage(path=rel, source_url=args.source, licence=args.licence, credit=args.credit)
    try:
        film = attach_footage(film, clip_id, footage)
    except ValueError as e:
        print(f"Not attached: {e}")
        return 1
    (workspace / rel).parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, workspace / rel)
    save_film(workspace, film)
    print(f"{clip_id}: {rel} ({args.licence})")
    return _footage_list(workspace)


def _footage_list(workspace: Path) -> int:
    film = load_film(workspace)
    if film is None:
        print(f"No {FILM_FILE} in {workspace}.")
        return 1
    for k in footage_clips(film):
        if k.footage is None:
            print(f"  {k.id}  waiting  {k.visual_ja}")
        else:
            print(f"  {k.id}  {k.footage.path}  {k.footage.licence}  {k.footage.source_url}")
    lines = credits(film) + map_credits(workspace)
    if lines:
        print("Credits:")
        for line in lines:
            print(f"  {line}")
    return 0


def _storyboard_page(workspace: Path, lang: str) -> int:
    film = load_film(workspace)
    if film is None:
        print(f"No {FILM_FILE} in {workspace}.")
        return 1
    refs = _refs_root(workspace, film)
    if film.settings.references_dir and refs is None:
        print(f"Reference folder not found: {film.settings.references_dir}")
    page = workspace / PAGE_NAMES[lang]
    html = build_storyboard_page(film, workspace, refs, lang, built_figures(workspace))
    page.write_text(html, "utf-8")
    print(f"Wrote {page}. Open it in a browser.")
    return 0


def _refs_root(workspace: Path, film: Film) -> Path | None:
    folder = film.settings.references_dir
    return workspace / folder if folder and (workspace / folder).is_dir() else None
