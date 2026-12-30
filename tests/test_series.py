from pathlib import Path

from pipeline.episode import load_episode, validate_episode
from pipeline.scaffold import scaffold_series
from pipeline.series import load_series_config

ROOT = Path(__file__).resolve().parent.parent


def test_cook_series_keeps_kitchen_and_chef_dev():
    series = load_series_config("cook")
    assert series["asset_pack"] == "kitchen"
    assert series["host_name"] == "chef dev"
    assert "boil_pasta" in series["actions"]
    assert "wide_kitchen" in series["cameras"]
    assert "vote_present" in series["cameras"]
    assert "chop_garlic" in series["actions"]
    assert "crack_egg" in series["actions"]
    assert "fry_egg" in series["actions"]
    assert "chef_pov" in series["cameras"]
    assert "excited beginner" in series["bible"]["personality"]
    assert series["bible"]["voice_beats"]["hook"].startswith("I'm chef dev.")


def test_day01_still_loads_as_cook_episode():
    episode = load_episode(ROOT / "recipes" / "day01.yaml", series_id="cook")
    assert episode["dish"] == "garlic butter pasta"
    assert episode["shots"][0]["camera"] == "wide_kitchen"


def test_template_episode_validates_against_template_series(tmp_path, monkeypatch):
    import pipeline.config as config_mod

    monkeypatch.setattr(config_mod, "ROOT", ROOT)
    series = load_series_config("_template")
    episode = {
        "id": "day01",
        "day": 1,
        "title": "Day 1/30: Paper plane",
        "subject": "paper plane",
        "materials": [
            {"name": "paper", "amount": "1 sheet"},
            {"name": "tape", "amount": "1 small piece"},
            {"name": "marker", "amount": "1"},
        ],
        "steps": [
            {"id": "fold", "action": "Fold the sheet in half.", "cue": "Edges meet."},
            {"id": "wings", "action": "Fold both wings down.", "cue": "Wings match."},
            {"id": "tape", "action": "Tape the nose.", "cue": "Nose stays sharp."},
            {"id": "fly", "action": "Throw it gently.", "cue": "It glides, not dives."},
        ],
        "vote": {"a": {"label": "boat"}, "b": {"label": "hat"}},
        "narration": " ".join(["word"] * 80),
        "shots": [
            {"id": "hook", "duration": 8, "camera": "wide_kitchen", "action": "idle_look"},
            {"id": "materials", "duration": 8, "camera": "counter_close", "action": "show_materials"},
            {"id": "work", "duration": 8, "camera": "pan_close", "action": "work_close"},
            {"id": "result", "duration": 8, "camera": "plate_hero", "action": "hold_result"},
            {"id": "vote", "duration": 8, "camera": "wide_kitchen", "action": "vote_hold"},
        ],
    }
    validate_episode(episode, series_id="_template")
    assert series["asset_pack"] == "kitchen"


def test_scaffold_series_creates_reusable_pack(tmp_path, monkeypatch):
    import pipeline.config as config_mod
    import shutil

    shutil.copytree(ROOT / "series" / "_template", tmp_path / "series" / "_template")
    monkeypatch.setattr(config_mod, "ROOT", tmp_path)
    target = scaffold_series("paper-planes", topic="paper planes")
    assert (target / "series.yaml").exists()
    assert (target / "episodes" / "day01.yaml").exists()
    text = (target / "series.yaml").read_text(encoding="utf-8")
    assert "id: paper-planes" in text
    assert "asset_pack: kitchen" in text
    assert "chef dev" in text
