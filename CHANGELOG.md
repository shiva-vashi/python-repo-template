# Changelog

All notable changes to this project are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- **Template guides (phase 5):** [Creating a project](docs/template/creating-a-project.md),
  [Adding a task](docs/template/adding-a-task.md), [Adding an interface](docs/template/adding-an-interface.md),
  [Layers](docs/template/layers.md) and [Updating from the template](docs/template/updating-from-the-template.md),
  linked from `docs/INDEX.md` and the README.
- **Interfaces (phase 4):** one `app-template` command (also `python -m app_template`); `main.py` only picks the
  interface. The **console** queues runs (`run`, with `--now` to run here or `--wait` for a worker), lists and shows
  them (`runs`, `queue`, `show`, `--json`), cancels and re-prioritises them, runs the **worker**, shows the config
  and backs up the database. The **API** (FastAPI) and the **web UI** (Jinja pages) do the same over HTTP, with
  `X-Tracking-ID` request tracking, a `Host` allow-list, an optional bearer token for the API and same-origin forms
  for the UI. See [Running the app](docs/operations/running.md).
- **Application layer:** `tasks.py` holds the task registry and what the interfaces call (`open_app`, `run_here`,
  `wait_for`, `run_worker`, `run_claimed`, `backup_database`); `bootstrap.py` builds the services.
- **Example feature:** the `word-count` task (`ops/reports/`, `services/files.py`, `utilities/text.py`) counts the
  words in input files in three tracked steps and supports a dry run.
- **`server` settings:** host, API and web ports, allowed hosts and the API token
  ([Configuration](docs/reference/configuration.md#server)).
- **Task engine (phase 3):** a SQLite-backed queue of task runs (`task_runs`, `task_steps`, numbered migrations)
  with priorities, per-run cancel and priority changes. A worker starts ready runs in priority order, one process
  per run, within `tasks.max_concurrent` OS file-lock slots (exclusive tasks take all of them; `tasks.lock_enabled`
  turns the slots off), with an optional start rate limit, retries with exponential backoff for retryable errors,
  timeouts, cooperative cancel with a grace period, abandoned-run and orphan detection, and hourly housekeeping.
  Tasks are declared with `TaskRegistry.task(...)` and record their steps with `ctx.step()`. See
  [Tasks](docs/operations/tasks.md) and the `tasks` settings in [Configuration](docs/reference/configuration.md).
- **Per-run log files:** a run's process writes `logs/runs/<run_id>.log` and `.jsonl`, so no two processes rotate
  the same file. See [Logging](docs/operations/logging.md#per-run-log-files).

- **Config (phase 2):** layered JSON config in `configs/`: `config.json` (every key), `config.<env>.json` for dev,
  stage and prod, a gitignored `config.local.json` read only in dev, `scopes/<scope>.json`, `APP__SECTION__KEY`
  environment variables, and caller overrides, in that order. Values are validated into typed settings; an unknown
  key, an invalid value or a secret in a committed file stops startup with the file and key at fault. Each value
  records the layer that set it, for `config show`. `APP_ENV` picks the environment and `APP_CONFIG_DIR` the
  folder. See [Configuration](docs/reference/configuration.md).
- **Runtime folders:** the `paths` section (`root`, `metadata_dir`, `input_dir`, `output_dir`, `logs_dir`),
  resolved to absolute paths, created when missing and checked for writing at startup.
- **Logging context:** `LogContext` carries the tracking ID, run, batch, scope, task and step IDs through every
  call; `span()` times a block and logs one event for it; plain `logging` lines inside a span carry the same IDs.
  Events go to the console, a daily `app.log` and a daily ECS `events.jsonl`, with stable error codes and a
  retryable flag that projects can extend. See [Logging](docs/operations/logging.md).
- **Project skeleton (phase 1):** a uv project on Python 3.14 with the `src/app_template/` package and its layers
  (`interfaces/console`, `interfaces/api`, `interfaces/web`, `ops`, `services`, `utilities`, `core`, `resources`),
  plus `main.py`, `tasks.py` and `bootstrap.py` placeholders.
- **Tooling:** ruff (lint and format), mypy in strict mode, pytest with branch coverage (80% minimum),
  a layer test (`tests/unit/test_layers.py`, standard library only) that keeps imports pointing down the layers
  and the interfaces independent of each other, and pre-commit hooks that run the same checks. The tools run as
  `python -m <tool>`, because Windows Application Control can block their `.exe` launchers.
- **CI:** a GitHub Actions workflow that runs lint, format, type and test checks (the layer test included) on every push and pull
  request; a report-only dependency audit (pip-audit); Dependabot for uv and GitHub Actions; issue forms, a pull
  request template and a `CODEOWNERS` placeholder.
- **Docs:** `docs/INDEX.md` and [Development commands](docs/reference/development-commands.md).

### Removed

- **pip-audit from the dev group:** the audit workflow already runs it in its own environment (`uvx`), so the
  lockfile drops from 69 to 50 packages.
