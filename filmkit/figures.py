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
