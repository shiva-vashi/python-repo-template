---
title: Creating a project
last_updated: 2026-12-12
---

# Creating a project

[Docs](../INDEX.md) › Template › Creating a project

How to start a new app from this template. A setup script, `scripts/init_project.py`, arrives in phase 6 and will
automate the renaming in step 2; until then, do it by hand.

## 1. Create the repository

The template is `shiva-vashi/python-repo-template` (private, marked as a template). On GitHub, **Use this template ›
Create a new repository**, or:

```powershell
gh repo create shiva-vashi/<project> --private --template shiva-vashi/python-repo-template --clone
```

The new repository starts with one commit and no link to the template's history (see
[Updating from the template](updating-from-the-template.md) for pulling later changes in).

## 2. Rename the app

Pick the names first, e.g. package `order_sync`, project `order-sync`.

| What | Template value | Where |
|---|---|---|
| Package folder | `src/app_template/` | rename the folder |
| Package imports | `app_template` | every `.py` under `src/` and `tests/`, `pyproject.toml` (`[project.scripts]`, ruff `per-file-ignores`, coverage `source`), `tests/helpers/layers.py` (`PACKAGE`) |
| Project and command | `app-template` | `pyproject.toml` (`name`, the script name), `interfaces/console/cli.py` (`PROG_NAME`), `interfaces/server_cli.py`, docs |
| App and service name | `app_template` | `configs/config.json` (`app.name`, `logging.service_name`), `config.local.example.json` |
| Title | `# app_template` | `README.md` |
| Environment variables (optional) | `APP_ENV`, `APP_CONFIG_DIR`, `APP__…` | the constants at the top of `core/config/loader.py`, then the docs and tests that name them |

Keep the `APP_` prefix unless two apps share one machine's environment. A search for `app_template`,
`app-template` and `app template` (case ignored) should then find nothing but `CHANGELOG.md` history.

## 3. Install and configure

```powershell
uv sync
Copy-Item configs\config.local.example.json configs\config.local.json
```

Edit `config.local.json` for this machine (it's gitignored and read only in `dev`): see
[Configuration](../reference/configuration.md). `uv sync` rewrites `uv.lock` for the new project name; commit it.

## 4. Run the checks

```powershell
uv run python -m pre_commit install
uv run ruff check .
uv run ruff format --check .
uv run python -m mypy
uv run python -m pytest --cov
uv run python -m app_template run word-count --now
```

(Use the new package name in the last line.) All must pass before the first push; CI runs the same checks
([Development commands](../reference/development-commands.md)).

## 5. Finish the repository

- Replace `@OWNER` in `.github/CODEOWNERS` with the owning user or team (`@shiva-vashi/<team>`).
- Reset `CHANGELOG.md` to an empty `[Unreleased]` section and update `README.md`'s description and status.
- In **Settings**: protect `main` (pull requests, the `Lint, types and tests` check), and turn on Dependabot
  security updates.
- Remove the `word-count` example once the first real task exists, or keep it as a reference
  ([Adding a task](adding-a-task.md)).
