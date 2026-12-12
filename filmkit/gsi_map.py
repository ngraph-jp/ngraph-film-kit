# pyright: basic
# numpy arrays are untyped here; strict mode would flag every array operation.
"""Maps of Japan from the Geospatial Information Authority of Japan (GSI) tiles.

- relief: a shaded relief picture of any area, from the elevation tiles (dem_png), plus a
  height map (grey, for 3D in a figure) and where its edges lie (meta.json).
- dive: a video that falls from high above Japan straight down to one point, from the aerial
  photo tiles (seamlessphoto).

Both are materials for a figure (`figures/<clip id>.html`) or a clip, not a figure themselves.
GSI tiles may be used with their source shown. Each output folder holds `credit.txt`, and
`footage list` prints it with the other credits, so it reaches the end credits.

Needs numpy and Pillow (the `maps` extra).
"""

from __future__ import annotations

import json
import math
import subprocess
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEM_URL = "https://cyberjapandata.gsi.go.jp/xyz/dem_png/{z}/{x}/{y}.png"
PHOTO_URL = "https://cyberjapandata.gsi.go.jp/xyz/seamlessphoto/{z}/{x}/{y}.jpg"
DEM_CREDIT = "出典：国土地理院（地理院タイル　標高タイル） / Source: GSI Japan (elevation tiles)"
PHOTO_CREDIT = (
    "出典：国土地理院（地理院タイル　全国最新写真（シームレス）） / "
    "Source: GSI Japan (seamless aerial photos)"
)
MAPS_DIR = "maps"
TILE = 256
NO_DATA = 2**23
SEA = (30, 44, 78)
USER_AGENT = "filmkit (open-source film tool)"

Fetch = Callable[[str], bytes | None]  # URL -> bytes, or None when the tile doesn't exist


@dataclass(frozen=True)
class Box:
    west: float
    south: float
    east: float
    north: float


def tile_x(lon: float, z: float) -> float:
    return (lon + 180) / 360 * 2**z


def tile_y(lat: float, z: float) -> float:
    r = math.radians(lat)
    return (1 - math.log(math.tan(r) + 1 / math.cos(r)) / math.pi) / 2 * 2**z


def tiles_for(box: Box, z: int) -> tuple[int, int, int, int]:
    """(x0, y0, x1, y1) of the tiles covering the box, inclusive."""
    return (
        int(tile_x(box.west, z)),
        int(tile_y(box.north, z)),
        int(tile_x(box.east, z)),
        int(tile_y(box.south, z)),
    )


def elevation(rgb: Any) -> Any:
    """Metres from a dem_png tile (an H×W×3 uint8 array). NaN where there is no data (sea)."""
    import numpy as np

    v = rgb[..., 0].astype(np.int64) * 65536 + rgb[..., 1].astype(np.int64) * 256 + rgb[..., 2]
    metres = np.where(v < NO_DATA, v, v - 2**24) * 0.01
    return np.where(v == NO_DATA, np.nan, metres)


def fetch_cached(cache: Path) -> Fetch:  # pragma: no cover - network
    cache.mkdir(parents=True, exist_ok=True)

    def fetch(url: str) -> bytes | None:
        name = url.split("/xyz/")[1].replace("/", "_")
        path, none = cache / name, cache / (name + ".none")
        if path.exists():
            return path.read_bytes()
        if none.exists():
            return None
        for attempt in range(3):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(req, timeout=30) as r:
                    data: bytes = r.read()
                path.write_bytes(data)
                return data
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    none.touch()
                    return None
                time.sleep(1 + attempt)
            except OSError:
                time.sleep(1 + attempt)
        return None

    return fetch


