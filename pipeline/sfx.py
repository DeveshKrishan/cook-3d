from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from pipeline.logger import logger


@dataclass
class SoundCue:
    effect: str
    start_time: float
    end_time: float
    volume: float = 0.7


def _clean_word(word: str) -> str:
    return re.sub(r"[^\w]", "", word.lower())


def detect_sound_cues(raw_text: str, words: list[dict], keyword_categories: dict[str, list[str]]) -> list[SoundCue]:
    cues: list[SoundCue] = []
    text_lower = raw_text.lower()
    for category, keywords in keyword_categories.items():
        for keyword in keywords:
            if keyword not in text_lower:
                continue
            first_word = _clean_word(keyword.split()[0])
            match = next((item for item in words if _clean_word(item["word"]) == first_word), None)
            if match is None:
                continue
            cues.append(
                SoundCue(
                    effect=category,
                    start_time=float(match["start"]),
                    end_time=float(match["end"]),
                    volume=0.65,
                )
            )
            logger.info(f"Sound cue [{category}] at t={match['start']:.2f}s: '{keyword}'")
            break
    return sorted(cues, key=lambda cue: cue.start_time)


def mix_sound_effects(audio, cues: list[SoundCue], sfx_config: dict):
    from moviepy import AudioFileClip, CompositeAudioClip, afx

    clips: list = [audio]
    for cue in cues:
        sfx_path = sfx_config.get(cue.effect)
        if not sfx_path or not Path(sfx_path).exists():
            logger.warning(f"SFX missing for '{cue.effect}'")
            continue
        clips.append(
            AudioFileClip(sfx_path).with_start(cue.start_time).with_effects([afx.MultiplyVolume(cue.volume)])
        )
    return CompositeAudioClip(clips).with_duration(audio.duration)


def build_background_music_clip(bg_config: dict, duration: float):
    from moviepy import AudioFileClip, afx, concatenate_audioclips

    if not bg_config.get("enabled", False):
        return None
    path = bg_config.get("file", "")
    if not Path(path).exists():
        logger.warning(f"Background music file not found: {path}")
        return None
    volume = float(bg_config.get("volume", 0.08))
    clip = AudioFileClip(path)
    if clip.duration < duration:
        loops = int(duration / clip.duration) + 1
        clip = concatenate_audioclips([clip] * loops)
    return clip.subclipped(0, duration).with_effects([afx.MultiplyVolume(volume)])
