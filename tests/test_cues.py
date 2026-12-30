from pathlib import Path

from pipeline.cues import ingredient_highlight_cues
from pipeline.recipe import load_recipe

ROOT = Path(__file__).resolve().parent.parent


def test_ingredient_cues_follow_listing_words_not_hook():
    recipe = load_recipe(ROOT / "recipes" / "day01.yaml")
    words = [
        {"word": "I'm", "start": 0.10, "end": 0.37},
        {"word": "chef", "start": 0.38, "end": 0.75},
        {"word": "dev.", "start": 0.77, "end": 1.22},
        {"word": "Today", "start": 1.64, "end": 2.05},
        {"word": "garlic", "start": 2.49, "end": 2.93},
        {"word": "butter", "start": 2.95, "end": 3.23},
        {"word": "pasta", "start": 3.25, "end": 3.89},
        {"word": "You", "start": 4.30, "end": 4.50},
        {"word": "need", "start": 4.51, "end": 4.71},
        {"word": "pasta", "start": 4.72, "end": 5.31},
        {"word": "butter", "start": 5.45, "end": 5.87},
        {"word": "garlic", "start": 6.17, "end": 6.67},
        {"word": "salt", "start": 6.74, "end": 7.15},
        {"word": "parsley", "start": 7.41, "end": 8.10},
        {"word": "Cut", "start": 8.52, "end": 8.80},
    ]
    cues = ingredient_highlight_cues(recipe, words, target_duration=68.4)
    assert [cue["name"] for cue in cues] == ["pasta", "butter", "garlic", "salt", "parsley"]
    assert cues[0]["start"] < cues[1]["start"] < cues[2]["start"]
    assert cues[0]["start"] >= 0.0
    assert cues[-1]["end"] <= 5.8
