"""Process memory sampling and stage profiling for 8 GB machines."""

from __future__ import annotations

import json
import os
import resource
import subprocess
import sys
import time
import tracemalloc
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator

from pipeline.logger import logger

# Compose + captions on 1080x1920 should stay well under this on an 8 GB Mac.
DEFAULT_BUDGET_MB = 1536


def _ru_maxrss_bytes() -> int:
    usage = int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    if sys.platform == "darwin":
        return usage
    return usage * 1024


def rss_bytes(pid: int | None = None) -> int:
    """Return current resident set size in bytes for pid (default: this process)."""
    target = pid or os.getpid()
    status_path = Path(f"/proc/{target}/status")
    if status_path.exists():
        for line in status_path.read_text(encoding="utf-8").splitlines():
            if line.startswith("VmRSS:"):
                return int(line.split()[1]) * 1024
    try:
        output = subprocess.check_output(
            ["ps", "-o", "rss=", "-p", str(target)],
            text=True,
            stderr=subprocess.DEVNULL,
        )
        return int(output.strip() or "0") * 1024
    except (subprocess.CalledProcessError, ValueError, FileNotFoundError):
        return _ru_maxrss_bytes() if target == os.getpid() else 0


def mb(num_bytes: int) -> float:
    return round(num_bytes / (1024 * 1024), 2)


@dataclass
class StageSample:
    name: str
    rss_start_mb: float
    rss_end_mb: float
    rss_peak_mb: float
    tracemalloc_peak_mb: float
    elapsed_s: float


@dataclass
class MemoryProfiler:
    enabled: bool = True
    budget_mb: float = DEFAULT_BUDGET_MB
    stages: list[StageSample] = field(default_factory=list)
    _started: bool = False

    def start(self) -> None:
        if not self.enabled or self._started:
            return
        tracemalloc.start()
        self._started = True

    def stop(self) -> None:
        if self._started:
            tracemalloc.stop()
            self._started = False

    @contextmanager
    def stage(self, name: str) -> Iterator[None]:
        if not self.enabled:
            yield
            return
        self.start()
        rss_start = rss_bytes()
        peak = rss_start
        started = time.perf_counter()
        tracemalloc.reset_peak()
        try:
            yield
        finally:
            rss_end = rss_bytes()
            peak = max(peak, rss_end, _ru_maxrss_bytes())
            _, traced_peak = tracemalloc.get_traced_memory()
            sample = StageSample(
                name=name,
                rss_start_mb=mb(rss_start),
                rss_end_mb=mb(rss_end),
                rss_peak_mb=mb(peak),
                tracemalloc_peak_mb=mb(traced_peak),
                elapsed_s=round(time.perf_counter() - started, 3),
            )
            self.stages.append(sample)
            logger.info(
                f"Memory [{name}] rss={sample.rss_end_mb:.1f} MB "
                f"peak={sample.rss_peak_mb:.1f} MB "
                f"py={sample.tracemalloc_peak_mb:.1f} MB "
                f"t={sample.elapsed_s:.2f}s"
            )

    def record_child(self, name: str, pid: int, rss: int, elapsed_s: float) -> None:
        if not self.enabled:
            return
        sample = StageSample(
            name=name,
            rss_start_mb=0.0,
            rss_end_mb=mb(rss),
            rss_peak_mb=mb(rss),
            tracemalloc_peak_mb=0.0,
            elapsed_s=round(elapsed_s, 3),
        )
        self.stages.append(sample)
        logger.info(f"Memory [{name}] child_pid={pid} rss_peak={sample.rss_peak_mb:.1f} MB t={sample.elapsed_s:.2f}s")

    def peak_rss_mb(self) -> float:
        if not self.stages:
            return mb(rss_bytes())
        return max(stage.rss_peak_mb for stage in self.stages)

    def report(self) -> dict:
        peak = self.peak_rss_mb()
        return {
            "budget_mb": self.budget_mb,
            "peak_rss_mb": peak,
            "within_budget": peak <= self.budget_mb,
            "stages": [stage.__dict__ for stage in self.stages],
        }

    def write(self, path: Path) -> dict:
        payload = self.report()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        logger.info(
            f"Wrote memory profile: {path} peak={payload['peak_rss_mb']:.1f} MB "
            f"budget={self.budget_mb:.0f} MB"
        )
        if not payload["within_budget"]:
            logger.warning(
                f"Peak RSS {payload['peak_rss_mb']:.1f} MB exceeded budget {self.budget_mb:.0f} MB"
            )
        return payload


def sample_child_peak(pid: int, interval_s: float = 0.5) -> tuple[int, float]:
    """Poll a child process until it exits. Returns (peak_rss_bytes, elapsed_s)."""
    started = time.perf_counter()
    peak = 0
    while True:
        current = rss_bytes(pid)
        peak = max(peak, current)
        try:
            os.kill(pid, 0)
        except OSError:
            break
        time.sleep(interval_s)
    return peak, time.perf_counter() - started
