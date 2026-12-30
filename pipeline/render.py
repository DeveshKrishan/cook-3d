from __future__ import annotations

import hashlib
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


HASH_FILE = "shot_hashes.json"


def _canonical(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def file_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def shot_fingerprint(job: dict, shot: dict, script_digest: str) -> str:
    payload = {
        "script": script_digest,
        "width": job.get("width"),
        "height": job.get("height"),
        "fps": job.get("fps"),
        "samples": job.get("samples"),
        "engine": job.get("engine"),
        "preview": job.get("preview"),
        "resolution_percentage": job.get("resolution_percentage"),
        "asset_pack": job.get("asset_pack"),
        "host_name": job.get("host_name"),
        "vote": job.get("vote") or {},
        "dish": job.get("dish") or "",
        "ingredients": job.get("ingredients") or [],
        "ingredient_cues": job.get("ingredient_cues") or [],
        "words": job.get("words") or [],
        "audio_duration": job.get("audio_duration"),
        "shot_timing": [
            {"id": item.get("id"), "duration": item.get("duration")}
            for item in job.get("shots") or []
        ],
        "shot": shot,
    }
    return hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()


def load_shot_hashes(shots_dir: Path) -> dict[str, str]:
    path = shots_dir / HASH_FILE
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    if not isinstance(data, dict):
        return {}
    return {str(key): str(value) for key, value in data.items()}


def plan_shot_renders(job: dict, shots_dir: Path, script_digest: str) -> tuple[list[str], dict[str, str]]:
    previous = load_shot_hashes(shots_dir)
    hashes = {}
    skip = []
    for shot in job.get("shots") or []:
        shot_id = str(shot["id"])
        digest = shot_fingerprint(job, shot, script_digest)
        hashes[shot_id] = digest
        shot_path = shots_dir / f"{shot_id}.mp4"
        if shot_path.exists() and previous.get(shot_id) == digest:
            skip.append(shot_id)
    return skip, hashes


def find_blender(configured: str = "blender") -> str:
    candidates = [
        configured,
        shutil.which("blender") or "",
        "/Applications/Blender.app/Contents/MacOS/Blender",
        "/opt/homebrew/bin/blender",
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
) -> Path:
    pipeline = load_pipeline_config()
    series = load_series_config()
    render_cfg = pipeline.get("render", {})
    shorts = pipeline.get("shorts", {})
    shots_dir.mkdir(parents=True, exist_ok=True)

    ingredient_cues = []
    audio_duration = None
    if words and audio_path and Path(audio_path).exists():
        audio_duration = probe_audio_duration(Path(audio_path))
        ingredient_cues = ingredient_highlight_cues(
            recipe,
            words,
            audio_duration,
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
        "series_id": series.get("id", "cook"),
        "asset_pack": series.get("asset_pack", "kitchen"),
        "host_name": series.get("host_name", "chef dev"),
        "vote": recipe.get("vote") or {},
        "dish": recipe.get("dish") or recipe.get("subject") or "",
        "ingredients": recipe.get("ingredients") or recipe.get("materials") or [],
        "ingredient_cues": ingredient_cues,
        "words": words or [],
        "audio_duration": audio_duration,
        "shots": recipe["shots"],
    }
    script = config.ROOT / str(series.get("blender_script", "blender/build_and_render.py"))
    skip_shots, shot_hashes = plan_shot_renders(job, shots_dir, file_digest(script))
    job["skip_shots"] = skip_shots
    job_path = shots_dir / "render_job.json"
    job_path.write_text(json.dumps(job, indent=2), encoding="utf-8")

    if skip_shots and len(skip_shots) == len(recipe["shots"]):
        logger.info("Reusing unchanged shots: " + ", ".join(skip_shots))
        (shots_dir / HASH_FILE).write_text(json.dumps(shot_hashes, indent=2), encoding="utf-8")
        return shots_dir

    if skip_shots:
        logger.info("Reusing unchanged shots: " + ", ".join(skip_shots))
    render_ids = [shot["id"] for shot in recipe["shots"] if shot["id"] not in skip_shots]
    logger.info("Rendering changed shots: " + ", ".join(render_ids))

    blender = find_blender(str(render_cfg.get("blender_bin", "blender")))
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
    (shots_dir / HASH_FILE).write_text(json.dumps(shot_hashes, indent=2), encoding="utf-8")
    return shots_dir
