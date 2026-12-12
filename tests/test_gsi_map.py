import io
import json
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from filmkit.gsi_map import (
    DEM_CREDIT,
    Box,
    elevation,
    map_credits,
    relief,
    tile_x,
    tile_y,
    tiles_for,
    zoom_at,
)


def test_tile_numbers_match_the_web_map_scheme() -> None:
    # A point in Fukui (136.2236, 36.0621) is in tile 899/401 at zoom 10.
    assert int(tile_x(136.2236, 10)) == 899
    assert int(tile_y(36.0621, 10)) == 401
    assert tile_x(-180, 3) == 0
    assert tile_y(0, 1) == pytest.approx(1.0)


def test_tiles_for_covers_the_box() -> None:
    x0, y0, x1, y1 = tiles_for(Box(135.0, 35.0, 137.0, 37.0), 8)

    assert x0 <= tile_x(135.0, 8) < x1 + 1
    assert y0 <= tile_y(37.0, 8) < y1 + 1


def _dem_png(metres: float | None) -> bytes:
    v = 2**23 if metres is None else round(metres * 100) % 2**24
    rgb = np.zeros((256, 256, 3), np.uint8)
    rgb[...] = (v >> 16, (v >> 8) & 255, v & 255)
    buf = io.BytesIO()
    Image.fromarray(rgb).save(buf, format="PNG")
    return buf.getvalue()


def test_elevation_reads_metres_sea_and_below_sea_level() -> None:
    rgb = np.array([[[0, 0, 100], [128, 0, 0], [255, 255, 156]]], np.uint8)

    el = elevation(rgb)

    assert el[0, 0] == pytest.approx(1.0)
    assert np.isnan(el[0, 1])
    assert el[0, 2] == pytest.approx(-1.0)


def test_relief_writes_pictures_meta_and_credit(tmp_path: Path) -> None:
    box = Box(136.0, 35.9, 136.3, 36.1)
    x0, _, _, _ = tiles_for(box, 10)

    def fetch(url: str) -> bytes | None:
        x = int(url.rsplit("/", 2)[1])
        return _dem_png(None) if x == x0 else _dem_png(800.0)  # sea in the west column

    meta = relief(tmp_path / "fukui", box, 10, fetch)

    out = tmp_path / "fukui"
    assert {p.name for p in out.iterdir()} == {
        "relief.jpg",
        "height.png",
        "meta.json",
        "credit.txt",
    }
    img = Image.open(out / "relief.jpg").convert("RGB")
    assert img.size == (meta["width"], meta["height"])
    sea = img.getpixel((10, 10))
    land = img.getpixel((meta["width"] - 10, 10))
    assert isinstance(sea, tuple) and isinstance(land, tuple)
    assert sea[2] > sea[0]  # blue
    assert land[0] > sea[0]
    assert json.loads((out / "meta.json").read_text("utf-8"))["zoom"] == 10


def test_map_credits_lists_each_source_once(tmp_path: Path) -> None:
    for name in ("japan", "fukui"):
        (tmp_path / "maps" / name).mkdir(parents=True)
        (tmp_path / "maps" / name / "credit.txt").write_text(DEM_CREDIT + "\n", "utf-8")

    assert map_credits(tmp_path) == (DEM_CREDIT,)


def test_the_dive_starts_and_ends_at_the_asked_zooms() -> None:
    assert zoom_at(0, 6.3, 16.2) == pytest.approx(6.3)
    assert zoom_at(1, 6.3, 16.2) == pytest.approx(16.2)
    assert 6.3 < zoom_at(0.5, 6.3, 16.2) < 16.2
