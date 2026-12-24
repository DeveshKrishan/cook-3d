from __future__ import annotations

import json
import shutil
from itertools import cycle
from pathlib import Path

import pytest

from pipeline.recipe import load_recipe
from tests.conftest import ffmpeg_available, probe_video, write_color_clip, write_tone

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not ffmpeg_available(), reason="ffmpeg/ffprobe required"),
]

ROOT = Path(__file__).resolve().parents[2]
COLORS = ["red", "orange", "yellow", "green", "blue", "purple", "white", "gray"]


def _isolate_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import pipeline.config as config_mod
    import pipeline.edit as edit_mod
    import pipeline.generate_sfx as sfx_mod

    for name in ("configs", "recipes", "assets", "series"):
        shutil.copytree(ROOT / name, tmp_path / name, dirs_exist_ok=True)

    monkeypatch.setattr(config_mod, "ROOT", tmp_path)
    monkeypatch.setattr(sfx_mod, "ROOT", tmp_path)
    monkeypatch.setattr(edit_mod, "ROOT", tmp_path)
    monkeypatch.setattr(config_mod, "PIPELINE_CONFIG_PATH", tmp_path / "configs" / "pipeline.yaml")
    monkeypatch.setattr(config_mod, "SFX_CONFIG_PATH", tmp_path / "configs" / "sfx.yaml")
    monkeypatch.setattr(config_mod, "YOUTUBE_CONFIG_PATH", tmp_path / "configs" / "youtube.yaml")


def test_main_skip_render_writes_short(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    recipe = load_recipe(ROOT / "recipes" / "day01.yaml")
    shots_dir = tmp_path / "output" / recipe["id"] / "shots"
    for shot, color in zip(recipe["shots"], cycle(COLORS)):
        write_color_clip(shots_dir / f"{shot['id']}.mp4", duration=0.5, color=color)

    audio_path = write_tone(tmp_path / "day01.mp3", 3.0)
    words = [
        {"word": word, "start": index * 0.12, "end": (index + 1) * 0.12}
        for index, word in enumerate(recipe["narration"].split())
    ]

    def fake_tts(**kwargs):
        Path(kwargs["output_path"]).parent.mkdir(parents=True, exist_ok=True)
        Path(kwargs["output_path"]).write_bytes(audio_path.read_bytes())
        return words

    _isolate_root(tmp_path, monkeypatch)
    monkeypatch.setattr("main.generate_tts", fake_tts)
    monkeypatch.setattr(
        "sys.argv",
        ["main.py", "--recipe", "recipes/day01.yaml", "--skip-render", "--profile-memory"],
    )
    import main

    main.main()

    final_path = tmp_path / "output" / "day01" / "day01.mp4"
    memory_path = tmp_path / "output" / "day01" / "memory.json"
    words_path = tmp_path / "output" / "day01" / "words.json"
    assert final_path.exists()
    assert memory_path.exists()
    assert words_path.exists()
    probe = probe_video(final_path)
    assert probe["streams"][0]["width"] == 1080
    assert probe["streams"][0]["height"] == 1920
    report = json.loads(memory_path.read_text(encoding="utf-8"))
    assert report["stages"]
    assert report["peak_rss_mb"] > 0
