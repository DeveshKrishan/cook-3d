from __future__ import annotations

import os
from pathlib import Path

import yaml

from pipeline import config
from pipeline.config import load_pipeline_config

TEMPLATE_ID = "_template"


def _load(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def series_root() -> Path:
    return config.ROOT / "series"


def active_series_id(series_id: str | None = None) -> str:
    if series_id:
        return series_id
    env_series = os.getenv("COOK3D_SERIES")
    if env_series:
        return env_series
    pipeline = load_pipeline_config()
    return str(pipeline.get("series", {}).get("active") or pipeline.get("series", {}).get("id") or "cook")


def series_dir(series_id: str | None = None) -> Path:
    return series_root() / active_series_id(series_id)


def load_series_config(series_id: str | None = None) -> dict:
    chosen = active_series_id(series_id)
    path = series_root() / chosen / "series.yaml"
    if path.exists():
        series = _load(path)
        series.setdefault("id", chosen)
        series.setdefault("host_name", "chef dev")
        series.setdefault("asset_pack", "kitchen")
        series.setdefault("blender_script", "blender/build_and_render.py")
        series.setdefault("episodes_dir", "recipes")
        series.setdefault("default_episode", "day01.yaml")
        return series

    pipeline = load_pipeline_config()
    legacy = pipeline.get("series", {})
    return {
        "id": chosen,
        "name": legacy.get("name", "30 Days to Cook"),
        "topic": "cooking",
        "host_name": legacy.get("cook_name", "chef dev"),
        "asset_pack": "kitchen",
        "blender_script": "blender/build_and_render.py",
        "episodes_dir": "recipes",
        "default_episode": "day01.yaml",
        "episode": {
            "required": [
                "id",
                "day",
                "title",
                "dish",
                "ingredients",
                "steps",
                "vote",
                "narration",
                "shots",
            ],
            "subject_key": "dish",
            "materials_key": "ingredients",
            "materials_min": 3,
            "materials_max": 6,
            "steps_min": 4,
            "steps_max": 6,
            "require_vote": True,
            "narration_min_words": 70,
            "narration_max_words": 170,
            "shot_min": 4,
        },
        "copy": {
            "materials_heading": "Ingredients",
            "verb": "cooks",
            "hashtags": "#Shorts #cooking #recipe #3danimation #30daystocook",
        },
    }


def series_file(name: str, series_id: str | None = None) -> Path | None:
    path = series_dir(series_id) / name
    return path if path.exists() else None


def default_episode_path(series_id: str | None = None) -> Path:
    series = load_series_config(series_id)
    return config.ROOT / series["episodes_dir"] / series["default_episode"]
