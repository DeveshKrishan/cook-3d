from pathlib import Path

import pytest

from pipeline.recipe import load_recipe, validate_recipe

ROOT = Path(__file__).resolve().parent.parent


def test_day01_recipe_loads():
    recipe = load_recipe(ROOT / "recipes" / "day01.yaml")
    assert recipe["id"] == "day01"
    assert recipe["dish"] == "garlic butter pasta"
    assert recipe["vote"]["a"]["label"] == "grilled cheese"
    assert recipe["vote"]["b"]["label"] == "fried egg rice"
    assert len(recipe["steps"]) == 6
    assert len(recipe["shots"]) == 9
    assert any(shot["action"] == "chop_garlic" for shot in recipe["shots"])
    plate = next(shot for shot in recipe["shots"] if shot["id"] == "plate")
    assert plate["camera"] == "chef_pov"
    assert plate["action"] == "plate_and_taste"
    assert recipe["funny_moments"] == [
        "we're cooking",
        "not a scream",
        "tastes bitter",
        "cook the winner",
    ]


def test_day02_recipe_loads():
    recipe = load_recipe(ROOT / "recipes" / "day02.yaml")
    assert recipe["id"] == "day02"
    assert recipe["dish"] == "sunny-side-up egg"
    assert [item["name"] for item in recipe["ingredients"]] == ["eggs", "butter", "salt", "pepper"]
    assert any(shot["action"] == "crack_egg" for shot in recipe["shots"])
    assert any(shot["action"] == "fry_egg" for shot in recipe["shots"])
    plate = next(shot for shot in recipe["shots"] if shot["id"] == "plate")
    assert plate["camera"] == "chef_pov"
    assert plate["action"] == "plate_and_taste"


def test_recipe_rejects_short_narration():
    recipe = load_recipe(ROOT / "recipes" / "day01.yaml")
    recipe["narration"] = "Too short."
    with pytest.raises(ValueError, match="Narration"):
        validate_recipe(recipe)
