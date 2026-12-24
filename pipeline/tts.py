"""Text-to-speech via Microsoft Edge TTS, with word-boundary timestamps."""

from __future__ import annotations

import asyncio
from pathlib import Path

import edge_tts

from pipeline.logger import logger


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
    rate: str = "-36%",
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
