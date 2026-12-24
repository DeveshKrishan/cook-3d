from __future__ import annotations

import os
from pathlib import Path

from moviepy import (
    AudioFileClip,
    CompositeAudioClip,
    CompositeVideoClip,
    ImageClip,
    VideoFileClip,
    concatenate_videoclips,
    vfx,
)

from pipeline.config import ROOT, load_pipeline_config, load_sfx_config
from pipeline.highlighted_subtitles import create_highlighted_subtitles_clip
from pipeline.logger import logger
from pipeline.sfx import build_background_music_clip, detect_sound_cues, mix_sound_effects
from pipeline.tts import words_to_segments


def _crop_to_aspect(clip: VideoFileClip, target_width: int, target_height: int) -> VideoFileClip:
    target_aspect = target_width / target_height
    src_w, src_h = clip.size
    src_aspect = src_w / src_h
    if src_aspect > target_aspect:
        crop_width = int(src_h * target_aspect)
        clip = clip.with_effects([vfx.Crop(x_center=src_w / 2, width=crop_width, height=src_h)])
    elif src_aspect < target_aspect:
        crop_height = int(src_w / target_aspect)
        clip = clip.with_effects([vfx.Crop(y_center=src_h / 2, width=src_w, height=crop_height)])
    return clip.with_effects([vfx.Resize((target_width, target_height))])


