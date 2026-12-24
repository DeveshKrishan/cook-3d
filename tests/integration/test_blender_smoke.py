from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from pipeline.render import find_blender
from tests.conftest import blender_available, blender_running, probe_video

pytestmark = [
    pytest.mark.integration,
    pytest.mark.blender,
    pytest.mark.skipif(not blender_available(), reason="Blender is not installed"),
    pytest.mark.skipif(blender_running(), reason="Blender is already rendering"),
]

ROOT = Path(__file__).resolve().parents[2]


def test_blender_renders_one_tiny_shot(tmp_path: Path):
    shots_dir = tmp_path / "shots"
    shots_dir.mkdir()
    job = {
        "recipe_path": str(ROOT / "recipes" / "day01.yaml"),
        "output_dir": str(shots_dir),
        "width": 180,
        "height": 320,
        "fps": 12,
        "samples": 1,
        "engine": "BLENDER_EEVEE",
        "preview": True,
        "vote": {
            "a": {"id": "grilled_cheese", "label": "grilled cheese"},
            "b": {"id": "fried_egg_rice", "label": "fried egg rice"},
        },
        "dish": "garlic butter pasta",
        "shots": [
            {
                "id": "hook",
                "duration": 0.25,
                "camera": "wide_kitchen",
                "action": "idle_look",
            },
            {
                "id": "plate",
                "duration": 0.4,
                "camera": "chef_pov",
                "action": "plate_and_taste",
            },
            {
                "id": "vote",
                "duration": 0.25,
                "camera": "vote_present",
                "action": "hold_plate_vote",
            },
        ],
    }
    job_path = shots_dir / "render_job.json"
    job_path.write_text(json.dumps(job), encoding="utf-8")
    blender = find_blender()
    subprocess.run(
        [
            blender,
            "--background",
            "--python",
            str(ROOT / "blender" / "build_and_render.py"),
            "--",
            str(job_path),
        ],
        check=True,
        cwd=str(ROOT),
        capture_output=True,
    )
    for shot_id in ("hook", "plate", "vote"):
        output = shots_dir / f"{shot_id}.mp4"
        assert output.exists()
        probe = probe_video(output)
        stream = probe["streams"][0]
        assert stream["width"] == 180
        assert stream["height"] == 320
