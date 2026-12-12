<!-- This PR should target `stage`. Only `stage` merges into `main`. -->

## What and why

<!-- What does this change, and why is it needed? Link the issue it fixes, e.g. "Fixes #12". -->

## How it was tested

<!-- Tests added or updated, and what you checked by hand. -->

## Checklist

- [ ] `uv run ruff check .`, `uv run ruff format --check .` and `uv run python -m mypy` pass
- [ ] `uv run python -m pytest --cov` passes (coverage at least 80%)
- [ ] New behavior has tests
- [ ] Updated the affected doc page and its `last_updated` date
- [ ] Added an entry under `[Unreleased]` in `CHANGELOG.md`
- [ ] No secrets, `config.local.json` or runtime files (`var/`) committed
