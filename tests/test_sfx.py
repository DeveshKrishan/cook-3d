from pathlib import Path

from pipeline.generate_sfx import generate_all
from pipeline.recipe import load_recipe
from pipeline.sfx import detect_funny_booms, detect_shot_cook_cues

ROOT = Path(__file__).resolve().parent.parent


def test_generate_all_skips_existing_files(tmp_path: Path):
    first = generate_all(tmp_path, force=True)
    stamps = {path.name: path.stat().st_mtime_ns for path in first}
    second = generate_all(tmp_path, force=False)
    assert [path.name for path in second] == [path.name for path in first]
    assert "boom.wav" in stamps
    assert "bubble.wav" in stamps
    assert "cook.wav" in stamps
    assert "fork.wav" in stamps
    assert "napkin.wav" in stamps
    for path in second:
        assert path.stat().st_mtime_ns == stamps[path.name]


def test_shot_cook_cues_cover_day01_cook_shots():
    recipe = load_recipe(ROOT / "recipes" / "day01.yaml")
    cues = detect_shot_cook_cues(recipe, 68.4)
    effects = [cue.effect for cue in cues]
    assert effects.count("chop") >= 4
    assert "boil" in effects
    assert "bubble" in effects
    assert effects.count("sizzle") >= 3
    assert effects.count("cook") >= 3
    assert "fork" in effects
    assert "napkin" in effects
    assert "plate" in effects
    boil = next(cue for cue in cues if cue.effect == "boil")
    bubble = next(cue for cue in cues if cue.effect == "bubble")
    assert boil.end_time - boil.start_time > 4
    assert bubble.end_time - bubble.start_time > 4


def test_funny_booms_hit_each_day01_punchline():
    recipe = load_recipe(ROOT / "recipes" / "day01.yaml")
    words = [
        {"word": word, "start": index * 0.3, "end": index * 0.3 + 0.25}
        for index, word in enumerate(recipe["narration"].split())
    ]
    cues = detect_funny_booms(recipe["funny_moments"], words)
    assert [cue.effect for cue in cues] == ["boom"] * len(recipe["funny_moments"])
    assert len(cues) == 4
    starts = [cue.start_time for cue in cues]
    assert starts == sorted(starts)
    punch_words = {"cooking", "scream", "bitter", "winner"}
    hit_words = {
        words[int(round(cue.start_time / 0.3))]["word"].strip(".,!?").lower()
        for cue in cues
    }
    assert punch_words <= hit_words
