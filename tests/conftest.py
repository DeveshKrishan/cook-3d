from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None


def blender_available() -> bool:
    candidates = [
        shutil.which("blender"),
        "/Applications/Blender.app/Contents/MacOS/Blender",
        "/opt/homebrew/bin/blender",
        "/usr/local/bin/blender",
        "/opt/blender/blender",
    ]
    return any(candidate and Path(candidate).exists() for candidate in candidates)


def blender_running() -> bool:
    try:
        output = subprocess.check_output(["pgrep", "-if", "blender"], text=True, stderr=subprocess.DEVNULL)
    except (subprocess.CalledProcessError, FileNotFoundError):
        return False
    return bool(output.strip())


@pytest.fixture
def repo_root() -> Path:
    return ROOT


def write_color_clip(path: Path, duration: float, color: str, size: tuple[int, int] = (1080, 1920), fps: int = 30) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    width, height = size
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"color=c={color}:s={width}x{height}:d={duration}:r={fps}",
            "-pix_fmt",
            "yuv420p",
            "-an",
            str(path),
        ],
        check=True,
        capture_output=True,
    )
    return path


def write_tone(path: Path, duration: float) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency=440:duration={duration}",
            "-q:a",
            "9",
            str(path),
        ],
        check=True,
        capture_output=True,
    )
    return path


def probe_video(path: Path) -> dict:
    output = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height,r_frame_rate,codec_name",
            "-show_entries",
            "format=duration",
            "-of",
            "json",
            str(path),
        ],
        text=True,
    )
    import json

    return json.loads(output)
