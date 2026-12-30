from __future__ import annotations

import json
from pathlib import Path

from pipeline.render import plan_shot_renders, render_shots, shot_fingerprint
from pipeline.tts import load_cached_narration, tts_fingerprint, write_tts_meta


def _job(**overrides) -> dict:
    job = {
        "width": 1080,
        "height": 1920,
        "fps": 30,
        "samples": 8,
        "engine": "BLENDER_EEVEE",
        "preview": True,
        "resolution_percentage": 100,
        "asset_pack": "kitchen",
        "host_name": "chef dev",
        "vote": {"a": {"id": "grilled_cheese"}, "b": {"id": "fried_egg_rice"}},
        "dish": "garlic butter pasta",
        "ingredient_cues": [],
        "words": [{"word": "I'm", "start": 0.1, "end": 0.3}],
        "audio_duration": 68.4,
        "shots": [
            {"id": "hook", "duration": 4, "camera": "wide_kitchen", "action": "idle_look"},
            {"id": "vote", "duration": 7, "camera": "vote_present", "action": "hold_plate_vote"},
        ],
    }
    job.update(overrides)
    return job


def test_shot_fingerprint_changes_when_camera_changes():
    job = _job()
    first = shot_fingerprint(job, job["shots"][0], "script-a")
    changed = dict(job["shots"][0], camera="chef_close")
    second = shot_fingerprint(job, changed, "script-a")
    assert first != second


def test_plan_shot_renders_reuses_unchanged_shots(tmp_path: Path):
    job = _job()
    script = "script-a"
    hashes = {
        shot["id"]: shot_fingerprint(job, shot, script)
        for shot in job["shots"]
    }
    for shot in job["shots"]:
        (tmp_path / f"{shot['id']}.mp4").write_bytes(b"shot")
    (tmp_path / "shot_hashes.json").write_text(json.dumps(hashes), encoding="utf-8")

    skip, planned = plan_shot_renders(job, tmp_path, script)
    assert skip == ["hook", "vote"]
    assert planned == hashes

    job["shots"][1] = dict(job["shots"][1], camera="wide_kitchen")
    skip, planned = plan_shot_renders(job, tmp_path, script)
    assert skip == ["hook"]
    assert planned["vote"] != hashes["vote"]


def test_plan_shot_renders_requires_hashes_and_files(tmp_path: Path):
    job = _job()
    skip, _planned = plan_shot_renders(job, tmp_path, "script-a")
    assert skip == []

    hashes = {
        shot["id"]: shot_fingerprint(job, shot, "script-a")
        for shot in job["shots"]
    }
    (tmp_path / "hook.mp4").write_bytes(b"shot")
    (tmp_path / "shot_hashes.json").write_text(json.dumps(hashes), encoding="utf-8")
    skip, _planned = plan_shot_renders(job, tmp_path, "script-a")
    assert skip == ["hook"]

    skip, _planned = plan_shot_renders(job, tmp_path, "script-b")
    assert skip == []


def test_render_shots_skips_blender_when_nothing_changed(tmp_path: Path, monkeypatch):
    recipe = {
        "id": "day01",
        "dish": "garlic butter pasta",
        "vote": {},
        "shots": [
            {"id": "hook", "duration": 4, "camera": "wide_kitchen", "action": "idle_look"},
            {"id": "vote", "duration": 7, "camera": "vote_present", "action": "hold_plate_vote"},
        ],
    }
    shots_dir = tmp_path / "shots"
    launched = {"count": 0}

    class FakeProc:
        pid = 1

        def poll(self):
            return 0

        def fake_popen(command, cwd=None, **_kwargs):
            launched["count"] += 1
            job = json.loads(Path(command[-1]).read_text(encoding="utf-8"))
            for shot in job["shots"]:
                if shot["id"] not in job.get("skip_shots", []):
                    (shots_dir / f"{shot['id']}.mp4").write_bytes(b"shot")
            return FakeProc()

        monkeypatch.setattr("pipeline.render.find_blender", lambda configured="blender": "blender")
        monkeypatch.setattr("pipeline.render.subprocess.Popen", fake_popen)
        monkeypatch.setattr("pipeline.render.rss_bytes", lambda _pid=None: 1)
        monkeypatch.setattr("pipeline.render.time.sleep", lambda _seconds: None)

    render_shots(recipe, tmp_path / "day01.yaml", shots_dir, preview=True)
    assert launched["count"] == 1
    assert (shots_dir / "shot_hashes.json").exists()

    render_shots(recipe, tmp_path / "day01.yaml", shots_dir, preview=True)
    assert launched["count"] == 1

    recipe["shots"][1] = dict(recipe["shots"][1], camera="wide_kitchen")
    render_shots(recipe, tmp_path / "day01.yaml", shots_dir, preview=True)
    assert launched["count"] == 2
    job = json.loads((shots_dir / "render_job.json").read_text(encoding="utf-8"))
    assert job["skip_shots"] == ["hook"]


def test_cached_narration_reuses_matching_tts(tmp_path: Path):
    audio_path = tmp_path / "day01.mp3"
    words_path = tmp_path / "words.json"
    meta_path = tmp_path / "tts_meta.json"
    words = [{"word": "I'm", "start": 0.1, "end": 0.3}]
    audio_path.write_bytes(b"audio")
    words_path.write_text(json.dumps(words), encoding="utf-8")
    fingerprint = tts_fingerprint("I'm chef dev.", "en-US-EmmaNeural", "-12%", "+6Hz")
    write_tts_meta(meta_path, fingerprint)

    cached = load_cached_narration(audio_path, words_path, meta_path, fingerprint)
    assert cached == words
    changed = tts_fingerprint("I'm chef dev. Today we cook.", "en-US-EmmaNeural", "-12%", "+6Hz")
    assert load_cached_narration(audio_path, words_path, meta_path, changed) is None
