import dataclasses
from pathlib import Path
from typing import Any

from filmkit.import_storyboard import import_storyboard
from filmkit.model import (
    AiClip,
    Gate,
    Keyframe,
    MusicCue,
    MusicUse,
    Narration,
    Style,
    Take,
    TakeId,
)
from filmkit.store import load_film, save_film


def test_round_trip_keeps_everything(tmp_path: Path, storyboard_raw: dict[str, Any]) -> None:
    film = import_storyboard(storyboard_raw)
    clip = film.cuts[0].clips[0]
    assert isinstance(clip, AiClip)
    take = Take(
        id=TakeId("take-001"),
        path="clips/1-1-1/take-001.mp4",
        prompt="p",
        model="m",
        resolution="1080p",
        duration_s=7,
        cost_usd=0.73,
        created_at="2026-11-25T10:00:00+09:00",
    )
    clip = dataclasses.replace(
        clip,
        image_prompt="img",
        motion_prompt="mov",
        keyframe=Keyframe("k.png"),
        takes=(take,),
        chosen=take.id,
    )
    cut = dataclasses.replace(
        film.cuts[0],
        clips=(clip,),
        voiced=Narration(text_hash="abc", audio="audio/1-1.wav", audio_sec=2.5),
    )
    film = dataclasses.replace(
        film,
        cuts=(cut, *film.cuts[1:]),
        approvals=frozenset({Gate.ANIMATIC}),
        style=Style(look="quiet winter light", avoid="no text"),
        music=(MusicCue("music/a.m4a", MusicUse.REFERENCE, "Suno", 0.0, 1.5, 100.0, 40.0),),
    )

    save_film(tmp_path, film)

    assert load_film(tmp_path) == film


def test_load_returns_none_without_film_json(tmp_path: Path) -> None:
    assert load_film(tmp_path) is None


def test_old_narration_without_a_voice_loads_with_an_empty_voice(
    storyboard_raw: dict[str, Any],
) -> None:
    from filmkit.store import film_from_dict, film_to_dict

    film = import_storyboard(storyboard_raw)
    voiced = dataclasses.replace(film.cuts[1], voiced=Narration("h", "audio/1-2.wav", 2.0, "x"))
    d = film_to_dict(dataclasses.replace(film, cuts=(film.cuts[0], voiced, *film.cuts[2:])))
    del d["cuts"][1]["voiced"]["voice"]

    loaded = film_from_dict(d)

    assert loaded.cuts[1].voiced == Narration("h", "audio/1-2.wav", 2.0, "")
