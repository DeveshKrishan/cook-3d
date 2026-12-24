#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

uv sync
uv run pre-commit install
uv run pre-commit install --hook-type commit-msg

echo "Installed pre-commit and commit-msg hooks (commitlint runs on every commit)."
echo "First commitlint run downloads Node deps into ~/.cache/pre-commit."
