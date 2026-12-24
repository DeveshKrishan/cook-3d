from pathlib import Path

from pipeline.cues import ingredient_highlight_cues
from pipeline.recipe import load_recipe

ROOT = Path(__file__).resolve().parent.parent


def test_ingredient_cues_follow_listing_words_not_hook():
    recipe = load_recipe(ROOT / "recipes" / "day01.yaml")
    words = [
        {"word": "Today", "start": 0.10, "end": 0.40},
        {"word": "garlic", "start": 1.02, "end": 1.40},
        {"word": "butter", "start": 1.50, "end": 1.80},
        {"word": "pasta", "start": 1.84, "end": 2.40},
        {"word": "You", "start": 3.45, "end": 3.66},
        {"word": "need", "start": 3.69, "end": 3.90},
        {"word": "pasta", "start": 3.93, "end": 4.46},
        {"word": "butter", "start": 4.67, "end": 5.03},
        {"word": "garlic", "start": 5.23, "end": 5.67},
        {"word": "salt", "start": 5.88, "end": 6.31},
        {"word": "parsley", "start": 6.65, "end": 7.23},
        {"word": "Cut", "start": 8.24, "end": 8.49},
    ]
    cues = ingredient_highlight_cues(recipe, words, target_duration=52.152)
    assert [cue["name"] for cue in cues] == ["pasta", "butter", "garlic", "salt", "parsley"]
    assert cues[0]["start"] < cues[1]["start"] < cues[2]["start"]
    assert cues[0]["start"] >= 0.0
    assert cues[-1]["end"] <= 8.0
