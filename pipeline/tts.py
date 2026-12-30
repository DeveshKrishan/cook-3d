"""Text-to-speech via Microsoft Edge TTS, with word-boundary timestamps."""

from __future__ import annotations

import asyncio
import hashlib
import json
from pathlib import Path

import edge_tts

from pipeline.logger import logger


def tts_fingerprint(text: str, voice: str, rate: str, pitch: str) -> str:
    payload = json.dumps(
        {"text": text, "voice": voice, "rate": rate, "pitch": pitch},
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def load_cached_narration(
    audio_path: Path,
    words_path: Path,
    meta_path: Path,
    fingerprint: str,
) -> list[dict] | None:
    if not (audio_path.exists() and words_path.exists() and meta_path.exists()):
        return None
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        words = json.loads(words_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None
    if not isinstance(meta, dict) or meta.get("fingerprint") != fingerprint:
        return None
    if not isinstance(words, list) or not words:
        return None
    return words


def write_tts_meta(meta_path: Path, fingerprint: str) -> None:
    meta_path.write_text(json.dumps({"fingerprint": fingerprint}, indent=2), encoding="utf-8")


async def _synthesise(text: str, audio_path: str, voice: str, rate: str, pitch: str) -> list[dict]:
    communicate = edge_tts.Communicate(
        text,
        voice=voice,
        rate=rate,
        pitch=pitch,
        boundary="WordBoundary",
    )
    words: list[dict] = []
    path = Path(audio_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("wb") as handle:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                handle.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start = float(chunk["offset"]) / 10_000_000
                duration = float(chunk["duration"]) / 10_000_000
                word = str(chunk["text"]).strip()
                if word:
                    words.append({"word": word, "start": start, "end": start + duration})

    return words


def generate_tts(
    text: str,
    output_path: str,
    voice: str = "en-US-EmmaNeural",
    rate: str = "-12%",
    pitch: str = "+6Hz",
) -> list[dict]:
    logger.info(f"Generating TTS → {Path(output_path).name}  voice={voice}  rate={rate}")
    return asyncio.run(_synthesise(text, output_path, voice, rate, pitch))


def words_to_segments(words: list[dict]) -> list[dict]:
    if not words:
        return []
    return [
        {
            "start": words[0]["start"],
            "end": words[-1]["end"],
            "text": " ".join(item["word"] for item in words),
            "words": words,
        }
    ]
