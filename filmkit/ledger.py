"""The change ledger: every request from the director, in their own words, until it is seen fixed.

One line per request. A request moves through:

  open      the director's words, and where in the film (a time in the version they watched)
  decided   what we will do about it, said back in plain words
  choosing  (only when the decision needs options) samples shown, waiting for the director
  made      put into a version
  seen      checked on that version's contact sheet, at its time
  held      not doing it, with the reason

"made" and "seen" are separate on purpose: a change that went in can still be missing or too
small on screen, and only looking at the render tells. A rule is a standard the director set
once ("keep moving the way the last shot was heading"); it applies to every cut, not just one.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, replace
from enum import Enum
from pathlib import Path
from typing import Any

from filmkit.model import Film
from filmkit.timeline import clip_slots, cut_length, cut_starts

LEDGER_DATA = "changes.json"
LEDGER_FILES = {"ja": "修正台帳.md", "en": "CHANGE_LOG.md"}
NEEDS = ("options", "money", "facts")


class State(Enum):
    OPEN = "open"
    DECIDED = "decided"
    CHOOSING = "choosing"
    MADE = "made"
    SEEN = "seen"
    HELD = "held"


@dataclass(frozen=True)
class Change:
    n: int
    words: str
    watched: str | None = None  # the version the director was watching, e.g. "v7"
    at: str | None = None  # the time they named in it, as they said it
    cut: str | None = None
    clip: str | None = None
    decision: str | None = None
    needs: tuple[str, ...] = ()
    options: tuple[str, ...] = ()
    chosen: str | None = None
    made_in: str | None = None
    seen_in: str | None = None
    held: str | None = None
    notes: tuple[str, ...] = ()

    @property
    def state(self) -> State:
        if self.held:
            return State.HELD
        if self.seen_in:
            return State.SEEN
        if self.made_in:
            return State.MADE
        if self.decision is None:
            return State.OPEN
        if "options" in self.needs and self.chosen is None:
            return State.CHOOSING
        return State.DECIDED


@dataclass(frozen=True)
class Rule:
    n: int
    words: str
    rule: str
    source: int | None = None


@dataclass(frozen=True)
class Ledger:
    lang: str = "ja"
    changes: tuple[Change, ...] = ()
    rules: tuple[Rule, ...] = ()

    def get(self, n: int) -> Change:
        for c in self.changes:
            if c.n == n:
                return c
        raise LedgerError(f"no change #{n}")


class LedgerError(Exception):
    pass


# --- times -------------------------------------------------------------------------------


def parse_time(text: str) -> float:
    """'3:40', '3:40.5', '1:02:03' or '220' -> seconds."""
    if not re.fullmatch(r"\d+(\.\d+)?|\d+:\d{1,2}(\.\d+)?|\d+:\d{2}:\d{2}(\.\d+)?", text.strip()):
        raise LedgerError(f"not a time: {text!r} (write it like 3:40)")
    sec = 0.0
    for part in text.strip().split(":"):
        sec = sec * 60 + float(part)
    return sec


def clock(sec: float) -> str:
    m, s = divmod(int(sec), 60)
    return f"{m}:{s:02d}"


def locate(film: Film, sec: float) -> tuple[str, str | None]:
    """The cut and clip playing at a time in the film as it is now."""
    for cut, start in zip(film.cuts, cut_starts(film), strict=True):
        length = cut_length(cut, film.settings)
        if start <= sec < start + length:
            for slot in clip_slots(cut, start, length):
                if slot.start <= sec < slot.start + slot.duration:
                    return cut.id, slot.clip.id
            return cut.id, None
    raise LedgerError(f"{clock(sec)} is past the end of the film")


def span(film: Film, cut_id: str) -> tuple[float, float] | None:
    """Where a cut plays now, in seconds."""
    for cut, start in zip(film.cuts, cut_starts(film), strict=True):
        if cut.id == cut_id:
            return start, start + cut_length(cut, film.settings)
    return None


# --- changes -----------------------------------------------------------------------------


def add(
    ledger: Ledger, words: str, film: Film | None, at: str | None, watched: str | None
) -> Ledger:
    cut = clip = None
    if at is not None:
        sec = parse_time(at)
        if film is not None:
            cut, clip = locate(film, sec)
    n = max((c.n for c in ledger.changes), default=0) + 1
    change = Change(n, words.strip(), watched, at, cut, clip)
    return replace(ledger, changes=(*ledger.changes, change))


def _update(ledger: Ledger, n: int, **fields: Any) -> Ledger:
    ledger.get(n)
    return replace(
        ledger,
        changes=tuple(replace(c, **fields) if c.n == n else c for c in ledger.changes),
    )


def decide(ledger: Ledger, n: int, decision: str, needs: tuple[str, ...] = ()) -> Ledger:
    bad = [x for x in needs if x not in NEEDS]
    if bad:
        raise LedgerError(f"needs is one of {', '.join(NEEDS)}, not {', '.join(bad)}")
    return _update(ledger, n, decision=decision.strip(), needs=needs)


def show_options(ledger: Ledger, n: int, files: tuple[str, ...]) -> Ledger:
    c = ledger.get(n)
    if c.decision is None:
        raise LedgerError(f"#{n} has no decision yet: decide first")
    if len(files) < 2:
        raise LedgerError("show at least two options")
    needs = c.needs if "options" in c.needs else (*c.needs, "options")
    return _update(ledger, n, options=files, needs=needs, chosen=None)


def choose(ledger: Ledger, n: int, words: str) -> Ledger:
    c = ledger.get(n)
    if not c.options:
        raise LedgerError(f"#{n} has no options shown yet")
    return _update(ledger, n, chosen=words.strip())


def made(ledger: Ledger, ns: tuple[int, ...], version: str) -> Ledger:
    for n in ns:
        state = ledger.get(n).state
        if state is State.OPEN:
            raise LedgerError(f"#{n} has no decision: say what you will do first")
        if state is State.CHOOSING:
            raise LedgerError(f"#{n} is waiting for the director to choose an option")
        if state is State.HELD:
            raise LedgerError(f"#{n} is on hold")
        ledger = _update(ledger, n, made_in=version, seen_in=None)
    return ledger


def seen(ledger: Ledger, ns: tuple[int, ...], version: str) -> Ledger:
    for n in ns:
        c = ledger.get(n)
        if c.made_in is None:
            raise LedgerError(f"#{n} is not in a version yet")
        ledger = _update(ledger, n, seen_in=version)
    return ledger


def reopen(ledger: Ledger, n: int, what_the_screen_shows: str) -> Ledger:
    """It went in, but the render doesn't show it (missing, too small, wrong place)."""
    c = ledger.get(n)
    note = f"{c.made_in or '?'}: {what_the_screen_shows.strip()}"
    return _update(ledger, n, made_in=None, seen_in=None, notes=(*c.notes, note))


