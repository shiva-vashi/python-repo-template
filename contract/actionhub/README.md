# ActionHub contract (copy)

These files are copies of ActionHub's task contract, from `contract/` in Project-ActionHub
(`D:/Work/Orgs/shiva-vashi/Project-ActionHub`):

| File | What it is |
|---|---|
| `task-manifest.schema.json` | The JSON Schema of `task-manifest.json` at this repository's root |
| `progress-event.schema.json` | The JSON Schema of one line of a run's ActionHub events file |
| `validate.py` | Checks a manifest or an events file, and builds a task's command line |

Don't edit them here. Change the official files in Project-ActionHub, then run the `actionhub-sync` skill, which
copies them over these. `tests/unit/test_actionhub_contract.py` reads them, so the contract tests run without
ActionHub's folder. How the app follows the contract: [ActionHub](../../docs/operations/actionhub.md).
