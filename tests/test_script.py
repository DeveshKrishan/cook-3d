from pathlib import Path

from pipeline.recipe import load_recipe
from pipeline.script import narration_text, shot_duration_total, youtube_description, youtube_title

ROOT = Path(__file__).resolve().parent.parent


def test_narration_is_single_paragraph():
    recipe = load_recipe(ROOT / "recipes" / "day01.yaml")
    text = narration_text(recipe)
    assert "\n" not in text
    assert "garlic butter pasta" in text.lower()
    assert "thirty days" not in text.lower()
    assert "i'm chef dev" in text.lower()
    assert "you need pasta, butter, garlic, salt, and parsley." in text.lower()
    assert "cut the garlic" in text.lower()
    assert "you did it" in text.lower()
    assert "comment a or b" in text.lower()
    assert 70 <= len(text.split()) <= 170


def test_shot_durations_fit_a_short():
    recipe = load_recipe(ROOT / "recipes" / "day01.yaml")
    total = shot_duration_total(recipe)
    assert 45 <= total <= 75


def test_youtube_copy_includes_vote_and_steps():
    recipe = load_recipe(ROOT / "recipes" / "day01.yaml")
    title = youtube_title(recipe)
    description = youtube_description(recipe)
    assert title.endswith("#Shorts")
    assert "grilled cheese" in description
    assert "fried egg rice" in description
    assert "Boil a pot of water" in description
    assert "chef dev" in description
