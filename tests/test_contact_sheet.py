from pathlib import Path

from PIL import Image

from filmkit.contact_sheet import COLS, ROWS, compose, label, pages_of, sample_times


def test_a_still_every_two_and_a_half_seconds_inside_the_video() -> None:
    assert sample_times(10.0) == [0.0, 2.5, 5.0, 7.5]
    assert sample_times(10.1) == [0.0, 2.5, 5.0, 7.5, 10.0]


def test_labels_read_as_minutes_and_seconds() -> None:
    assert label(0) == "0:00.0"
    assert label(62.5) == "1:02.5"
    assert label(369.0) == "6:09.0"


def test_stills_are_split_into_pages() -> None:
    times = sample_times(369.0)

    pages = pages_of(times)

    assert len(times) == 148
    assert [len(p) for p in pages] == [COLS * ROWS] * 6 + [4]


def test_a_page_is_a_grid_of_the_stills(tmp_path: Path) -> None:
    stills: list[Path] = []
    for i, c in enumerate(("red", "green", "blue", "white", "black")):
        p = tmp_path / f"f{i}.jpg"
        Image.new("RGB", (160, 90), c).save(p)
        stills.append(p)
    out = tmp_path / "sheet.jpg"

    compose(stills, [0.0, 2.5, 5.0, 7.5, 10.0], out, cols=4)

    sheet = Image.open(out)
    assert sheet.size == (4 * 160 + 5 * 8, 2 * 90 + 3 * 8)
    r, g, b = sheet.convert("RGB").getpixel((8 + 80, 8 + 60))  # type: ignore[misc]
    assert r > 200 and g < 60 and b < 60  # the first still, below its label