def _mosaic_dem(box: Box, z: int, fetch: Fetch) -> tuple[Any, tuple[int, int, int, int]]:
    import io

    import numpy as np
    from PIL import Image

    x0, y0, x1, y1 = tiles_for(box, z)
    jobs = [(x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)]
    with ThreadPoolExecutor(6) as ex:
        got = list(ex.map(lambda j: fetch(DEM_URL.format(z=z, x=j[0], y=j[1])), jobs))
    el = np.full(((y1 - y0 + 1) * TILE, (x1 - x0 + 1) * TILE), np.nan, np.float32)
    for (x, y), data in zip(jobs, got, strict=True):
        if data:
            rgb = np.asarray(Image.open(io.BytesIO(data)).convert("RGB"))
            el[(y - y0) * TILE : (y - y0 + 1) * TILE, (x - x0) * TILE : (x - x0 + 1) * TILE] = (
                elevation(rgb)
            )
    return el, (x0, y0, x1 + 1, y1 + 1)


def _blur(a: Any, n: int) -> Any:
    import numpy as np

    for _ in range(n):
        a = (a + np.roll(a, 1, 0) + np.roll(a, -1, 0) + np.roll(a, 1, 1) + np.roll(a, -1, 1)) / 5
    return a


def shade(h: Any, exaggeration: float) -> Any:
    """Hillshade 0..1, lit from the north-west."""
    import numpy as np

    gy, gx = np.gradient(_blur(h, 1) * exaggeration)
    az, alt = math.radians(315), math.radians(42)
    slope = np.arctan(np.hypot(gx, gy))
    aspect = np.arctan2(-gx, gy)
    hs = np.sin(alt) * np.cos(slope) + np.cos(alt) * np.sin(slope) * np.cos(az - aspect)
    return np.clip(hs, 0, 1)


def colour(h: Any, sea: Any, hs: Any, top_m: float) -> Any:
    """Low land green-beige, high land toward pale stone, shaded; sea dark blue, lighter inshore."""
    import numpy as np

    t = np.clip(h / top_m, 0, 1) ** 0.6
    lo, mid, hi = (
        np.array([214, 214, 186.0]),
        np.array([176, 170, 140.0]),
        np.array([238, 234, 226.0]),
    )
    tt = t[..., None]
    land = np.where(
        tt < 0.55, lo + (mid - lo) * (tt / 0.55), mid + (hi - mid) * ((tt - 0.55) / 0.45)
    )
    land = land * (0.52 + 0.62 * hs[..., None])
    near = _blur((~sea).astype(np.float32), 14)
    water = np.array(SEA, np.float64)[None, None] + near[..., None] * np.array([46, 70, 96.0])
    return np.clip(np.where(sea[..., None], water, land), 0, 255).astype(np.uint8)


def relief(
    out: Path, box: Box, zoom: int, fetch: Fetch, exaggeration: float = 0.02, top_m: float = 2600
) -> dict[str, Any]:
    """Write relief.jpg, height.png (0..top_m metres as 0..255), meta.json and credit.txt."""
    import numpy as np
    from PIL import Image

    el, tiles = _mosaic_dem(box, zoom, fetch)
    sea = np.isnan(el) | (el <= 0)
    h = np.where(sea, 0, el)
    rgb = colour(h, sea, shade(h, exaggeration), top_m)
    out.mkdir(parents=True, exist_ok=True)
    Image.fromarray(rgb).save(out / "relief.jpg", quality=90)
    grey = (np.clip(_blur(h, 1) / top_m, 0, 1) * 255).astype(np.uint8)
    Image.fromarray(grey).save(out / "height.png")
    meta = {
        "zoom": zoom,
        "tiles": tiles,
        "width": int(rgb.shape[1]),
        "height": int(rgb.shape[0]),
        "top_m": top_m,
        "box": [box.west, box.south, box.east, box.north],
        "pixel_of": "x = (tile_x(lon, zoom) - tiles[0]) * 256, "
        "y = (tile_y(lat, zoom) - tiles[1]) * 256",
    }
    (out / "meta.json").write_text(json.dumps(meta, indent=1) + "\n", "utf-8")
    (out / "credit.txt").write_text(DEM_CREDIT + "\n", "utf-8")
    return meta


def zoom_at(u: float, z_from: float, z_to: float) -> float:
    """Zoom level at progress u (0..1): eases in and out, but keeps moving at the ends."""
    eased = u * u * (3 - 2 * u) * 0.6 + u * 0.4
    return z_from + (z_to - z_from) * eased


