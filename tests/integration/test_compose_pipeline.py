from __future__ import annotations

from itertools import cycle
from pathlib import Path

import pytest

from pipeline.edit import compose_short
from pipeline.generate_sfx import generate_all
from pipeline.memory import MemoryProfiler
from pipeline.recipe import load_recipe
from pipeline.sfx import detect_sound_cues
from pipeline.tts import words_to_segments
from tests.conftest import ffmpeg_available, probe_video, write_color_clip, write_tone

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not ffmpeg_available(), reason="ffmpeg/ffprobe required"),
]

ROOT = Path(__file__).resolve().parents[2]
COLORS = ["red", "orange", "yellow", "green", "blue", "purple", "white", "gray"]


def _fixture_words(duration: float) -> list[dict]:
    tokens = [
        "Thirty",
        "days.",
        "Boil",
        "salted",
        "water.",
        "Melt",
        "butter",
        "in",
        "a",
        "pan.",
        "Add",
        "sliced",
        "garlic.",
        "Drain",
        "the",
        "pasta.",
        "Plate",
        "it.",
        "Comment",
        "A",
        "or",
        "B.",
    ]
    slot = duration / len(tokens)
    return [
        {"word": word, "start": index * slot, "end": (index + 1) * slot}
        for index, word in enumerate(tokens)
    ]


def test_compose_short_from_fixture_shots(tmp_path: Path):
    recipe = load_recipe(ROOT / "recipes" / "day01.yaml")
    shots_dir = tmp_path / "shots"
    duration = 4.0
    for shot, color in zip(recipe["shots"], cycle(COLORS)):
        write_color_clip(shots_dir / f"{shot['id']}.mp4", duration=0.6, color=color)

    generate_all(tmp_path / "sfx")
    audio_path = write_tone(tmp_path / "narration.mp3", duration)
    words = _fixture_words(duration)
    output_path = tmp_path / "short.mp4"

    profiler = MemoryProfiler(enabled=True, budget_mb=1536)
    with profiler.stage("compose"):
        compose_short(recipe, audio_path, words, shots_dir, output_path)
    payload = profiler.write(tmp_path / "memory.json")
    profiler.stop()

    assert output_path.exists()
    probe = probe_video(output_path)
    stream = probe["streams"][0]
    assert stream["width"] == 1080
    assert stream["height"] == 1920
    assert stream["codec_name"] == "h264"
    assert 3.5 <= float(probe["format"]["duration"]) <= 4.6
    assert payload["within_budget"] is True
    assert payload["peak_rss_mb"] < 1536


def test_sound_cues_cover_cook_steps():
    recipe = load_recipe(ROOT / "recipes" / "day01.yaml")
    tokens = recipe["narration"].split()
    words = [
        {"word": word, "start": index * 0.2, "end": index * 0.2 + 0.2}
        for index, word in enumerate(tokens)
    ]
    from pipeline.config import load_sfx_config

    cues = detect_sound_cues(recipe["narration"], words, load_sfx_config()["keywords"])
    from pipeline.sfx import detect_shot_cook_cues

    cues.extend(detect_shot_cook_cues(recipe, 68.4))
    effects = {cue.effect for cue in cues}
    assert {"boil", "sizzle", "bubble", "cook", "plate", "vote", "fork", "napkin"} <= effects
    assert words_to_segments(words)[0]["words"] == words
