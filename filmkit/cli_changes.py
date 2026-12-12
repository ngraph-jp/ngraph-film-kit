"""`filmkit change ...`: keep the director's change ledger."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from filmkit import ledger as lg
from filmkit.contact_sheet import COLS, EVERY_SEC, ROWS
from filmkit.store import load_film

REVIEW_GUIDE_JA = "監督向け_修正の手順.md"


def add_parser(sub: Any) -> None:
    ch = sub.add_parser("change", help="the director's change ledger")
    cs = ch.add_subparsers(dest="change_command", required=True)
    a = cs.add_parser("add", help="a request, in the director's own words")
    a.add_argument("words")
    a.add_argument("--at", help="time in the version they watched, e.g. 3:40")
    a.add_argument("--watched", help="that version, e.g. v7")
    d = cs.add_parser("decide", help="what we will do about it, in plain words")
    d.add_argument("n", type=int)
    d.add_argument("decision")
    d.add_argument("--needs", default="", help=f"comma list of: {', '.join(lg.NEEDS)}")
    o = cs.add_parser("options", help="the samples shown to the director for a choice")
    o.add_argument("n", type=int)
    o.add_argument("files", nargs="+")
    c = cs.add_parser("choose", help="the director's choice, in their words")
    c.add_argument("n", type=int)
    c.add_argument("words")
    m = cs.add_parser("made", help="these went into a version")
    m.add_argument("ns", type=int, nargs="+")
    m.add_argument("--in", dest="version", required=True)
    s = cs.add_parser("seen", help="checked on the version's contact sheet")
    s.add_argument("ns", type=int, nargs="+")
    s.add_argument("--in", dest="version", required=True)
    r = cs.add_parser("reopen", help="it went in but the render doesn't show it")
    r.add_argument("n", type=int)
    r.add_argument("what")
    h = cs.add_parser("hold", help="not doing it, and why")
    h.add_argument("n", type=int)
    h.add_argument("reason")
    ru = cs.add_parser("rule", help="a standard the director set, for every cut")
    ru.add_argument("words")
    ru.add_argument("rule")
    ru.add_argument("--from", dest="source", type=int)
    cs.add_parser("list", help="the ledger, and what is waiting")
    k = cs.add_parser("check", help="what to look for on a version's contact sheet")
    k.add_argument("--in", dest="version", required=True)
    k.add_argument("--every", type=float, default=EVERY_SEC)


def _lang(workspace: Path) -> str:
    return "ja" if (workspace / REVIEW_GUIDE_JA).exists() else "en"


def run(workspace: Path, args: argparse.Namespace) -> int:
    led = lg.load(workspace, _lang(workspace))
    film = load_film(workspace)
    cmd = args.change_command
    try:
        if cmd == "add":
            led = lg.add(led, args.words, film, args.at, args.watched)
            c = led.changes[-1]
            print(
                f"#{c.n} added." + (f" At {args.at}: cut {c.cut}, clip {c.clip}." if c.cut else "")
            )
            if c.cut and film is not None:
                cut = next(x for x in film.cuts if x.id == c.cut)
                said = cut.narration or cut.on_screen_text or cut.group
                print(f"  Read back to check it is the right place: {said}")
            if args.at and film is None:
                print("  No film.json, so the time was kept but not matched to a cut.")
        elif cmd == "decide":
            needs = tuple(x.strip() for x in args.needs.split(",") if x.strip())
            led = lg.decide(led, args.n, args.decision, needs)
            print(f"#{args.n} decided. Say it back to the director before making it.")
        elif cmd == "options":
            led = lg.show_options(led, args.n, tuple(args.files))
            print(f"#{args.n}: {len(args.files)} options shown. Wait for the director's choice.")
        elif cmd == "choose":
            led = lg.choose(led, args.n, args.words)
            print(f"#{args.n}: choice recorded.")
        elif cmd == "made":
            led = lg.made(led, tuple(args.ns), args.version)
            print(f"In {args.version}: {', '.join(f'#{n}' for n in args.ns)}. Check on its sheet.")
        elif cmd == "seen":
            led = lg.seen(led, tuple(args.ns), args.version)
            print(f"Seen on {args.version}: {', '.join(f'#{n}' for n in args.ns)}.")
        elif cmd == "reopen":
            led = lg.reopen(led, args.n, args.what)
            print(f"#{args.n} reopened: it is not on screen yet.")
        elif cmd == "hold":
            led = lg.hold(led, args.n, args.reason)
            print(f"#{args.n} on hold. Tell the director why.")
        elif cmd == "rule":
            led = lg.add_rule(led, args.words, args.rule, args.source)
            print("Rule added. Go through every cut it applies to, not only the one asked about.")
        elif cmd == "check":
            return _check(led, film, args.version, args.every)
    except lg.LedgerError as e:
        print(f"Not changed: {e}.")
        return 1
    path = lg.save(workspace, led)
    _summary(led)
    print(f"Ledger: {path.name}")
    return 0


def _summary(led: lg.Ledger) -> None:
    n = lg.counts(led)
    waiting = [
        (lg.State.OPEN, "to decide"),
        (lg.State.CHOOSING, "waiting for the director's choice"),
        (lg.State.DECIDED, "to make"),
        (lg.State.MADE, "to check on screen"),
    ]
    parts = [f"{n[s]} {label}" for s, label in waiting if n[s]]
    print(
        "Changes: "
        + ("; ".join(parts) if parts else "nothing waiting")
        + f" ({len(led.changes)} in all)"
    )


def _check(led: lg.Ledger, film: Any, version: str, every: float) -> int:
    items = lg.to_check(led, version)
    if not items:
        print(f"Nothing made in {version} is waiting to be checked.")
        return 0
    per_page = every * COLS * ROWS
    print(f"Look at each on {version}'s contact sheet, then `change seen` or `change reopen`:")
    for c in items:
        where = ""
        if film is not None and c.cut:
            sp = lg.span(film, c.cut)
            if sp:
                page = int(sp[0] // per_page) + 1
                where = f"  now {lg.clock(sp[0])}–{lg.clock(sp[1])}, sheet page {page}"
        print(f"  #{c.n} {c.decision}{where}")
        print(f"      asked: {c.words}")
    return 0


def status_line(workspace: Path) -> str | None:
    if not (workspace / lg.LEDGER_DATA).exists():
        return None
    led = lg.load(workspace)
    n = lg.counts(led)
    return (
        f"Changes: {n[lg.State.OPEN]} to decide, {n[lg.State.CHOOSING]} to choose, "
        f"{n[lg.State.DECIDED]} to make, {n[lg.State.MADE]} to check on screen"
    )
