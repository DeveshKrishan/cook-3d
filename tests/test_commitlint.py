from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_commitlint_config_extends_conventional():
    config = (ROOT / "commitlint.config.cjs").read_text(encoding="utf-8")
    assert "@commitlint/config-conventional" in config


def test_pre_commit_runs_commitlint_on_commit_msg():
    config = (ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8")
    assert "commitlint" in config
    assert "commit-msg" in config
    assert "commitlint.config.cjs" in config
    assert "@commitlint/cli" in config
    assert "@commitlint/config-conventional" in config


def test_docs_require_commitlint():
    docs = [
        ROOT / "README.md",
        ROOT / "AGENTS.md",
        ROOT / ".grok" / "rules" / "commitlint.md",
    ]
    for path in docs:
        text = path.read_text(encoding="utf-8")
        assert "commitlint" in text
        assert "Conventional Commits" in text or "conventional" in text.lower()
