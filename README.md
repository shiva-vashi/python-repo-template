# app_template

A GitHub template for Python applications: layered JSON config, a logging context that carries one tracking ID end
to end, and a task runner with a priority queue, file locks and run history in SQLite. Every way into the app
(console, API, web) goes through the same tasks.

> **Status:** complete: skeleton, tooling, config, logging, task engine, interfaces, docs, the setup script, the
> template sync and the operations scripts are in place; see [CHANGELOG.md](CHANGELOG.md).

## Quick start

Needs [uv](https://docs.astral.sh/uv/) and Python 3.14 (`uv python install 3.14`). In a new repository made from
the template, first rename the app ([Creating a project](docs/template/creating-a-project.md)):

```powershell
uv run --no-project python scripts/init_project.py --name order-sync --owner @shiva-vashi/orders
```

Then:

```powershell
uv sync
uv run python -m pytest
uv run python -m app_template tasks
uv run python -m app_template run word-count --now
```

The last command counts the words in `var/input/*.txt` and writes `var/output/<run_id>/word_counts.json`.
[Running the app](docs/operations/running.md) covers the console, the worker, the API and the web UI.

## Using the template

[Creating a project](docs/template/creating-a-project.md) · [Adding a task](docs/template/adding-a-task.md) ·
[Adding an interface](docs/template/adding-an-interface.md) · [Layers](docs/template/layers.md) ·
[Updating from the template](docs/template/updating-from-the-template.md)

## Layout

| Folder | Holds |
|---|---|
| `src/app_template/` | The application. Imports only point down: `main → interfaces → tasks → bootstrap → ops → services → utilities → core`. |
| `tests/` | `unit/` mirrors the package; `integration/` covers SQLite, locks, processes and HTTP; `helpers/` has fakes and builders. |
| `configs/` | JSON config: base, per environment, local overrides, per scope. |
| `scripts/` | `init_project.py` (rename a new project) and the start and scheduling scripts ([Running the app](docs/operations/running.md#scripts)). |
| `iac/` | Infrastructure as code (empty while the app deploys locally). |
| `docs/` | Operations, reference and template docs: start at [docs/INDEX.md](docs/INDEX.md). |

## Checks

The same checks run in CI on every pull request; [Development commands](docs/reference/development-commands.md)
lists them.

## License

[MIT](LICENSE)
