"""Built figures: per-film HTML compositions in `figures/<clip id>.html`, written by people.

The plugin only mounts them; it never writes or changes them.
"""

from __future__ import annotations

from pathlib import Path

FIGURES_DIR = "figures"


def built_figures(workspace: Path) -> frozenset[str]:
    folder = workspace / FIGURES_DIR
    if not folder.is_dir():
        return frozenset()
    return frozenset(p.stem for p in folder.glob("*.html") if p.is_file())


def figure_path(clip_id: str) -> str:
    return f"{FIGURES_DIR}/{clip_id}.html"


FIGURE_KINDS = ("rank-roll", "pair")


def figure_from_template(kind: str, clip_id: str, sec: float) -> str:
    """A starting figure: `rank-roll` (several "No. 1" facts one after another) or `pair`
    (ours beside the comparison). The words in it are placeholders for the user to replace."""
    from importlib import resources

    text = resources.files("filmkit").joinpath(f"templates/figures/{kind}.html").read_text("utf-8")
    return text.replace("{{ID}}", f"fig-{clip_id}").replace("{{SEC}}", f"{sec:g}")
