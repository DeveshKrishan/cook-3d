from __future__ import annotations

from pathlib import Path

import yaml

from pipeline import config
from pipeline.series import load_series_config


def load_episode(path: str | Path, series_id: str | None = None) -> dict:
    episode_path = Path(path)
    if not episode_path.is_absolute():
        episode_path = config.ROOT / episode_path
    with episode_path.open("r", encoding="utf-8") as handle:
        episode = yaml.safe_load(handle) or {}
    validate_episode(episode, series_id=series_id)
    return episode


def validate_episode(episode: dict, series_id: str | None = None) -> None:
    series = load_series_config(series_id)
    schema = series.get("episode", {})
    required = tuple(schema.get("required") or ("id", "title", "narration", "shots"))
    missing = [key for key in required if key not in episode]
    if missing:
        raise ValueError(f"Episode is missing keys: {', '.join(missing)}")

    materials_key = schema.get("materials_key", "materials")
    materials = episode.get(materials_key) or []
    materials_min = int(schema.get("materials_min", 3))
    materials_max = int(schema.get("materials_max", 6))
    if not materials_min <= len(materials) <= materials_max:
        raise ValueError(f"Episode needs {materials_min} to {materials_max} {materials_key}.")
    for item in materials:
        if not item.get("name") or not item.get("amount"):
            raise ValueError(f"Each {materials_key} entry needs a name and amount.")

    steps = episode.get("steps") or []
    steps_min = int(schema.get("steps_min", 4))
    steps_max = int(schema.get("steps_max", 6))
    if not steps_min <= len(steps) <= steps_max:
        raise ValueError(f"Episode needs {steps_min} to {steps_max} steps.")
    for step in steps:
        if not step.get("id") or not step.get("action") or not step.get("cue"):
            raise ValueError("Each step needs id, action, and cue.")

    if schema.get("require_vote", True):
        vote = episode.get("vote") or {}
        if "a" not in vote or "b" not in vote:
            raise ValueError("Vote needs options a and b.")

    shots = episode.get("shots") or []
    shot_min = int(schema.get("shot_min", 4))
    if len(shots) < shot_min:
        raise ValueError(f"Episode needs at least {shot_min} shots.")
    cameras = set(series.get("cameras") or [])
    actions = set(series.get("actions") or [])
    for shot in shots:
        if not shot.get("id") or not shot.get("duration") or not shot.get("camera") or not shot.get("action"):
            raise ValueError("Each shot needs id, duration, camera, and action.")
        if cameras and shot["camera"] not in cameras:
            raise ValueError(f"Unknown camera '{shot['camera']}'. Use one of: {', '.join(sorted(cameras))}")
        if actions and shot["action"] not in actions:
            raise ValueError(f"Unknown action '{shot['action']}'. Use one of: {', '.join(sorted(actions))}")

    narration = str(episode.get("narration", "")).strip()
    word_count = len(narration.split())
    min_words = int(schema.get("narration_min_words", 70))
    max_words = int(schema.get("narration_max_words", 170))
    if word_count < min_words or word_count > max_words:
        raise ValueError(f"Narration should be {min_words}-{max_words} words for a Short, got {word_count}.")

    funny_moments = episode.get("funny_moments") or []
    narration_lower = " ".join(narration.lower().split())
    for phrase in funny_moments:
        needle = " ".join(str(phrase).lower().split())
        if needle and needle not in narration_lower:
            raise ValueError(f"Funny moment '{phrase}' is not in the narration.")
