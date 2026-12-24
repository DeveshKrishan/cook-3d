"""Generate original royalty-free kitchen SFX and a quiet music bed."""

from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

from pipeline.config import ROOT

SAMPLE_RATE = 44100


def _write_wav(path: Path, samples: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    clipped = np.clip(samples, -1.0, 1.0)
    pcm = (clipped * 32767).astype(np.int16)
    with wave.open(str(path), "w") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(SAMPLE_RATE)
        handle.writeframes(pcm.tobytes())


def _envelope(n: int, attack: float = 0.01, release: float = 0.08) -> np.ndarray:
    env = np.ones(n, dtype=np.float64)
    a = min(n, int(attack * SAMPLE_RATE))
    r = min(n, int(release * SAMPLE_RATE))
    if a:
        env[:a] = np.linspace(0.0, 1.0, a)
    if r:
        env[-r:] = np.linspace(1.0, 0.0, r)
    return env


def _noise(n: int) -> np.ndarray:
    return np.random.default_rng(7).uniform(-1.0, 1.0, n)


def make_whoosh() -> np.ndarray:
    n = int(0.45 * SAMPLE_RATE)
    t = np.linspace(0, 0.45, n, endpoint=False)
    noise = _noise(n)
    sweep = np.sin(2 * np.pi * (400 + 1800 * t) * t)
    return 0.35 * noise * _envelope(n, 0.02, 0.2) + 0.15 * sweep * _envelope(n, 0.01, 0.25)


def make_chop() -> np.ndarray:
    n = int(0.18 * SAMPLE_RATE)
    t = np.linspace(0, 0.18, n, endpoint=False)
    click = np.sin(2 * np.pi * 180 * t) * np.exp(-t * 40)
    wood = _noise(n) * np.exp(-t * 28)
    return 0.55 * click + 0.25 * wood


def make_sizzle() -> np.ndarray:
    n = int(1.4 * SAMPLE_RATE)
    noise = _noise(n)
    # crude high-pass: difference emphasizes crackle
    crackle = np.diff(noise, prepend=noise[0])
    pops = np.zeros(n)
    rng = np.random.default_rng(11)
    for idx in rng.integers(0, n, 40):
        pops[idx] = rng.uniform(0.4, 0.9)
    return 0.22 * crackle * _envelope(n, 0.05, 0.2) + 0.18 * pops


def make_boil() -> np.ndarray:
    n = int(1.6 * SAMPLE_RATE)
    t = np.linspace(0, 1.6, n, endpoint=False)
    rumble = 0.12 * np.sin(2 * np.pi * 70 * t)
    bubbles = _noise(n) * 0.08
    return (rumble + bubbles) * _envelope(n, 0.08, 0.2)


def make_pour() -> np.ndarray:
    n = int(0.9 * SAMPLE_RATE)
    t = np.linspace(0, 0.9, n, endpoint=False)
    water = _noise(n) * (0.15 + 0.1 * np.sin(2 * np.pi * 6 * t))
    return water * _envelope(n, 0.04, 0.18)


def make_plate() -> np.ndarray:
    n = int(0.35 * SAMPLE_RATE)
    t = np.linspace(0, 0.35, n, endpoint=False)
    clink = np.sin(2 * np.pi * 1400 * t) * np.exp(-t * 18)
    body = np.sin(2 * np.pi * 420 * t) * np.exp(-t * 12)
    return 0.35 * clink + 0.2 * body


def make_vote() -> np.ndarray:
    n = int(0.4 * SAMPLE_RATE)
    t = np.linspace(0, 0.4, n, endpoint=False)
    a = np.sin(2 * np.pi * 523 * t) * _envelope(n, 0.01, 0.2)
    b = np.sin(2 * np.pi * 659 * t) * _envelope(n, 0.05, 0.18)
    return 0.22 * a + 0.18 * b


def make_kitchen_bed() -> np.ndarray:
    duration = 8.0
    n = int(duration * SAMPLE_RATE)
    t = np.linspace(0, duration, n, endpoint=False)
    chord = (
        0.08 * np.sin(2 * np.pi * 196 * t)
        + 0.06 * np.sin(2 * np.pi * 247 * t)
        + 0.05 * np.sin(2 * np.pi * 294 * t)
    )
    wobble = 0.7 + 0.3 * np.sin(2 * np.pi * 0.15 * t)
    return chord * wobble * _envelope(n, 0.2, 0.4)


GENERATORS = {
    "whoosh.wav": make_whoosh,
    "chop.wav": make_chop,
    "sizzle.wav": make_sizzle,
    "boil.wav": make_boil,
    "pour.wav": make_pour,
    "plate.wav": make_plate,
    "vote.wav": make_vote,
    "kitchen_bed.wav": make_kitchen_bed,
}


def generate_all(output_dir: Path | None = None, force: bool = False) -> list[Path]:
    target = output_dir or (ROOT / "assets" / "sfx")
    written: list[Path] = []
    for name, factory in GENERATORS.items():
        path = target / name
        if path.exists() and not force:
            written.append(path)
            continue
        _write_wav(path, factory())
        written.append(path)
    return written


if __name__ == "__main__":
    for path in generate_all():
        print(path)
