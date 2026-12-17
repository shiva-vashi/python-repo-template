---
title: ActionHub
last_updated: 2026-12-17
---

# ActionHub

[Docs](../INDEX.md) › Operations › ActionHub

[ActionHub](https://github.com/shiva-vashi/Project-ActionHub) is the shared task portal. It runs other apps' tasks
through their command line, using its **task contract**: each app publishes a task manifest, and writes progress
events while a run goes. Every project made from this template follows the contract from its first commit. It only
needs to be listed in ActionHub ([Registering a project](#registering-a-project)).

| Piece | Where |
|---|---|
| The task manifest | `task-manifest.json` at the repository root, written by the `manifest` command |
| The manifest builder | `core/tasking/manifest.py`, from the task registry |
| The progress events | `core/tasking/actionhub.py`, written by `execute_run()` and `ctx.step()` |
| A copy of the contract | `contract/actionhub/`: the two schemas and `validate.py`. Don't edit it here: the `actionhub-sync` skill copies the official files over it |
| The contract tests | `tests/unit/test_actionhub_contract.py` |

## The task manifest

The registry is the one source of truth. `task-manifest.json` is generated from it and committed, and a contract
test fails when it's out of date. Rewrite it after adding, renaming or removing a task, or changing a task's inputs,
help or options:

```powershell
uv run python -m app_template manifest --output task-manifest.json
```

Without `--output`, `manifest` prints it.

| Manifest field | Comes from |
|---|---|
| `app.name` | the project's name (`[project].name` in `pyproject.toml`) |
| `app.description` | `[project].description` in `pyproject.toml`, as installed: run `uv sync` after changing it. `init_project.py --description` sets both when a project is created |
| `invoke.command` | `uv run python -m app_template`, from the repository root |
| `invoke.dry_run_args` | `--dry-run` |
| `invoke.exit_codes` | `0` succeeded, `1` failed, `2` crashed (also a usage error), `3` busy, `4` cancelled |
| each task's `argv` | `run <task> --params {inputs_json} --now`: ActionHub's run is the console process itself |
| which tasks | every task except those registered with `in_manifest=False` |
| each task's `description`, `exclusive`, `supports_dry_run` | the task's `help`, `exclusive` and `supports_dry_run` in `@REGISTRY.task(...)` |
| each task's `inputs` | the task's `params` model's JSON Schema, without pydantic's titles |

Every input of a listed task must fit the contract, or `manifest` exits `1` with the reason:

- Every field needs a description: `Field(description="...")`.
- A field is a string, integer, number, boolean, or a list of those. Enums are fine. A nested model isn't.
- `X | None` becomes `X`; a field that takes two types (`int | str`) isn't allowed.
- A task with `needs_scope=True` can't be listed yet: the contract can't pass a scope beside `{inputs_json}`.

Keep a task out with `in_manifest=False` in `@REGISTRY.task(...)`: an internal task, a task that needs a scope, or
one whose inputs the contract can't express. The contract needs at least one listed task, so keep `word-count` until
the project's first real task exists.

A project created before the template had this gets it through the template sync, with a few steps by hand:
[The sync that brings ActionHub support](../template/updating-from-the-template.md#the-sync-that-brings-actionhub-support).

## Progress events

ActionHub starts the console with two environment variables. With both set, the run appends one JSON line per event
to the events file. With either one missing, nothing is written and the run behaves as it always did.

| Variable | The app |
|---|---|
| `ACTIONHUB_RUN_ID` | puts it in every event's `run_id`, and logs under it as the tracking ID unless `--tracking-id` is given |
| `ACTIONHUB_EVENTS_FILE` | appends the events to it |

| Event | Written when |
|---|---|
| `run.started` | `execute_run()` starts |
| `item.started` | a `ctx.step("<name>")` starts. Each step is one item, with the step's name as its ID |
| `item.finished` | the step ends: `succeeded`, or `failed` with the error (a cancelled step has code `cancelled`) |
| `run.progress` | after each step: `done` is the steps finished so far, and `total` is `null` because the number of steps isn't known up front |
| `log` | the run is cancelled or retried (`warning`), or fails (`error`) |
| `run.finished` | `execute_run()` returns, with the outcome of its exit code; `crashed` if it raised |

Events are best effort. If the events file can't be written, the run goes on without them, and ActionHub decides the
outcome from the exit code. A run that fails before it starts, such as inputs the task refuses, writes no events
and exits `1`.

## Registering a project

ActionHub reads the projects it runs from `contract/repos.json` in Project-ActionHub. The template itself isn't
listed there. Add the project once it has its first real task (the `actionhub-onboard` skill does this and checks the
rest), with the manifest's `app.name` as its `name`:

```json
{
  "name": "order-sync",
  "path": "D:/Work/Orgs/shiva-vashi/order-sync",
  "manifest": "task-manifest.json",
  "generate": ["uv", "run", "python", "-m", "order_sync", "manifest", "--output", "task-manifest.json"],
  "test": ["uv", "run", "python", "-m", "pytest", "tests/unit/test_actionhub_contract.py"],
  "onboarded": "2026-12-17"
}
```

ActionHub reads `repos.json` when it starts. To pick up the change, press **Reload** on its home page, call
`POST /repos/reload` on its API, or restart it.
