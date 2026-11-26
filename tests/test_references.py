from pathlib import Path

from filmkit.references import clip_folder, main_reference, reference_images


def _touch(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x")
    return path


def test_clip_folder_matches_bare_id_or_id_with_a_name(tmp_path: Path) -> None:
    named = tmp_path / "5-14-1_空撮_土地"
    named.mkdir()
    bare = tmp_path / "1-2-1"
    bare.mkdir()

    assert clip_folder(tmp_path, "5-14-1") == named
    assert clip_folder(tmp_path, "1-2-1") == bare


def test_clip_folder_does_not_confuse_similar_ids(tmp_path: Path) -> None:
    (tmp_path / "5-10-1_オープンファクトリー").mkdir()

    assert clip_folder(tmp_path, "5-1-1") is None


def test_clip_folder_is_none_without_a_root(tmp_path: Path) -> None:
    assert clip_folder(tmp_path / "missing", "1-1-1") is None


def test_reference_images_put_starred_first_then_by_name(tmp_path: Path) -> None:
    for name in ["b.jpg", "a.png", "★c.jpg", "notes.md", "d.JPG", "e.webp"]:
        _touch(tmp_path / name)

    names = [p.name for p in reference_images(tmp_path)]

    assert names == ["★c.jpg", "a.png", "b.jpg", "d.JPG", "e.webp"]


def test_main_reference_is_starred_file(tmp_path: Path) -> None:
    _touch(tmp_path / "5-14-1_x" / "a.jpg")
    star = _touch(tmp_path / "5-14-1_x" / "★ b.jpg")

    assert main_reference(tmp_path, "5-14-1") == star


def test_main_reference_falls_back_to_first_file(tmp_path: Path) -> None:
    first = _touch(tmp_path / "5-14-1" / "a.jpg")
    _touch(tmp_path / "5-14-1" / "b.jpg")

    assert main_reference(tmp_path, "5-14-1") == first


def test_main_reference_is_none_for_empty_or_missing_folder(tmp_path: Path) -> None:
    (tmp_path / "1-1-1").mkdir()

    assert main_reference(tmp_path, "1-1-1") is None
    assert main_reference(tmp_path, "9-9-9") is None
