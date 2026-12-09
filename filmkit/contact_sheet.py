"""A rendered film as pages of stills, one every few seconds, each labelled with its time.

Lay the pages beside the change list and go down it: every change should be visible at its
time, and nothing should have changed that wasn't asked for. Cheaper than watching the film
again after each round, and it catches a missing or wrong shot at a glance.
"""

from __future__ import annotations

import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

EVERY_SEC = 2.5
COLS, ROWS = 4, 6
THUMB_W = 480
PAD = 8


@dataclass(frozen=True)
class Page:
    path: Path
    first_sec: float
    last_sec: float


def sample_times(video_sec: float, every: float = EVERY_SEC) -> list[float]:
    """Times to show: every `every` seconds from 0, while still inside the video."""
    n = int(video_sec // every) + 1
    return [round(i * every, 3) for i in range(n) if i * every < video_sec]


def label(sec: float) -> str:
    m, s = divmod(sec, 60)
    return f"{int(m)}:{s:04.1f}"


def pages_of(times: list[float], per_page: int = COLS * ROWS) -> list[list[float]]:
    return [times[i : i + per_page] for i in range(0, len(times), per_page)]


def extract(video: Path, every: float, folder: Path) -> list[Path]:  # pragma: no cover - ffmpeg
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-i", str(video),
         "-vf", f"fps=1/{every},scale={THUMB_W}:-2", "-q:v", "3", str(folder / "f%05d.jpg")],
        check=True,
    )  # fmt: skip
    return sorted(folder.glob("f*.jpg"))


def compose(stills: list[Path], times: list[float], out: Path, cols: int = COLS) -> None:
    """One page: stills in a grid, the time in the top left of each."""
    first = Image.open(stills[0])
    w, h = first.size
    rows = -(-len(stills) // cols)
    sheet = Image.new("RGB", (cols * w + (cols + 1) * PAD, rows * h + (rows + 1) * PAD), "white")
    font = ImageFont.load_default(size=max(14, w // 20))
    for i, (still, sec) in enumerate(zip(stills, times, strict=True)):
        x = PAD + (i % cols) * (w + PAD)
        y = PAD + (i // cols) * (h + PAD)
        sheet.paste(Image.open(still).convert("RGB"), (x, y))
        draw = ImageDraw.Draw(sheet)
        text = label(sec)
        box = draw.textbbox((x + 8, y + 6), text, font=font)
        draw.rectangle((box[0] - 4, box[1] - 3, box[2] + 4, box[3] + 3), fill=(0, 0, 0))
        draw.text((x + 8, y + 6), text, fill="white", font=font)
    sheet.save(out, quality=88)


def contact_sheet(
    video: Path, video_sec: float, out_dir: Path, every: float = EVERY_SEC
) -> list[Page]:  # pragma: no cover - runs ffmpeg
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        stills = extract(video, every, Path(tmp))
        times = sample_times(video_sec, every)[: len(stills)]
        stills = stills[: len(times)]
        pages: list[Page] = []
        for n, chunk in enumerate(pages_of(times), start=1):
            start = times.index(chunk[0])
            path = out_dir / f"{video.stem}_sheet_{n:02d}.jpg"
            compose(stills[start : start + len(chunk)], chunk, path)
            pages.append(Page(path, chunk[0], chunk[-1]))
    return pages
