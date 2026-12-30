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
from pipeline.cues import fitted_shot_windows
from pipeline.highlighted_subtitles import (
    KEYWORD_GREEN,
    KEYWORD_YELLOW,
    TEXT_COLOR,
    VOTE_A_COLOR,
    VOTE_B_COLOR,
    caption_word_color,
    create_highlighted_subtitles_clip,
)
from pipeline.logger import logger
from pipeline.sfx import (
    build_background_music_clip,
    detect_funny_booms,
    detect_shot_cook_cues,
    detect_sound_cues,
    mix_sound_effects,
)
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


def _title_word_color(word: str, recipe: dict | None) -> str:
    color = caption_word_color({"raw": word, "word": word}, recipe)
    if color != TEXT_COLOR:
        return color
    token = word.strip(".,;:\"'`!?:").lower()
    if token in {"day", "days"} or any(ch.isdigit() for ch in word):
        return KEYWORD_YELLOW
    dish = str((recipe or {}).get("dish") or (recipe or {}).get("subject") or "")
    if token and token in {part.lower().strip(".,;:\"'`!?:") for part in dish.split()}:
        return KEYWORD_GREEN
    return TEXT_COLOR


def create_title_clip(title: str, width: int, duration: float, recipe: dict | None = None):
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont

    canvas_h = 260
    image = Image.new("RGBA", (width, canvas_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    try:
        font = ImageFont.truetype("assets/fonts/Poppins-Medium.ttf", 68)
    except OSError:
        font = ImageFont.load_default()
    text = title.replace(" #Shorts", "").strip()
    words = text.split()
    gap = draw.textlength(" ", font=font)
    widths = [draw.textlength(word, font=font) for word in words]
    text_w = sum(widths) + gap * max(0, len(words) - 1)
    if text_w > width - 120:
        try:
            font = ImageFont.truetype("assets/fonts/Poppins-Medium.ttf", 54)
        except OSError:
            font = ImageFont.load_default()
        gap = draw.textlength(" ", font=font)
        widths = [draw.textlength(word, font=font) for word in words]
        text_w = sum(widths) + gap * max(0, len(words) - 1)
    x = max(40, (width - text_w) // 2)
    y = 70
    for word, word_w in zip(words, widths):
        draw.text(
            (x, y),
            word,
            font=font,
            fill=_title_word_color(word, recipe),
            stroke_width=8,
            stroke_fill="black",
        )
        x += word_w + gap
    array = np.array(image)
    rgb = array[:, :, :3]
    alpha = array[:, :, 3].astype(float) / 255.0
    clip = ImageClip(rgb).with_duration(duration)
    mask = ImageClip(alpha, is_mask=True).with_duration(duration)
    return clip.with_mask(mask)


def _rgba_clip(image, duration: float):
    import numpy as np

    array = np.array(image)
    rgb = array[:, :, :3]
    alpha = array[:, :, 3].astype(float) / 255.0
    clip = ImageClip(rgb).with_duration(duration)
    mask = ImageClip(alpha, is_mask=True).with_duration(duration)
    return clip.with_mask(mask)


def create_day_badge_clip(day: int, total_days: int, duration: float):
    from PIL import Image, ImageDraw, ImageFont

    canvas_w, canvas_h = 280, 92
    image = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    try:
        font = ImageFont.truetype("assets/fonts/Montserrat-ExtraBold.ttf", 36)
    except OSError:
        font = ImageFont.load_default()
    label = f"Day {int(day)}/{int(total_days)}"
    draw.rounded_rectangle((8, 12, canvas_w - 8, canvas_h - 12), radius=18, fill=(18, 16, 14, 210))
    bbox = draw.textbbox((0, 0), label, font=font, stroke_width=4)
    text_w = bbox[2] - bbox[0]
    text_h = bbox[3] - bbox[1]
    draw.text(
        ((canvas_w - text_w) / 2, (canvas_h - text_h) / 2 - 4),
        label,
        font=font,
        fill=(255, 244, 214, 255),
        stroke_width=4,
        stroke_fill="black",
    )
    return _rgba_clip(image, duration)


def create_vote_cards_clip(recipe: dict, duration: float, width: int):
    from PIL import Image, ImageDraw, ImageFont

    canvas_h = 150
    image = Image.new("RGBA", (width, canvas_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    try:
        font = ImageFont.truetype("assets/fonts/Montserrat-ExtraBold.ttf", 40)
    except OSError:
        font = ImageFont.load_default()
    vote = recipe.get("vote") or {}
    cards = (
        ("A", str((vote.get("a") or {}).get("label") or "A"), VOTE_A_COLOR, 48),
        ("B", str((vote.get("b") or {}).get("label") or "B"), VOTE_B_COLOR, width // 2 + 24),
    )
    card_w = width // 2 - 72
    for letter, label, color, x in cards:
        draw.rounded_rectangle((x, 18, x + card_w, canvas_h - 18), radius=22, fill=(16, 14, 12, 220))
        draw.text((x + 22, 46), letter, font=font, fill=color, stroke_width=5, stroke_fill="black")
        draw.text((x + 78, 48), label, font=font, fill="white", stroke_width=5, stroke_fill="black")
    return _rgba_clip(image, duration)


def _vote_window(recipe: dict, duration: float) -> tuple[float, float] | None:
    windows = fitted_shot_windows(recipe.get("shots") or [], duration)
    vote = next((shot for shot in windows if shot.get("id") == "vote" or shot.get("action") in {"hold_plate_vote", "vote_hold"}), None)
    if vote is None:
        return None
    start = float(vote["start"])
    return start, start + float(vote["fitted_duration"])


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
        cues = [cue for cue in cues if cue.effect not in {"boil", "sizzle", "chop"}]
        cues.extend(detect_shot_cook_cues(recipe, duration))
        boom_cfg = sfx_cfg.get("funny_boom", {})
        funny_moments = recipe.get("funny_moments") or boom_cfg.get("phrases") or []
        if boom_cfg.get("enabled", True) and funny_moments:
            cues.extend(
                detect_funny_booms(
                    list(funny_moments),
                    words,
                    volume=float(boom_cfg.get("volume", 0.88)),
                    min_gap=float(boom_cfg.get("min_gap", 1.2)),
                )
            )
            cues = sorted(cues, key=lambda cue: cue.start_time)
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
        recipe=recipe,
    )
    pos = _subtitle_position(
        video,
        subtitle_h,
        shorts.get("subtitle_position", "lower_third"),
        int(shorts.get("subtitle_bottom_margin", 320)),
    )
    title_duration = min(3.4, max(1.6, duration * 0.08 if duration > 8 else duration * 0.7))
    title = create_title_clip(str(recipe.get("title", "")), width, title_duration, recipe=recipe)
    title = title.with_position(("center", 96)).with_effects([vfx.FadeOut(0.35)])
    total_days = int(config.get("series", {}).get("total_days", 30))
    badge = create_day_badge_clip(int(recipe.get("day") or 1), total_days, duration).with_position((36, 36))
    layers = [video.with_audio(audio), title, badge, subtitles.with_position(pos)]
    vote_window = _vote_window(recipe, duration)
    vote_cards = None
    if vote_window is not None:
        vote_start, vote_end = vote_window
        vote_cards = (
            create_vote_cards_clip(recipe, max(0.2, vote_end - vote_start), width)
            .with_start(vote_start)
            .with_position(("center", height - 700))
        )
        layers.append(vote_cards)
    final = CompositeVideoClip(layers)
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
        for clip in (narration, video, audio, subtitles, title, badge, vote_cards, final, *source_clips):
            close = getattr(clip, "close", None)
            if callable(close):
                try:
                    close()
                except Exception:
                    pass
    return output_path
