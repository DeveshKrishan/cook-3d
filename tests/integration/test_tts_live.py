from __future__ import annotations

from pathlib import Path

import pytest

from pipeline.config import load_pipeline_config
from pipeline.tts import generate_tts

pytestmark = [pytest.mark.integration, pytest.mark.network]


@pytest.mark.skipif(
    __import__("os").getenv("COOK3D_LIVE_TTS") != "1",
    reason="Set COOK3D_LIVE_TTS=1 to hit Edge TTS",
)
def test_edge_tts_writes_audio_and_word_boundaries(tmp_path: Path):
    output = tmp_path / "line.mp3"
    tts = load_pipeline_config().get("tts", {})
    words = generate_tts(
        text="Boil salted water.",
        output_path=str(output),
        voice=tts.get("voice", "en-US-EmmaNeural"),
        rate=tts.get("rate", "-36%"),
        pitch=tts.get("pitch", "+6Hz"),
    )
    assert output.exists()
    assert output.stat().st_size > 0
    assert words
    assert words[0]["word"]
    assert words[0]["end"] > words[0]["start"]