def hold(ledger: Ledger, n: int, reason: str) -> Ledger:
    return _update(ledger, n, held=reason.strip())


def add_rule(ledger: Ledger, words: str, rule: str, source: int | None) -> Ledger:
    if source is not None:
        ledger.get(source)
    n = max((r.n for r in ledger.rules), default=0) + 1
    ledger = replace(ledger, rules=(*ledger.rules, Rule(n, words.strip(), rule.strip(), source)))
    if source is not None and ledger.get(source).decision is None:
        ledger = decide(ledger, source, f"rule {n}: {rule.strip()}")
    return ledger


def counts(ledger: Ledger) -> dict[State, int]:
    out = dict.fromkeys(State, 0)
    for c in ledger.changes:
        out[c.state] += 1
    return out


def to_check(ledger: Ledger, version: str) -> tuple[Change, ...]:
    """Made in this version, not yet seen on its render."""
    return tuple(c for c in ledger.changes if c.made_in == version and c.seen_in is None)


# --- storage -----------------------------------------------------------------------------


def load(workspace: Path, lang: str = "ja") -> Ledger:
    path = workspace / LEDGER_DATA
    if not path.exists():
        return Ledger(lang=lang)
    d = json.loads(path.read_text("utf-8"))
    changes = tuple(_change(c) for c in d["changes"])
    rules = tuple(Rule(**r) for r in d["rules"])
    return Ledger(d.get("lang", lang), changes, rules)


