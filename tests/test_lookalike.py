import dataclasses
from pathlib import Path
from typing import Any

from filmkit.import_storyboard import import_storyboard
from filmkit.lookalike import (
    COPY,
    SAME_PICTURE,
    H,
    Picture,
    W,
    keyframes_near_references,
    likeness,
    same_pictures,
    signature,
)
from filmkit.model import AiClip, Keyframe


def _stripes(step: int, shift: int = 0) -> bytes:
    px: list[int] = []
    for y in range(H):
        for x in range(W):
            v = 230 if ((x + shift) // step + y // step) % 2 else 20
            px += [v, v // 2, 255 - v]
    return bytes(px)


def test_the_same_picture_scores_one_and_a_different_one_low() -> None:
    a = signature(_stripes(4))

    assert likeness(a, a) > 0.999
    assert likeness(a, signature(_stripes(9, shift=3))) < SAME_PICTURE


def test_same_pictures_reports_pairs_in_different_cuts_only() -> None:
    same = (signature(_stripes(4)),)
    items = [
        Picture("1-1", "1-1-1", "clips/1-1-1/take-001.mp4", same),
        Picture("1-2", "1-2-1", "clips/1-2-1/take-001.mp4", same),
        Picture("1-2", "1-2-2", "clips/1-2-2/take-001.mp4", same),
        Picture("2-1", "2-1-1", "clips/2-1-1/take-001.mp4", (signature(_stripes(9, 3)),)),
    ]

    pairs = same_pictures(items)

    assert [(p.a.clip, p.b.clip) for p in pairs] == [("1-1-1", "1-2-1"), ("1-1-1", "1-2-2")]


def test_a_key_frame_that_copies_its_reference_is_found(
    tmp_path: Path, storyboard_raw: dict[str, Any]
) -> None:
    film = import_storyboard(storyboard_raw)
    refs = tmp_path / "refs"
    for clip_id in ("1-1-1", "1-2-1"):
        (refs / clip_id).mkdir(parents=True)
        (refs / clip_id / "frame.jpg").write_bytes(b"")
        kf = tmp_path / "clips" / clip_id / "keyframe-001.png"
        kf.parent.mkdir(parents=True)
        kf.write_bytes(b"")
    cuts = tuple(
        dataclasses.replace(
            c,
            clips=tuple(
                dataclasses.replace(k, keyframe=Keyframe(f"clips/{k.id}/keyframe-001.png"))
                if isinstance(k, AiClip)
                else k
                for k in c.clips
            ),
        )
        for c in film.cuts
    )
    film = dataclasses.replace(film, cuts=cuts)
    pictures = {
        refs / "1-1-1" / "frame.jpg": _stripes(4),
        tmp_path / "clips/1-1-1/keyframe-001.png": _stripes(4),  # the reference itself
        refs / "1-2-1" / "frame.jpg": _stripes(4),
        tmp_path / "clips/1-2-1/keyframe-001.png": _stripes(9, 3),  # a new picture
    }

    found = keyframes_near_references(film, tmp_path, refs, lambda p, _t: pictures[p])

    assert [(c.clip, c.score >= COPY) for c in found] == [("1-1-1", True)]
