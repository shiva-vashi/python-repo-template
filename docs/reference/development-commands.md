---
title: Development commands
last_updated: 2026-12-12
---

# Development commands

[Docs](../INDEX.md) › Reference › Development commands

Every command runs from the repository root. `uv sync` installs the runtime packages and the `dev` group into
`.venv` from `uv.lock`.

The tools run as `python -m <tool>` rather than through their `.venv\Scripts\*.exe` launchers, which Windows
Application Control can block. ruff runs as its own signed binary.

| What | Command |
|---|---|
| Install or update the environment | `uv sync` |
| Install the git hooks (once) | `uv run python -m pre_commit install` |
| Run every hook on every file | `uv run python -m pre_commit run --all-files` |
| Lint | `uv run ruff check .` |
| Format (check only) | `uv run ruff format --check .` |
| Format (write) | `uv run ruff format .` |
| Type check (strict) | `uv run python -m mypy` |
| Layer rules only | `uv run python -m pytest tests/unit/test_layers.py` |
| Tests | `uv run python -m pytest` |
| Tests with coverage (fails under 80%) | `uv run python -m pytest --cov --cov-report=term-missing` |
| Unit tests only | `uv run python -m pytest tests/unit` |
| Skip the integration tests | `uv run python -m pytest -m "not integration"` |
| Add a runtime package | `uv add <package>` |
| Add a dev tool | `uv add --dev <package>` |
| Check `uv.lock` matches `pyproject.toml` | `uv lock --check` |

## Layer rules

`tests/unit/test_layers.py` reads every module's imports with the standard library's `ast` and fails on a broken
rule, so it runs with the rest of the tests. The rules are in `tests/helpers/layers.py`:

- Imports only point down this list: `main → interfaces → tasks → bootstrap → ops → services → utilities → core`.
  The package root (`app_template/__init__.py`) may be imported by anything and imports nothing from the project.
- `interfaces.console`, `interfaces.api` and `interfaces.web` never import each other.
- Every top-level module belongs to a layer: a new one fails the test until it's added to `LAYERS`.
- No relative imports.

## Test conventions

- `tests/unit/` mirrors `src/app_template/` (and `tests/unit/scripts/` tests `scripts/`); `tests/integration/` holds
  tests marked `@pytest.mark.integration`.
- `tests/integration/test_init_project.py` copies the template, runs `scripts/init_project.py` in the copy and runs
  every check there (about 20 s; needs git, uv and uv's cache or the network). It skips itself in a project.
- Names: `test_<unit>_<scenario>_<expected>`. Body: Arrange / Act / Assert.