def _change(d: dict[str, Any]) -> Change:
    return Change(
        n=int(d["n"]),
        words=str(d["words"]),
        watched=d.get("watched"),
        at=d.get("at"),
        cut=d.get("cut"),
        clip=d.get("clip"),
        decision=d.get("decision"),
        needs=tuple(d.get("needs", ())),
        options=tuple(d.get("options", ())),
        chosen=d.get("chosen"),
        made_in=d.get("made_in"),
        seen_in=d.get("seen_in"),
        held=d.get("held"),
        notes=tuple(d.get("notes", ())),
    )


def save(workspace: Path, ledger: Ledger) -> Path:
    d = {
        "lang": ledger.lang,
        "changes": [c.__dict__ for c in ledger.changes],
        "rules": [r.__dict__ for r in ledger.rules],
    }
    (workspace / LEDGER_DATA).write_text(
        json.dumps(d, ensure_ascii=False, indent=1) + "\n", "utf-8"
    )
    path = workspace / LEDGER_FILES[ledger.lang]
    path.write_text(render(ledger), "utf-8")
    return path


# --- the readable ledger -----------------------------------------------------------------

_JA = {
    State.OPEN: "決め待ち",
    State.DECIDED: "決め済み",
    State.CHOOSING: "案を選んでもらう",
    State.MADE: "入れた（画面で未確認）",
    State.SEEN: "画面で確かめた",
    State.HELD: "保留",
}
_NEEDS_JA = {"options": "案を出す", "money": "費用が要る", "facts": "事実の確認が要る"}


def _cell(text: str) -> str:
    return text.replace("|", "／").replace("\n", " ")


def _state(c: Change, ja: bool) -> str:
    s = c.state
    if not ja:
        detail = {State.MADE: c.made_in, State.SEEN: c.seen_in, State.HELD: c.held}.get(s)
        return f"{s.value} ({detail})" if detail else s.value
    detail = {State.MADE: c.made_in, State.SEEN: c.seen_in, State.HELD: c.held}.get(s)
    return f"{_JA[s]}（{detail}）" if detail else _JA[s]


def _where(c: Change) -> str:
    place = c.clip or c.cut or ""
    when = f"{c.watched or ''} {c.at or ''}".strip()
    return " ".join(x for x in (when, f"[{place}]" if place else "") if x)


def render(ledger: Ledger) -> str:
    ja = ledger.lang == "ja"
    lines = (
        [
            "# 修正台帳",
            "",
            "1件1行。監督の言葉はそのまま残す。制作側が `filmkit change` で書く"
            "（この表は手で直さない。直しても次のコマンドで書き直される）。",
            "「入れた」は版に入れただけ。コマ一覧で画面を見て、"
            "言われたとおりになっていたら「画面で確かめた」。",
            "",
            "| # | 監督の言葉 | どこ | 決め | 状態 |",
            "|---|---|---|---|---|",
        ]
        if ja
        else [
            "# Change log",
            "",
            "One line per request, in the director's own words. Written by `filmkit change`; "
            "don't edit by hand (the next command rewrites it).",
            '"made" means it went into a version; "seen" means it was checked on that '
            "version's contact sheet.",
            "",
            "| # | Director's words | Where | Decision | State |",
            "|---|---|---|---|---|",
        ]
    )
    for c in ledger.changes:
        decision = c.decision or ""
        if c.needs and ja:
            decision += "（" + "・".join(_NEEDS_JA[x] for x in c.needs) + "）"
        elif c.needs:
            decision += " (needs " + ", ".join(c.needs) + ")"
        if c.chosen:
            decision += f"　選んだ案：{c.chosen}" if ja else f" Chosen: {c.chosen}"
        for note in c.notes:
            decision += f"　画面で不足 {note}" if ja else f" Not on screen in {note}"
        lines.append(
            f"| {c.n} | {_cell(c.words)} | {_cell(_where(c))} | {_cell(decision)} | "
            f"{_cell(_state(c, ja))} |"
        )
    if ledger.rules:
        lines += [
            "",
            "## 物差し（全体に当てる決め）" if ja else "## Rules (apply to every cut)",
            "",
        ]
        for r in ledger.rules:
            src = (
                f"（#{r.source} から）"
                if ja and r.source
                else f" (from #{r.source})"
                if r.source
                else ""
            )
            lines.append(
                f"- {r.rule}　「{r.words}」{src}" if ja else f'- {r.rule} "{r.words}"{src}'
            )
    return "\n".join(lines) + "\n"
