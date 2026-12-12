# app_template

A GitHub template for Python applications: layered JSON config, a logging context that carries one tracking ID end
to end, and a task runner with a priority queue, file locks and run history in SQLite. Every way into the app
(console, API, web) goes through the same tasks.

> **Status:** under construction. Phases 1–3 (skeleton, tooling, config, logging, task engine) are in place; see [CHANGELOG.md](CHANGELOG.md).

## Quick start

Needs [uv](https://docs.astral.sh/uv/) and Python 3.14 (`uv python install 3.14`).

```powershell
uv sync
uv run pytest
```

## Layout

| Folder | Holds |
|---|---|
| `src/app_template/` | The application. Imports only point down: `main → interfaces → tasks → bootstrap → ops → services → utilities → core`. |
| `tests/` | `unit/` mirrors the package; `integration/` covers SQLite, locks, processes and HTTP; `helpers/` has fakes and builders. |
| `configs/` | JSON config: base, per environment, local overrides, per scope. |
| `scripts/` | Project setup and operations scripts. |
| `iac/` | Infrastructure as code (empty while the app deploys locally). |
| `docs/` | Operations, reference and template docs: start at [docs/INDEX.md](docs/INDEX.md). |

## Checks

The same checks run in CI on every pull request; [Development commands](docs/reference/development-commands.md)
lists them.

## License

[MIT](LICENSE)