def create_title_clip(title: str, width: int, duration: float):
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont

    canvas_h = 260
    image = Image.new("RGBA", (width, canvas_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    try:
        font = ImageFont.truetype("assets/fonts/Montserrat-ExtraBold.ttf", 64)
    except OSError:
        font = ImageFont.load_default()
    text = title.replace(" #Shorts", "").strip().upper()
    bbox = draw.textbbox((0, 0), text, font=font, stroke_width=10)
    text_w = bbox[2] - bbox[0]
    if text_w > width - 120:
        try:
            font = ImageFont.truetype("assets/fonts/Montserrat-ExtraBold.ttf", 50)
        except OSError:
            font = ImageFont.load_default()
        bbox = draw.textbbox((0, 0), text, font=font, stroke_width=10)
        text_w = bbox[2] - bbox[0]
    x = max(40, (width - text_w) // 2)
    y = 70
    draw.text((x + 5, y + 7), text, font=font, fill=(0, 0, 0, 230), stroke_width=10, stroke_fill="black")
    draw.text((x, y), text, font=font, fill="white", stroke_width=10, stroke_fill="black")
    array = np.array(image)
    rgb = array[:, :, :3]
    alpha = array[:, :, 3].astype(float) / 255.0
    clip = ImageClip(rgb).with_duration(duration)
    mask = ImageClip(alpha, is_mask=True).with_duration(duration)
    return clip.with_mask(mask)


def _subtitle_position(clip, subtitle_h: int, position: str, bottom_margin: int):
    if position == "center":
        y = max(0, (clip.h - subtitle_h) // 2)
        return ("center", y)
    if position == "lower_third":
        y = max(0, clip.h - bottom_margin - subtitle_h)
        return ("center", y)
    return ("center", "center")


def _fit_clip_duration(clip: VideoFileClip, duration: float) -> VideoFileClip:
    if clip.duration <= 0:
        raise ValueError("Shot clip has zero duration.")
    if abs(clip.duration - duration) < 0.05:
        return clip.with_duration(duration)
    if clip.duration > duration:
        return clip.subclipped(0, duration)
    speed = clip.duration / duration
    return clip.with_effects([vfx.MultiplySpeed(speed)]).with_duration(duration)


def assemble_shot_track(
    recipe: dict,
    shots_dir: Path,
    width: int,
    height: int,
    fps: int,
    target_duration: float | None = None,
) -> tuple[VideoFileClip, list[VideoFileClip]]:
    raw_total = sum(float(shot["duration"]) for shot in recipe["shots"])
    scale = 1.0
    if target_duration and raw_total > 0:
        scale = float(target_duration) / raw_total
    clips = []
    for shot in recipe["shots"]:
        path = shots_dir / f"{shot['id']}.mp4"
        if not path.exists():
            raise FileNotFoundError(f"Missing rendered shot: {path}")
        clip = _crop_to_aspect(VideoFileClip(str(path)), width, height)
        clips.append(_fit_clip_duration(clip, float(shot["duration"]) * scale))
    track = concatenate_videoclips(clips, method="chain")
    return track.with_fps(fps), clips


def compose_short(
    recipe: dict,
    audio_path: Path,
    words: list[dict],
    shots_dir: Path,
    output_path: Path,
) -> Path:
    os.chdir(ROOT)
    config = load_pipeline_config()
    shorts = config.get("shorts", {})
    width = int(shorts.get("width", 1080))
    height = int(shorts.get("height", 1920))
    fps = int(shorts.get("fps", 30))
    max_duration = float(shorts.get("max_duration_seconds", 180))

    narration = AudioFileClip(str(audio_path))
    duration = min(float(narration.duration), max_duration)
    narration = narration.subclipped(0, duration)

    video, source_clips = assemble_shot_track(recipe, shots_dir, width, height, fps, target_duration=duration)
    if video.duration < duration:
        video = video.with_effects([vfx.MultiplySpeed(video.duration / duration)]).with_duration(duration)
    elif video.duration > duration:
        video = video.subclipped(0, duration)

    sfx_cfg = load_sfx_config()
    audio = narration
    if sfx_cfg.get("enabled", False):
        cues = detect_sound_cues(str(recipe["narration"]), words, sfx_cfg.get("keywords", {}))
        intro = sfx_cfg.get("intro", {})
        if intro.get("enabled") and Path(intro.get("file", "")).exists():
            from pipeline.sfx import SoundCue

            cues = [
                SoundCue("intro", 0.0, 0.0, float(intro.get("volume", 0.7))),
                *cues,
            ]
            sfx_map = {**sfx_cfg.get("sfx", {}), "intro": intro["file"]}
        else:
            sfx_map = sfx_cfg.get("sfx", {})
        audio = mix_sound_effects(audio, cues, sfx_map)
        bg = build_background_music_clip(sfx_cfg.get("background_music", {}), duration)
        if bg is not None:
            audio = CompositeAudioClip([audio, bg]).with_duration(duration)

    segments = words_to_segments(words)
    subtitles, subtitle_h = create_highlighted_subtitles_clip(
        part_segments=segments,
        part_start=0.0,
        duration=duration,
        video_width=width,
        font_size=int(shorts.get("subtitle_font_size", 72)),
        horizontal_padding=int(shorts.get("subtitle_horizontal_padding", 120)),
        max_words_per_group=int(shorts.get("subtitle_max_words_per_group", 4)),
    )
    pos = _subtitle_position(
        video,
        subtitle_h,
        shorts.get("subtitle_position", "lower_third"),
        int(shorts.get("subtitle_bottom_margin", 320)),
    )
    title_duration = min(3.4, max(1.6, duration * 0.08 if duration > 8 else duration * 0.7))
    title = create_title_clip(str(recipe.get("title", "")), width, title_duration)
    title = title.with_position(("center", 96)).with_effects([vfx.FadeOut(0.35)])
    final = CompositeVideoClip(
        [video.with_audio(audio), title, subtitles.with_position(pos)]
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        final.write_videofile(
            str(output_path),
            fps=fps,
            codec="libx264",
            audio_codec="aac",
            preset="veryfast",
            threads=2,
            logger=None,
        )
        logger.info(f"Wrote Short: {output_path}")
    finally:
        for clip in (narration, video, audio, subtitles, title, final, *source_clips):
            close = getattr(clip, "close", None)
            if callable(close):
                try:
                    close()
                except Exception:
                    pass
    return output_path
