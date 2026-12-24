from pathlib import Path

from pipeline.generate_sfx import generate_all


def test_generate_all_skips_existing_files(tmp_path: Path):
    first = generate_all(tmp_path, force=True)
    stamps = {path.name: path.stat().st_mtime_ns for path in first}
    second = generate_all(tmp_path, force=False)
    assert [path.name for path in second] == [path.name for path in first]
    for path in second:
        assert path.stat().st_mtime_ns == stamps[path.name]
