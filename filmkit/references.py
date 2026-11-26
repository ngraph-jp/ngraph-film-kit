"""Reference images: a shared folder with one subfolder per clip, filled by anyone on the film.

A subfolder is named after the clip id, alone or followed by "_" and a name (`5-14-1_空撮`).
A file name starting with ★ marks the main reference; otherwise the first file by name is.
"""

from __future__ import annotations

from pathlib import Path

IMAGE_SUFFIXES = frozenset({".jpg", ".jpeg", ".png", ".webp"})
MAIN_MARK = "★"


def clip_folder(root: Path, clip_id: str) -> Path | None:
    if not root.is_dir():
        return None
    matches = sorted(
        p
        for p in root.iterdir()
        if p.is_dir() and (p.name == clip_id or p.name.startswith(f"{clip_id}_"))
    )
    return matches[0] if matches else None


def reference_images(folder: Path) -> tuple[Path, ...]:
    images = [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES]
    return tuple(sorted(images, key=lambda p: (not p.name.startswith(MAIN_MARK), p.name)))


def clip_references(root: Path, clip_id: str) -> tuple[Path, ...]:
    folder = clip_folder(root, clip_id)
    return reference_images(folder) if folder else ()


def main_reference(root: Path, clip_id: str) -> Path | None:
    images = clip_references(root, clip_id)
    return images[0] if images else None
