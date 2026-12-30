from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_project_is_managed_by_uv():
    assert (ROOT / "pyproject.toml").exists()
    assert (ROOT / "uv.lock").exists()
    assert (ROOT / ".python-version").exists()
    assert not (ROOT / "requirements.txt").exists()


def test_docs_use_uv_run():
    docs = [
        ROOT / "README.md",
        ROOT / "AGENTS.md",
        ROOT / ".grok" / "rules" / "shorts-pipeline.md",
        ROOT / ".grok" / "skills" / "build-short" / "SKILL.md",
        ROOT / ".grok" / "skills" / "new-series" / "SKILL.md",
        ROOT / ".grok" / "agents" / "short-builder.md",
        ROOT / ".grok" / "rules" / "commitlint.md",
        ROOT / ".grok" / "rules" / "chef-personality.md",
        ROOT / ".grok" / "agents" / "verifier.md",
        ROOT / ".grok" / "agents" / "model-reviewer.md",
        ROOT / ".grok" / "rules" / "model-quality.md",
    ]
    for path in docs:
        text = path.read_text(encoding="utf-8")
        assert "uv run" in text or "uv sync" in text
        assert "pip install" not in text
        assert "python3 main.py" not in text
        assert "python3 -m" not in text
