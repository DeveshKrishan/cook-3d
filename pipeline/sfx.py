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


def _phrase_tokens(text: str) -> list[str]:
    return [token for token in (_clean_word(part) for part in str(text).split()) if token]


def detect_funny_booms(
    phrases: list[str],
    words: list[dict],
    volume: float = 0.88,
    min_gap: float = 1.2,
) -> list[SoundCue]:
    """Place a boom on the punch word of each funny phrase. Repeats are allowed."""
    cleaned = [(_clean_word(item.get("word", "")), item) for item in words]
    cues: list[SoundCue] = []
    last_start = -999.0
    for phrase in phrases:
        needle = _phrase_tokens(phrase)
        if not needle:
            continue
        found = None
        for index in range(len(cleaned) - len(needle) + 1):
            window = [cleaned[index + offset][0] for offset in range(len(needle))]
            if window == needle:
                found = cleaned[index + len(needle) - 1][1]
                break
        if found is None:
            logger.warning(f"Funny boom phrase not found in word timings: '{phrase}'")
            continue
        start = float(found["start"])
        if start - last_start < min_gap:
            continue
        cues.append(SoundCue("boom", start, float(found["end"]), volume))
        last_start = start
        logger.info(f"Sound cue [boom] at t={start:.2f}s: '{phrase}'")
    return cues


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


def shot_windows(recipe: dict, duration: float) -> list[tuple[dict, float, float]]:
    shots = list(recipe.get("shots") or [])
    raw_total = sum(float(shot.get("duration") or 0) for shot in shots)
    scale = float(duration) / raw_total if raw_total > 0 else 1.0
    windows: list[tuple[dict, float, float]] = []
    cursor = 0.0
    for shot in shots:
        length = float(shot.get("duration") or 0) * scale
        windows.append((shot, cursor, cursor + length))
        cursor += length
    return windows


def detect_shot_cook_cues(recipe: dict, duration: float) -> list[SoundCue]:
    """Lay cooking, sizzle, boil, and bubble beds across the matching cook shots."""
    cues: list[SoundCue] = []
    for shot, start, end in shot_windows(recipe, duration):
        action = str(shot.get("action") or "")
        length = max(0.2, end - start)
        if action == "chop_garlic":
            hits = 4
            for index in range(hits):
                hit_at = start + (index + 0.35) * (length / hits)
                cues.append(SoundCue("chop", hit_at, min(end, hit_at + 0.18), 0.62))
                logger.info(f"Sound cue [chop] at t={hit_at:.2f}s: '{shot.get('id', action)}'")
        elif action == "boil_pasta":
            cues.append(SoundCue("boil", start, end, 0.48))
            cues.append(SoundCue("bubble", start + 0.15, end, 0.52))
            logger.info(f"Sound cue [boil] at t={start:.2f}s: '{shot.get('id', action)}'")
            logger.info(f"Sound cue [bubble] at t={start + 0.15:.2f}s: '{shot.get('id', action)}'")
        elif action in {"melt_butter", "cook_garlic", "toss_pasta", "crack_egg", "fry_egg"}:
            cues.append(SoundCue("sizzle", start, end, 0.56))
            cues.append(SoundCue("cook", start, end, 0.26))
            logger.info(f"Sound cue [sizzle] at t={start:.2f}s: '{shot.get('id', action)}'")
            logger.info(f"Sound cue [cook] at t={start:.2f}s: '{shot.get('id', action)}'")
        elif action == "plate_and_taste":
            scoop = start + length * 0.32
            clink = start + length * 0.18
            wipe = start + length * 0.78
            cues.append(SoundCue("plate", clink, min(end, clink + 0.28), 0.42))
            cues.append(SoundCue("fork", scoop, min(end, scoop + 0.26), 0.48))
            cues.append(SoundCue("napkin", wipe, min(end, wipe + 0.30), 0.40))
            logger.info(f"Sound cue [fork] at t={scoop:.2f}s: '{shot.get('id', action)}'")
            logger.info(f"Sound cue [napkin] at t={wipe:.2f}s: '{shot.get('id', action)}'")
    return cues


def mix_sound_effects(audio, cues: list[SoundCue], sfx_config: dict):
    from moviepy import AudioFileClip, CompositeAudioClip, afx, concatenate_audioclips

    clips: list = [audio]
    for cue in cues:
        sfx_path = sfx_config.get(cue.effect)
        if not sfx_path or not Path(sfx_path).exists():
            logger.warning(f"SFX missing for '{cue.effect}'")
            continue
        clip = AudioFileClip(sfx_path)
        needed = max(0.05, float(cue.end_time) - float(cue.start_time))
        if needed > clip.duration + 0.05:
            loops = int(needed / clip.duration) + 1
            clip = concatenate_audioclips([clip] * loops)
        if clip.duration > needed:
            clip = clip.subclipped(0, needed)
        clips.append(
            clip.with_start(cue.start_time).with_effects([afx.MultiplyVolume(cue.volume)])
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
