from __future__ import annotations

import json
import shutil
import subprocess
import time
from pathlib import Path

from pipeline import config
from pipeline.config import load_pipeline_config
from pipeline.logger import logger
from pipeline.memory import MemoryProfiler, rss_bytes
from pipeline.cues import ingredient_highlight_cues, probe_audio_duration
from pipeline.series import load_series_config


def find_blender(configured: str = "blender") -> str:
    candidates = [
        configured,
        shutil.which("blender") or "",
        "/Applications/Blender.app/Contents/MacOS/Blender",
        "/opt/homebrew/bin/blender",
        "/usr/local/bin/blender",
        "/opt/blender/blender",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).exists():
            return candidate
        if candidate and shutil.which(candidate):
            return candidate
    raise FileNotFoundError("Blender was not found. Install it with: brew install --cask blender")


def render_shots(
    recipe: dict,
    recipe_path: Path,
    shots_dir: Path,
    preview: bool = False,
    profiler: MemoryProfiler | None = None,
    words: list[dict] | None = None,
    audio_path: Path | None = None,
    only_shots: list[str] | None = None,
) -> Path:
    pipeline = load_pipeline_config()
    series = load_series_config()
    render_cfg = pipeline.get("render", {})
    shorts = pipeline.get("shorts", {})
    blender = find_blender(str(render_cfg.get("blender_bin", "blender")))
    shots_dir.mkdir(parents=True, exist_ok=True)

    ingredient_cues = []
    if words and audio_path and Path(audio_path).exists():
        ingredient_cues = ingredient_highlight_cues(
            recipe,
            words,
            probe_audio_duration(Path(audio_path)),
        )

    job = {
        "recipe_path": str(recipe_path),
        "output_dir": str(shots_dir),
        "width": int(shorts.get("width", 1080)),
        "height": int(shorts.get("height", 1920)),
        "fps": int(shorts.get("fps", 30)),
        "samples": int(render_cfg.get("preview_samples" if preview else "samples", 16)),
        "engine": render_cfg.get("engine", "BLENDER_EEVEE_NEXT"),
        "preview": preview,
        "resolution_percentage": int(
            render_cfg.get("preview_resolution_percentage" if preview else "resolution_percentage", 100)
        ),
        "threads": int(render_cfg.get("threads", 2)),
        "series_id": series.get("id", "cook"),
        "asset_pack": series.get("asset_pack", "kitchen"),
        "host_name": series.get("host_name", "chef dev"),
        "vote": recipe.get("vote") or {},
        "dish": recipe.get("dish") or recipe.get("subject") or "",
        "ingredient_cues": ingredient_cues,
        "shots": recipe["shots"],
        "only_shots": list(only_shots or []),
    }
    job_path = shots_dir / "render_job.json"
    job_path.write_text(json.dumps(job, indent=2), encoding="utf-8")

    script = config.ROOT / str(series.get("blender_script", "blender/build_and_render.py"))
    command = [
        blender,
        "--background",
        "--python",
        str(script),
        "--",
        str(job_path),
    ]
    logger.info("Rendering shots with Blender: " + " ".join(command))
    started = time.perf_counter()
    proc = subprocess.Popen(command, cwd=str(config.ROOT))
    peak = 0
    while True:
        peak = max(peak, rss_bytes(proc.pid))
        code = proc.poll()
        if code is not None:
            break
        time.sleep(0.5)
    if profiler is not None:
        profiler.record_child("blender", proc.pid, peak, time.perf_counter() - started)
    if code != 0:
        raise subprocess.CalledProcessError(code, command)
    missing = [shot["id"] for shot in recipe["shots"] if not (shots_dir / f"{shot['id']}.mp4").exists()]
    if missing:
        raise RuntimeError(f"Blender did not write shots: {', '.join(missing)}")
    return shots_dir
