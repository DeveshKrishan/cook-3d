from pathlib import Path

from pipeline.memory import MemoryProfiler, rss_bytes


def test_rss_bytes_is_positive():
    assert rss_bytes() > 0


def test_profiler_records_stage_and_writes_report(tmp_path: Path):
    profiler = MemoryProfiler(enabled=True, budget_mb=4096)
    with profiler.stage("noop"):
        _ = [0] * 1000
    report_path = tmp_path / "memory.json"
    payload = profiler.write(report_path)
    profiler.stop()

    assert report_path.exists()
    assert payload["stages"][0]["name"] == "noop"
    assert payload["peak_rss_mb"] > 0
    assert payload["within_budget"] is True
