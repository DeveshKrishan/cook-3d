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
    duration = 4.8
    n = int(duration * SAMPLE_RATE)
    t = np.linspace(0, duration, n, endpoint=False)
    noise = _noise(n)
    crackle = np.diff(noise, prepend=noise[0])
    hiss = 0.55 * crackle + 0.18 * noise
    pops = np.zeros(n)
    rng = np.random.default_rng(11)
    for idx in rng.integers(0, n, 180):
        width = int(rng.integers(18, 70))
        end = min(n, idx + width)
        pops[idx:end] += rng.uniform(0.25, 0.85) * np.linspace(1.0, 0.0, end - idx)
    flutter = 0.72 + 0.28 * np.sin(2 * np.pi * 7.5 * t)
    return (0.20 * hiss * flutter + 0.16 * pops) * _envelope(n, 0.08, 0.18)


def make_boil() -> np.ndarray:
    duration = 5.2
    n = int(duration * SAMPLE_RATE)
    t = np.linspace(0, duration, n, endpoint=False)
    rumble = 0.10 * np.sin(2 * np.pi * 62 * t) + 0.06 * np.sin(2 * np.pi * 94 * t)
    water = _noise(n) * (0.05 + 0.03 * np.sin(2 * np.pi * 3.2 * t))
    return (rumble + water) * _envelope(n, 0.12, 0.22)


def make_bubble() -> np.ndarray:
    duration = 5.0
    n = int(duration * SAMPLE_RATE)
    bubbles = np.zeros(n)
    rng = np.random.default_rng(19)
    for start in rng.integers(0, n - 800, 70):
        length = int(rng.integers(280, 900))
        tt = np.linspace(0, length / SAMPLE_RATE, length, endpoint=False)
        freq = rng.uniform(280, 720) * np.exp(-tt * rng.uniform(4.0, 9.0))
        phase = 2 * np.pi * np.cumsum(freq) / SAMPLE_RATE
        blip = np.sin(phase) * np.exp(-tt * rng.uniform(8.0, 16.0))
        bubbles[start : start + length] += 0.22 * blip
    bed = 0.04 * _noise(n)
    return (bubbles + bed) * _envelope(n, 0.08, 0.16)


def make_cook() -> np.ndarray:
    duration = 4.4
    n = int(duration * SAMPLE_RATE)
    t = np.linspace(0, duration, n, endpoint=False)
    pan = 0.05 * np.sin(2 * np.pi * 180 * t) * (0.6 + 0.4 * np.sin(2 * np.pi * 2.4 * t))
    steam = 0.07 * np.diff(_noise(n), prepend=0.0)
    return (pan + steam) * _envelope(n, 0.1, 0.2)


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


def make_fork() -> np.ndarray:
    n = int(0.28 * SAMPLE_RATE)
    t = np.linspace(0, 0.28, n, endpoint=False)
    scrape = _noise(n) * np.exp(-t * 14) * (0.35 + 0.65 * np.sin(2 * np.pi * 38 * t) ** 2)
    metal = np.sin(2 * np.pi * 2100 * t) * np.exp(-t * 22)
    return 0.16 * scrape + 0.10 * metal


def make_napkin() -> np.ndarray:
    n = int(0.32 * SAMPLE_RATE)
    t = np.linspace(0, 0.32, n, endpoint=False)
    rustle = _noise(n) * (0.4 + 0.6 * np.sin(2 * np.pi * 9 * t) ** 2)
    return 0.14 * rustle * _envelope(n, 0.02, 0.12)


def make_vote() -> np.ndarray:
    n = int(0.4 * SAMPLE_RATE)
    t = np.linspace(0, 0.4, n, endpoint=False)
    a = np.sin(2 * np.pi * 523 * t) * _envelope(n, 0.01, 0.2)
    b = np.sin(2 * np.pi * 659 * t) * _envelope(n, 0.05, 0.18)
    return 0.22 * a + 0.18 * b


def make_boom() -> np.ndarray:
    """Original low boom hit for funny moments. Not a copied meme sample."""
    duration = 0.62
    n = int(duration * SAMPLE_RATE)
    t = np.linspace(0, duration, n, endpoint=False)
    freq = 78 * np.exp(-t * 3.4) + 32
    phase = 2 * np.pi * np.cumsum(freq) / SAMPLE_RATE
    body = np.sin(phase) * np.exp(-t * 4.6)
    sub = np.sin(2 * np.pi * 36 * t) * np.exp(-t * 5.2)
    click = _noise(n) * np.exp(-t * 55)
    hit = 0.62 * body + 0.32 * sub + 0.12 * click
    return hit * _envelope(n, 0.002, 0.12)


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
    "bubble.wav": make_bubble,
    "cook.wav": make_cook,
    "pour.wav": make_pour,
    "plate.wav": make_plate,
    "fork.wav": make_fork,
    "napkin.wav": make_napkin,
    "vote.wav": make_vote,
    "boom.wav": make_boom,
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
