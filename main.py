from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from dotenv import load_dotenv

from pipeline import config
from pipeline.config import load_pipeline_config
from pipeline.edit import compose_short
from pipeline.episode import load_episode
from pipeline.generate_sfx import generate_all
from pipeline.logger import logger
from pipeline.memory import MemoryProfiler
from pipeline.publish import upload_video
from pipeline.render import render_shots
from pipeline.scaffold import scaffold_series
from pipeline.script import narration_text
from pipeline.series import default_episode_path, load_series_config
from pipeline.tts import generate_tts, load_cached_narration, tts_fingerprint, write_tts_meta


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Render a 3D how-to Short from a series pack.")
    parser.add_argument("--recipe", help="Episode YAML. Kept for cooking episodes.")
    parser.add_argument("--episode", help="Episode YAML. Defaults to the active series episode.")
    parser.add_argument("--series", help="Series pack id under series/. Defaults to configs/pipeline.yaml.")
    parser.add_argument("--init-series", help="Create a new series pack from series/_template.")
    parser.add_argument("--topic", help="Topic label used with --init-series.")
    parser.add_argument("--preview", action="store_true", help="Use fewer Eevee samples.")
    parser.add_argument("--skip-render", action="store_true", help="Reuse existing shot mp4s.")
    parser.add_argument("--upload", action="store_true", help="Upload after a successful local render.")
    parser.add_argument(
        "--profile-memory",
        action="store_true",
        help="Record per-stage RSS and write output/<id>/memory.json.",
    )
    return parser.parse_args()


def main() -> None:
    load_dotenv(override=True)
    os.chdir(config.ROOT)
    args = parse_args()

    if args.init_series:
        target = scaffold_series(args.init_series, topic=args.topic)
        logger.info(f"Created series pack: {target}")
        logger.info("Edit series.yaml, sfx.yaml, youtube.yaml, and episodes/day01.yaml, then set series.active.")
        return

    if args.series:
        os.environ["COOK3D_SERIES"] = args.series

    series = load_series_config(args.series)
    episode_arg = args.episode or args.recipe
    episode_path = (config.ROOT / episode_arg).resolve() if episode_arg else default_episode_path(args.series)
    episode = load_episode(episode_path, series_id=args.series)
    episode_dir = config.ROOT / "output" / episode["id"]
    shots_dir = episode_dir / "shots"
    audio_path = config.ROOT / "assets" / "audio" / f"{episode['id']}.mp3"
    words_path = episode_dir / "words.json"
    final_path = episode_dir / f"{episode['id']}.mp4"
    memory_path = episode_dir / "memory.json"

    pipeline = load_pipeline_config()
    memory_cfg = pipeline.get("memory", {})
    profiler = MemoryProfiler(
        enabled=args.profile_memory,
        budget_mb=float(memory_cfg.get("budget_mb", 1536)),
    )

    logger.info(f"Series {series['id']} / host {series.get('host_name', 'chef dev')}")
    with profiler.stage("sfx"):
        generate_all(force=True)
    tts_cfg = pipeline.get("tts", {})
    text = narration_text(episode)
    voice = tts_cfg.get("voice", "en-US-EmmaNeural")
    rate = tts_cfg.get("rate", "-12%")
    pitch = tts_cfg.get("pitch", "+6Hz")
    episode_dir.mkdir(parents=True, exist_ok=True)
    meta_path = episode_dir / "tts_meta.json"
    fingerprint = tts_fingerprint(text, voice, rate, pitch)
    with profiler.stage("tts"):
        words = load_cached_narration(audio_path, words_path, meta_path, fingerprint)
        if words is None:
            words = generate_tts(
                text=text,
                output_path=str(audio_path),
                voice=voice,
                rate=rate,
                pitch=pitch,
            )
            words_path.write_text(json.dumps(words, indent=2), encoding="utf-8")
            write_tts_meta(meta_path, fingerprint)
        else:
            logger.info(f"Reusing narration → {audio_path.name}")
    logger.info(f"Narration words: {len(words)}")

    if not args.skip_render:
        with profiler.stage("render"):
            render_shots(
                episode,
                episode_path,
                shots_dir,
                preview=args.preview,
                profiler=profiler,
                words=words,
                audio_path=audio_path,
            )

    with profiler.stage("compose"):
        compose_short(episode, audio_path, words, shots_dir, final_path)

    if args.profile_memory:
        profiler.write(memory_path)
        profiler.stop()

    if args.upload:
        upload_video(episode, str(final_path))
    else:
        logger.info("Local render complete. Upload stays off unless --upload is passed and enabled in config.")


if __name__ == "__main__":
    main()
