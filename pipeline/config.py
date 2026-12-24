from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
PIPELINE_CONFIG_PATH = ROOT / "configs" / "pipeline.yaml"
SFX_CONFIG_PATH = ROOT / "configs" / "sfx.yaml"
YOUTUBE_CONFIG_PATH = ROOT / "configs" / "youtube.yaml"


def _load(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def load_pipeline_config() -> dict:
    return _load(PIPELINE_CONFIG_PATH)


def _series_or_fallback(filename: str, fallback: Path) -> dict:
    from pipeline.series import series_file

    path = series_file(filename)
    return _load(path) if path is not None else _load(fallback)


def load_sfx_config() -> dict:
    return _series_or_fallback("sfx.yaml", SFX_CONFIG_PATH)


def load_youtube_config() -> dict:
    return _series_or_fallback("youtube.yaml", YOUTUBE_CONFIG_PATH)
