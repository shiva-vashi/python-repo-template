"""The ActionHub task manifest: every registered task, its inputs and how ActionHub runs it through the console.

The registry stays the one source of truth: each task's inputs come from its `params` model's JSON Schema, cut down
to what the contract allows (contract/actionhub/task-manifest.schema.json). The console's `manifest` command writes
the result to task-manifest.json, and a contract test fails when the committed file is out of date.
"""

from collections.abc import Callable, Mapping, Sequence
from typing import Any

from pydantic import BaseModel

from app_template.core.exceptions import ManifestError
from app_template.core.tasking.executor import OUTCOMES
from app_template.core.tasking.registry import TaskRegistry, TaskSpec

SCHEMA_VERSION = "1"
INPUTS_JSON = "{inputs_json}"  # argv placeholder: every given input as one JSON object
INPUT_TYPES = frozenset({"string", "integer", "number", "boolean", "array"})
EXIT_CODES: dict[str, str] = {str(code): outcome for code, outcome in OUTCOMES.items()}  # 2: also a usage error

type TaskArgv = Callable[[str], list[str]]


def build_manifest(  # noqa: PLR0913 - every option is a keyword
    registry: TaskRegistry,
    *,
    name: str,
    description: str,
    command: Sequence[str],
    task_argv: TaskArgv,
    dry_run_args: Sequence[str],
) -> dict[str, Any]:
    """The manifest for every task in `registry` except those registered with in_manifest=False. `task_argv(name)`
    gives the arguments that select a task, with INPUTS_JSON where its inputs go. Raises ManifestError for a listed
    task the contract can't describe, or when no task is listed (the contract needs one)."""
    listed = [_task(spec, task_argv(spec.name)) for spec in registry.all() if spec.in_manifest]
    if not listed:
        raise ManifestError("No task is listed in the manifest, and the ActionHub contract needs at least one")
    return {
        "schema_version": SCHEMA_VERSION,
        "app": {"name": name, "description": description},
        "invoke": {"command": list(command), "dry_run_args": list(dry_run_args), "exit_codes": dict(EXIT_CODES)},
        "tasks": listed,
    }


def _task(spec: TaskSpec, argv: list[str]) -> dict[str, Any]:
    if spec.needs_scope:
        raise ManifestError(
            f"Task {spec.name!r} needs a scope, which the ActionHub contract can't pass beside {INPUTS_JSON}"
        )
    task: dict[str, Any] = {
        "name": spec.name,
        "description": spec.help,
        "argv": argv,
        "inputs": task_inputs(spec.name, spec.params),
    }
    if spec.exclusive:
        task["exclusive"] = True
    if spec.supports_dry_run:
        task["supports_dry_run"] = True
    return task


def task_inputs(task_name: str, params: type[BaseModel]) -> dict[str, Any]:
    """A task's `params` model as the contract's inputs object: one property per field, each with a type the
    contract allows and a description."""
    schema = params.model_json_schema()
    definitions: Mapping[str, Any] = schema.get("$defs", {})
    inputs: dict[str, Any] = {
        "type": "object",
        "properties": {
            field: _input(f"{task_name}: input {field!r}", spec, definitions)
            for field, spec in schema.get("properties", {}).items()
        },
    }
    if schema.get("required"):
        inputs["required"] = list(schema["required"])
    if schema.get("additionalProperties") is False:
        inputs["additionalProperties"] = False
    return inputs


def _input(where: str, spec: Mapping[str, Any], definitions: Mapping[str, Any]) -> dict[str, Any]:
    result = _plain(where, spec, definitions)
    if result.get("type") not in INPUT_TYPES:
        allowed = ", ".join(sorted(INPUT_TYPES))
        raise ManifestError(f"{where} has type {result.get('type')!r}; the contract allows {allowed}")
    if not result.get("description"):
        raise ManifestError(f"{where} has no description: declare it with Field(description=...)")
    if "items" in result:
        result["items"] = _plain(f"{where} items", result["items"], definitions)
    return result


def _plain(where: str, spec: Mapping[str, Any], definitions: Mapping[str, Any]) -> dict[str, Any]:
    """`spec` with its $ref inlined, `X | None` reduced to X, and pydantic's titles dropped."""
    result = _inline(spec, definitions)
    options = result.pop("anyOf", None)
    if options is not None:
        kinds = [_inline(option, definitions) for option in options if option.get("type") != "null"]
        if len(kinds) != 1:
            raise ManifestError(f"{where} takes more than one type; the contract allows one")
        result = {**kinds[0], **result}
    result.pop("title", None)
    return result


def _inline(spec: Mapping[str, Any], definitions: Mapping[str, Any]) -> dict[str, Any]:
    result = dict(spec)
    reference = result.pop("$ref", None)
    if reference is not None:
        result = {**definitions[reference.rsplit("/", 1)[-1]], **result}
    return result
