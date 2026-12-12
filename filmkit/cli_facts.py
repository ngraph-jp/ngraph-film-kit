"""`filmkit fact ...`, `filmkit tags`, `filmkit take grade` and the spending cap."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from filmkit import facts as fx
from filmkit.costs import read_ledger, total_usd
from filmkit.model import ClipId, Film
from filmkit.store import FILM_FILE, load_film, save_film
from filmkit.tags import tag_rows

REVIEW_GUIDE_JA = "監督向け_修正の手順.md"


def add_parsers(sub: Any) -> None:
    fp = sub.add_parser("fact", help="the table of numbers allowed on screen, with sources")
    fs = fp.add_subparsers(dest="fact_command", required=True)
    a = fs.add_parser("add", help="a number, as it will be shown, with its source and year")
    a.add_argument("shown", help="the exact words on screen, e.g. 経済成長率 全国1位（2023年度）")
    a.add_argument("--source", required=True, help="who published it, which table or report")
    a.add_argument("--year", required=True, help="the year or date the figure is for")
    a.add_argument("--url", default="")
    a.add_argument("--note", default="", help="how not to say it, definitions, the comparison")
    a.add_argument("--cut", dest="cuts", nargs="*", default=[], help="cuts it is used in")
    d = fs.add_parser("drop", help="remove a fact (its numbers then fail check)")
    d.add_argument("n", type=int)
    fs.add_parser("list", help="the table, and numbers on screen with no source")
    sub.add_parser("tags", help="name tags against the shots under them")


def _lang(workspace: Path) -> str:
    return "ja" if (workspace / REVIEW_GUIDE_JA).exists() else "en"


def run_fact(workspace: Path, args: argparse.Namespace) -> int:
    facts = fx.load(workspace)
    try:
        if args.fact_command == "add":
            facts = fx.add(
                facts, args.shown, args.source, args.year, args.url, args.note, tuple(args.cuts)
            )
            print(f"Fact #{facts[-1].n}: {facts[-1].shown}")
        elif args.fact_command == "drop":
            facts = fx.drop(facts, args.n)
            print(f"Fact #{args.n} removed.")
    except fx.FactError as e:
        print(f"Not changed: {e}.")
        return 1
    if args.fact_command != "list":
        path = fx.save(workspace, facts, _lang(workspace))
        print(f"Table: {path.name}")
    film = load_film(workspace)
    if args.fact_command == "list":
        for f in facts:
            print(f"  #{f.n} {f.shown}  — {f.source} ({f.year})")
    if film is not None:
        missing = fx.unsourced(film, facts)
        for cut, num, text in missing:
            print(f"  no source: {cut} {num} in {text!r}")
        print(f"{len(missing)} numbers on screen without a source")
    return 0


def run_tags(workspace: Path) -> int:
    film = load_film(workspace)
    if film is None:
        print(f"No {FILM_FILE} in {workspace}.")
        return 1
    rows = tag_rows(film)
    for r in rows:
        mark = "ok" if r.matches else "??"
        print(f"{mark} {r.cut} 「{r.tag}」")
        for clip, says in r.shots:
            print(f"     {clip}: {says[:90]}")
    odd = [r for r in rows if not r.matches]
    print(f"{len(rows)} tags; {len(odd)} not named in the shots under them")
    if odd:
        print("Look at each ??: is that shot really of what the tag names? If it is, say so in")
        print("the clip's visual description; if not, move the tag or swap the shot.")
    return 1 if odd else 0


def run_grade(workspace: Path, clip_id: str) -> int:  # pragma: no cover - runs ffmpeg
    from filmkit.clips import grade_take

    film = load_film(workspace)
    if film is None:
        print(f"No {FILM_FILE} in {workspace}.")
        return 1
    try:
        film, take = grade_take(workspace, film, ClipId(clip_id))
    except ValueError as e:
        print(f"Can't grade: {e}")
        return 1
    save_film(workspace, film)
    print(f"{clip_id} uses {take.id}, a softened copy. The original take is kept.")
    return 0


def over_budget(workspace: Path, film: Film, usd: float) -> bool:
    """True (and says so) when this spend would take the film past its cap."""
    cap = film.settings.budget_usd
    if cap is None:
        return False
    spent = total_usd(read_ledger(workspace))
    if spent + usd <= cap:
        print(f"Within the cap: ${spent:.2f} spent + ${usd:.2f} of ${cap:.2f}.")
        return False
    print(f"Not made: ${spent:.2f} spent + ${usd:.2f} would pass the cap of ${cap:.2f}.")
    print("Make fewer, or raise the cap with the user's OK: filmkit set budget_usd <amount>")
    return True


def parse_budget(value: str) -> float | None:
    if value.strip().lower() in ("off", "none", ""):
        return None
    usd = float(value)
    if usd <= 0:
        raise ValueError("a cap must be above 0, or off")
    return usd