class _Photo:
    """Aerial photo mosaics around one point, one per whole zoom level, cached."""

    def __init__(self, lon: float, lat: float, fetch: Fetch, size: tuple[int, int]) -> None:
        self.lon, self.lat, self.fetch, self.size = lon, lat, fetch, size
        self.levels: dict[int, tuple[Any, float, float]] = {}
        # Wide enough for the next level too: it is blended in at half the scale.
        self.nx = size[0] // TILE + 2
        self.ny = size[1] // TILE + 2

    def level(self, z: int) -> tuple[Any, float, float]:
        import io

        from PIL import Image

        if z in self.levels:
            return self.levels[z]
        fx, fy = tile_x(self.lon, z), tile_y(self.lat, z)
        cx, cy = int(fx), int(fy)
        jobs = [
            (cx + i, cy + j)
            for j in range(-self.ny, self.ny + 1)
            for i in range(-self.nx, self.nx + 1)
        ]
        with ThreadPoolExecutor(8) as ex:
            got = list(ex.map(lambda j: self.fetch(PHOTO_URL.format(z=z, x=j[0], y=j[1])), jobs))
        im = Image.new("RGB", ((2 * self.nx + 1) * TILE, (2 * self.ny + 1) * TILE), SEA)
        for (x, y), data in zip(jobs, got, strict=True):
            if data:
                tile = Image.open(io.BytesIO(data)).convert("RGB")
                im.paste(tile, ((x - cx + self.nx) * TILE, (y - cy + self.ny) * TILE))
        px, py = (fx - cx + self.nx) * TILE, (fy - cy + self.ny) * TILE
        self.levels[z] = (im, px, py)
        return self.levels[z]

    def view(self, z: int, at: float) -> Any:
        from PIL import Image

        im, px, py = self.level(z)
        s = 2 ** (at - z)
        w, h = self.size[0] / s, self.size[1] / s
        affine = (1 / s, 0, px - w / 2, 0, 1 / s, py - h / 2)
        return im.transform(
            self.size, Image.Transform.AFFINE, affine, Image.Resampling.BICUBIC, fillcolor=SEA
        )

    def frame(self, at: float) -> Any:
        from PIL import Image

        z = math.floor(at)
        img = self.view(z, at)
        blend = min(1.0, (at - z) * 1.6)
        return Image.blend(img, self.view(z + 1, at), blend) if blend > 0.02 else img


def dive(
    out: Path,
    lon: float,
    lat: float,
    sec: float,
    fetch: Fetch,
    z_from: float = 7.5,  # higher up, the photo tiles have grey gaps and stripes at sea
    z_to: float = 16.2,
    fps: int = 30,
    size: tuple[int, int] = (1920, 1080),
) -> Path:  # pragma: no cover - runs ffmpeg and needs tiles
    """Write dive.mp4 and credit.txt: from zoom z_from down to z_to over the point."""
    out.mkdir(parents=True, exist_ok=True)
    photo = _Photo(lon, lat, fetch, size)
    video = out / "dive.mp4"
    n = max(2, round(sec * fps))
    enc = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-s", f"{size[0]}x{size[1]}", "-r", str(fps), "-i", "-",
         "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", str(video)],
        stdin=subprocess.PIPE,
    )  # fmt: skip
    assert enc.stdin is not None
    for f in range(n):
        enc.stdin.write(photo.frame(zoom_at(f / (n - 1), z_from, z_to)).tobytes())
    enc.stdin.close()
    if enc.wait() != 0:
        raise RuntimeError("ffmpeg failed to write the dive")
    (out / "credit.txt").write_text(PHOTO_CREDIT + "\n", "utf-8")
    return video


def map_credits(workspace: Path) -> tuple[str, ...]:
    """Every credit line the maps in the film folder need, once each."""
    folder = workspace / MAPS_DIR
    if not folder.is_dir():
        return ()
    lines = (p.read_text("utf-8").strip() for p in sorted(folder.glob("*/credit.txt")))
    return tuple(dict.fromkeys(line for line in lines if line))
