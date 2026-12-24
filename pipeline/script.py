from __future__ import annotations

from pipeline.series import load_series_config


def narration_text(recipe: dict) -> str:
    return " ".join(str(recipe["narration"]).split())


def shot_duration_total(recipe: dict) -> float:
    return float(sum(float(shot["duration"]) for shot in recipe["shots"]))


def youtube_title(recipe: dict) -> str:
    title = str(recipe["title"]).strip()
    if "#Shorts" not in title:
        title = f"{title} #Shorts"
    return title[:100]


def cook_name() -> str:
    return str(load_series_config().get("host_name", "chef dev")).strip()


def youtube_description(recipe: dict) -> str:
    series = load_series_config()
    schema = series.get("episode", {})
    copy = series.get("copy", {})
    materials_key = schema.get("materials_key", "ingredients")
    subject_key = schema.get("subject_key", "dish")
    materials = recipe.get(materials_key) or []
    subject = recipe.get(subject_key) or recipe.get("title", "this project")
    heading = copy.get("materials_heading", "Materials")
    verb = copy.get("verb", "makes")
    hashtags = copy.get("hashtags", "#Shorts #howto #3danimation")
    material_lines = "\n".join(f"- {item['amount']} {item['name']}" for item in materials)
    steps = "\n".join(f"{index}. {step['action']} {step['cue']}" for index, step in enumerate(recipe["steps"], start=1))
    vote = recipe.get("vote") or {}
    name = cook_name()
    lines = [
        f"{recipe['hook']}",
        "",
        f"{name} {verb} {subject} in about {recipe.get('time_minutes', 15)} minutes.",
        "",
        f"{heading}:",
        material_lines,
        "",
        "Steps:",
        steps,
    ]
    if vote:
        lines.extend(
            [
                "",
                vote.get("prompt", "Tomorrow you pick."),
                f"A: {vote['a']['label']}",
                f"B: {vote['b']['label']}",
                "Comment A or B.",
            ]
        )
    lines.extend(["", hashtags])
    return "\n".join(lines)
