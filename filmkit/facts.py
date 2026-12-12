"""The fact table: every number shown on screen, with where it comes from and how it may be said.

A number goes on screen only once it is in this table, with its source and year, in the exact
words it may be shown in. Wording matters as much as the number: "全国シェア 51%" and
"約半分" are different claims, and a careful-sounding rewrite can change what is claimed.
`check` lists any number in the storyboard's on-screen text, name tags, overlays or charts that
no fact covers.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from filmkit.model import BarChart, Cut, Film, Overlay

FACTS_DATA = "facts.json"
FACTS_FILES = {"ja": "データ表.md", "en": "FACTS.md"}

_NUM = r"\d+(?:[.,]\d+)*"
_NUMBER = re.compile(_NUM)


@dataclass(frozen=True)
class Fact:
    n: int
    shown: str  # the exact words it may appear in on screen
    source: str  # who published it, and which table or report
    year: str  # the year or date the figure is for
    url: str = ""
    note: str = ""  # how not to say it, definitions, the comparison
    cuts: tuple[str, ...] = ()  # where it is used; empty: anywhere


class FactError(Exception):
    pass


def numbers_in(text: str) -> tuple[str, ...]:
    return tuple(m.group(0) for m in _NUMBER.finditer(text))


def shown_texts(cut: Cut) -> tuple[str, ...]:
    """Everything a cut puts on screen as text."""
    texts = [cut.on_screen_text, cut.name_tag]
    match cut.figure:
        case Overlay():
            texts += [cut.figure.text, cut.figure.note]
        case BarChart():
            texts += [b.display for b in cut.figure.bars] + [cut.figure.note]
        case None:
            pass
    return tuple(t for t in texts if t)


_HIDDEN = re.compile(r"<(style|script)\b.*?</\1>|<!--.*?-->", re.S)
_TAG = re.compile(r"<[^>]+>")


def figure_words(html: str) -> tuple[str, ...]:
    """The text a built figure shows: its HTML text, not its styles, scripts or comments."""
    text = _TAG.sub("\n", _HIDDEN.sub("", html))
    return tuple(s.strip() for s in text.splitlines() if s.strip())


def placeholders(html: str) -> tuple[str, ...]:
    """Template words still waiting to be replaced: [[...]]."""
    return tuple(re.findall(r"\[\[.*?\]\]", re.sub(r"<!--.*?-->", "", html, flags=re.S)))


def unsourced(
    film: Film, facts: tuple[Fact, ...], figures: Mapping[str, str] | None = None
) -> list[tuple[str, str, str]]:
    """(cut id, number, the text it is in) for each number on screen that no fact covers.

    figures: built figure HTML by clip id; their text counts as on screen in their cut."""
    out: list[tuple[str, str, str]] = []
    figures = figures or {}
    for cut in film.cuts:
        usable = [f.shown for f in facts if not f.cuts or cut.id in f.cuts]
        shown = list(shown_texts(cut))
        for clip in cut.clips:
            if clip.id in figures:
                shown += [w for w in figure_words(figures[clip.id]) if not placeholders(w)]
        for text in shown:
            for num in numbers_in(text):
                if not any(num in numbers_in(s) for s in usable):
                    out.append((cut.id, num, text))
    return out


def add(
    facts: tuple[Fact, ...],
    shown: str,
    source: str,
    year: str,
    url: str = "",
    note: str = "",
    cuts: tuple[str, ...] = (),
) -> tuple[Fact, ...]:
    if not numbers_in(shown):
        raise FactError(f"no number in {shown!r}: write it as it will appear on screen")
    if not source.strip() or not year.strip():
        raise FactError("a fact needs its source and its year")
    n = max((f.n for f in facts), default=0) + 1
    return (*facts, Fact(n, shown.strip(), source.strip(), year.strip(), url, note, cuts))


def drop(facts: tuple[Fact, ...], n: int) -> tuple[Fact, ...]:
    if not any(f.n == n for f in facts):
        raise FactError(f"no fact #{n}")
    return tuple(f for f in facts if f.n != n)


def amend(facts: tuple[Fact, ...], n: int, **fields: Any) -> tuple[Fact, ...]:
    if not any(f.n == n for f in facts):
        raise FactError(f"no fact #{n}")
    return tuple(replace(f, **fields) if f.n == n else f for f in facts)


def load(workspace: Path) -> tuple[Fact, ...]:
    path = workspace / FACTS_DATA
    if not path.exists():
        return ()
    rows: list[dict[str, Any]] = json.loads(path.read_text("utf-8"))
    return tuple(
        Fact(
            n=int(r["n"]),
            shown=str(r["shown"]),
            source=str(r["source"]),
            year=str(r["year"]),
            url=str(r.get("url", "")),
            note=str(r.get("note", "")),
            cuts=tuple(r.get("cuts", ())),
        )
        for r in rows
    )


def save(workspace: Path, facts: tuple[Fact, ...], lang: str) -> Path:
    rows = [{**f.__dict__, "cuts": list(f.cuts)} for f in facts]
    (workspace / FACTS_DATA).write_text(
        json.dumps(rows, ensure_ascii=False, indent=1) + "\n", "utf-8"
    )
    path = workspace / FACTS_FILES[lang]
    path.write_text(render(facts, lang), "utf-8")
    return path


def _cell(text: str) -> str:
    return text.replace("|", "／").replace("\n", " ")


def render(facts: tuple[Fact, ...], lang: str) -> str:
    ja = lang == "ja"
    head = (
        [
            "# データ表",
            "",
            "画面に出す数字は、この表にある物だけ。言い方は「画面の書き方」の列のまま変えない。"
            "`filmkit fact` で書く（手で直さない）。",
            "",
            "| # | 画面の書き方 | 出どころ | 年 | 注意 | 使う場面 |",
        ]
        if ja
        else [
            "# Facts",
            "",
            "Only numbers in this table go on screen, in the exact words of the 'shown as' column. "
            "Written by `filmkit fact`; don't edit by hand.",
            "",
            "| # | Shown as | Source | Year | Note | Cuts |",
        ]
    )
    lines = [*head, "|---|---|---|---|---|---|"]
    for f in facts:
        source = f"[{_cell(f.source)}]({f.url})" if f.url else _cell(f.source)
        lines.append(
            f"| {f.n} | {_cell(f.shown)} | {source} | {_cell(f.year)} | {_cell(f.note)} | "
            f"{' '.join(f.cuts)} |"
        )
    return "\n".join(lines) + "\n"
