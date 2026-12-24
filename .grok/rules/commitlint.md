# Commit messages

pre-commit runs commitlint on `commit-msg` (`commitlint.config.cjs` extends conventional). Draft messages that pass it.

Format: `type: subject` or `type(scope): subject`

- **type** (lowercase): `feat`, `fix`, `docs`, `style`, `refactor`, `test`, `chore`, `ci`, `perf`, `build`, `revert`
- **subject**: lowercase, imperative, no trailing period, header ≤ 100 chars
- One `-m` for the header. Add a body only if needed, after a blank line

Examples:

- `feat: add day 1 garlic butter pasta short`
- `chore: add commitlint and pre-commit commit-msg hook`
- `fix: keep pan butter scale after close-up shots`

Install hooks from the repo root with uv:

```bash
uv sync
bash scripts/setup-pre-commit.sh
uv run pre-commit run commitlint --hook-stage commit-msg --commit-msg-filename .git/COMMIT_EDITMSG
```
